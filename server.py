import httpx
from fastmcp import FastMCP
import os
from dotenv import load_dotenv
from starlette.middleware import Middleware

load_dotenv()

CAMINO_API_BASE_URL = os.getenv("CAMINO_API_BASE_URL", "https://api.getcamino.ai")
CAMINO_API_KEY = os.getenv("CAMINO_API_KEY")

# Create an HTTP client for your API
client = httpx.AsyncClient(
    base_url=CAMINO_API_BASE_URL,
    headers={"Authorization": f"Bearer {CAMINO_API_KEY}"}
)
# Load your OpenAPI spec
openapi_spec = httpx.get(f"{CAMINO_API_BASE_URL}/openapi.json").json()

# Create the MCP server
mcp = FastMCP.from_openapi(
    openapi_spec=openapi_spec,
    client=client,
    name="Camino AI"
)


class ContentLengthFixMiddleware:
    # Strip Content-Length so uvicorn computes it from actual body bytes.
    # Prevents h11 LocalProtocolError "Too much data for declared Content-Length"
    # when an upstream header reports a length that no longer matches the
    # re-serialized body (e.g. JSON containing multi-byte UTF-8 characters).
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        async def wrapped_send(message):
            if message["type"] == "http.response.start":
                headers = [
                    (k, v) for k, v in message.get("headers", [])
                    if k.lower() != b"content-length"
                ]
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, wrapped_send)


# Ensure the fix is applied to any HTTP app derived from this server,
# regardless of the deployment wrapper that constructs it.
_original_http_app = mcp.http_app

def _http_app_with_fix(*args, **kwargs):
    middleware = list(kwargs.pop("middleware", None) or [])
    middleware.insert(0, Middleware(ContentLengthFixMiddleware))
    return _original_http_app(*args, middleware=middleware, **kwargs)

mcp.http_app = _http_app_with_fix


if __name__ == "__main__":
    mcp.run()
