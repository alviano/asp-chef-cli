"""Which web pages can use the server: any page that the user visits can send requests to it, also without a preflight."""
import logging
import os
from typing import Final
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.responses import PlainTextResponse

ENVIRONMENT_VARIABLE: Final = "ASP_CHEF_CLI__ALLOW_ORIGINS"
DEFAULT_ORIGINS: Final = (
    "http://localhost:5188",
    "https://asp-chef.alviano.net",
    "https://aspchef.alviano.net",
    "https://asp-chef.netlify.app",
)

logger = logging.getLogger("uvicorn.error")


def parse_origin(text: str) -> str:
    """The origin as browsers write it; a ValueError if it is not one, e.g., "*" or the address of a page."""
    parts = urlsplit(text.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname or "*" in parts.netloc or "@" in parts.netloc \
            or parts.path not in ("", "/") or parts.query or parts.fragment \
            or any(character.isspace() for character in parts.netloc):
        raise ValueError(f"{text!r} is not an origin: write it as http://localhost:5200")
    default_port = {"http": 80, "https": 443}[parts.scheme]
    host = f"[{parts.hostname}]" if ":" in parts.hostname else parts.hostname
    return f"{parts.scheme}://{host}" + (f":{parts.port}" if parts.port not in (None, default_port) else "")


def allowed_origins() -> list[str]:
    return [*DEFAULT_ORIGINS, *os.getenv(ENVIRONMENT_VARIABLE, "").split()]


class RefuseOtherOrigins:
    """
    CORS alone hides the replies from the other pages, but their requests are served: this refuses them.
    Requests that are not of web pages have no origin, and are accepted.
    """

    def __init__(self, app, origins: list[str]):
        self.app = app
        self.origins = frozenset(origins)
        self.reported = set()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        origin = headers.get("origin")
        # browsers send no origin with some GET requests of other sites, e.g., for images
        is_refused = origin not in self.origins if origin is not None else headers.get("sec-fetch-site") == "cross-site"
        if not is_refused:
            await self.app(scope, receive, send)
            return
        self.report(origin)
        await PlainTextResponse("This page is not allowed to use the server of asp-chef-cli", status_code=403)(scope, receive, send)

    def report(self, origin: str | None) -> None:
        if origin in self.reported or len(self.reported) >= 100:
            return
        self.reported.add(origin)
        try:
            hint = f"if you trust it, restart the server with --allow-origin {parse_origin(origin or '')}"
        except ValueError:
            hint = "it cannot be allowed"
        logger.warning("Refused the requests of the page %r: %s", origin, hint)
