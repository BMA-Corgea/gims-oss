# api/cross_site.py — refuse a write that a browser says comes from another website's page.

from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.responses import JSONResponse

from core.errors import error_body


def _from_another_site(headers: Headers) -> bool:
    """Browsers send Sec-Fetch-Site, or (older ones, and pages opened over plain http at a
    network address) only Origin. Scripts and command-line clients send neither: not refused."""
    site = headers.get("sec-fetch-site")
    if site:
        return site not in ("same-origin", "none")
    origin = headers.get("origin")
    if origin is None:
        return False
    return urlsplit(origin).netloc.lower() != headers.get("host", "").lower()


class RefuseCrossSiteWrites:
    """Wraps the whole app, so it answers before any route's code runs."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if (scope["type"] == "http" and scope["method"] not in ("GET", "HEAD", "OPTIONS")
                and _from_another_site(Headers(scope=scope))):
            refusal = JSONResponse(status_code=403, content=error_body(
                "CROSS_SITE_WRITE", "Refused: this request came from another website's page."))
            await refusal(scope, receive, send)
            return
        await self.app(scope, receive, send)
