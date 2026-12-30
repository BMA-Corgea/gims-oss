# api/cross_site.py — refuse a write that a browser says comes from another website's page and,
# when GIMS_HOST is set, a request made to an address that isn't GIMS's own.

import os
import re
from ipaddress import ip_address

from starlette.datastructures import Headers
from starlette.responses import JSONResponse

from core.errors import error_body


def _is_our_address(host: str) -> bool:
    """This computer's own names, and what GIMS_HOST says. When that is "every address", any
    plain IP address is ours too, but no other name: anyone can point a name at this computer.
    Not set (a hosted copy, whose name GIMS can't know): every address is ours."""
    name = re.sub(r":\d*$", "", host.lower()).strip("[]")
    chosen = os.environ.get("GIMS_HOST", "").lower().strip("[]")
    if not chosen:
        return True
    if chosen in ("0.0.0.0", "::"):
        try:
            return bool(ip_address(name))
        except ValueError:
            pass  # a name, not an IP address
    return name in ("localhost", "127.0.0.1", "::1", chosen)


def _from_another_site(headers: Headers) -> bool:
    """Browsers send Sec-Fetch-Site, or (older ones, and pages opened over plain http at a
    network address) only Origin. Scripts and command-line clients send neither: not refused."""
    site = headers.get("sec-fetch-site")
    if site:
        return site not in ("same-origin", "none")
    origin = headers.get("origin")
    if origin is None:
        return False
    return origin.lower().partition("://")[2] != headers.get("host", "").lower()


class RefuseCrossSiteWrites:
    """Wraps the whole app, so it answers before any route's code runs."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and not _is_our_address(Headers(scope=scope).get("host", "")):
            refusal = JSONResponse(status_code=403, content=error_body(
                "NOT_OUR_ADDRESS", "Refused: open GIMS at localhost, 127.0.0.1, [::1] or the address set in "
                "GIMS_HOST. With GIMS_HOST=0.0.0.0, this computer's IP address works too."))
            await refusal(scope, receive, send)
            return
        if (scope["type"] == "http" and scope["method"] not in ("GET", "HEAD", "OPTIONS")
                and _from_another_site(Headers(scope=scope))):
            refusal = JSONResponse(status_code=403, content=error_body(
                "CROSS_SITE_WRITE", "Refused: this request came from another website's page."))
            await refusal(scope, receive, send)
            return
        await self.app(scope, receive, send)
