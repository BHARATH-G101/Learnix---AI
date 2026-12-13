"""Google Sign-In: verify the ID token that Google Identity Services gives the browser.

The browser never sends us a password. It sends Google's signed ID token ("credential"); we check its
signature against Google's public keys, that it was issued for OUR client ID, that it has not expired,
and that Google has verified the email address. Only then do we trust the email in it.
"""
from __future__ import annotations

import httpx
from google.auth import exceptions as google_exceptions
from google.auth import transport
from google.oauth2 import id_token

from app.core.config import get_settings

GOOGLE_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}


class GoogleAuthError(Exception):
    """The credential is not a valid Google sign-in for this app."""


class _HttpxResponse(transport.Response):
    def __init__(self, r: httpx.Response):
        self._r = r

    @property
    def status(self) -> int:
        return self._r.status_code

    @property
    def headers(self):
        return self._r.headers

    @property
    def data(self) -> bytes:
        return self._r.content


class _HttpxRequest(transport.Request):
    """Minimal google-auth transport on httpx (used only to fetch Google's public signing certificates)."""

    def __call__(self, url, method="GET", body=None, headers=None, timeout=10, **kwargs):
        try:
            r = httpx.request(method, url, content=body, headers=headers, timeout=timeout or 10)
        except httpx.HTTPError as exc:
            raise google_exceptions.TransportError(str(exc)) from exc
        return _HttpxResponse(r)


def google_client_id() -> str | None:
    cid = (get_settings().google_client_id or "").strip()
    return cid or None


def verify_credential(credential: str) -> dict:
    """Return the verified token claims, or raise GoogleAuthError."""
    client_id = google_client_id()
    if not client_id:
        raise GoogleAuthError("Google sign-in is not configured on this server")
    try:
        claims = id_token.verify_oauth2_token(credential, _HttpxRequest(), audience=client_id, clock_skew_in_seconds=10)
    except (ValueError, google_exceptions.GoogleAuthError) as exc:
        raise GoogleAuthError(f"Google sign-in could not be verified: {exc}") from exc
    if claims.get("iss") not in GOOGLE_ISSUERS:
        raise GoogleAuthError("Token was not issued by Google")
    if not claims.get("email") or claims.get("email_verified") is not True:
        raise GoogleAuthError("Your Google account email is not verified")
    if not claims.get("sub"):
        raise GoogleAuthError("Token has no Google account id")
    return claims
