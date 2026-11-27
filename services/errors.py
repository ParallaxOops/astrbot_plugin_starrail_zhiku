"""Errors used to turn transport failures into explicit tool results."""


class SiteError(Exception):
    """Base class for errors while reading the public site."""


class SiteUnavailableError(SiteError):
    """The site could not be read after the configured retry policy."""

    def __init__(self, message: str, status_code: int | None = None, url: str = "") -> None:
        super().__init__(message)
        self.status_code = status_code
        self.url = url


class ParseError(SiteError):
    """The site returned HTML that could not be parsed reliably."""
