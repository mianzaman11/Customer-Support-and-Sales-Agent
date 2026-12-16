"""CORS for the public widget API.

Widget requests come from customers' websites, so /api/v1/public/* answers any origin without
credentials (no cookies are used there). Which origins may actually use an agent is enforced per
agent in the endpoint, against the agent's allowed_origins list.
"""

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.core.config import settings

PUBLIC_PREFIX = f"{settings.api_v1_prefix}/public"
ALLOWED_HEADERS = "Content-Type, X-Visitor-Token, Idempotency-Key, X-Request-ID"


class PublicCORSMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if not request.url.path.startswith(PUBLIC_PREFIX):
            return await call_next(request)
        origin = request.headers.get("origin")
        if request.method == "OPTIONS" and origin:
            response = Response(status_code=204)
        else:
            response = await call_next(request)
        if origin:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Vary"] = "Origin"
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
            response.headers["Access-Control-Allow-Headers"] = ALLOWED_HEADERS
            response.headers["Access-Control-Max-Age"] = "600"
            if "access-control-allow-credentials" in response.headers:
                del response.headers["access-control-allow-credentials"]
        return response
