import hmac

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from shared_configs.configs import MODEL_SERVER_AUTH_TOKEN

_AUTH_SCHEME = "Bearer "
_PUBLIC_PATHS = frozenset({"/api/health"})
_PROTECTED_PREFIXES = ("/encoder/", "/metrics", "/api/gpu-status")


def _is_protected_path(path: str) -> bool:
    if path in _PUBLIC_PATHS:
        return False
    return any(
        path == prefix or path.startswith(prefix) for prefix in _PROTECTED_PREFIXES
    )


def _is_authorized(request: Request) -> bool:
    if not MODEL_SERVER_AUTH_TOKEN:
        return True

    authorization = request.headers.get("Authorization")
    if not authorization or not authorization.startswith(_AUTH_SCHEME):
        return False

    token = authorization[len(_AUTH_SCHEME) :].strip()
    return hmac.compare_digest(token, MODEL_SERVER_AUTH_TOKEN)


class ModelServerAuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        if _is_protected_path(request.url.path) and not _is_authorized(request):
            return Response(status_code=401)

        return await call_next(request)
