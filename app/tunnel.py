"""Optional Cloudflare tunnel, so a candidate outside this network can open the interview link.

A free quick tunnel gets a new random https address every time it starts. cloudflared
shows that address on its metrics page, so the link in an invitation is read from there
instead of being copied into .env by hand."""

import base64
import logging
import secrets
import time

import httpx

from app.config import settings

log = logging.getLogger(__name__)

# what a candidate needs; everything else (the recruiter pages) needs localhost or TEAM_PASSWORD
PUBLIC_PATHS = ("/interview/", "/static/", "/media/", "/health")
# the address changes when the tunnel restarts, so it's asked for again after this many seconds
CHECK_AGAIN_AFTER = 30

_cache = {"url": None, "checked_at": 0.0}


def public_base_url() -> str:
    """The start of links sent to candidates: the tunnel's address if it runs, else PUBLIC_BASE_URL."""
    if settings.tunnel_metrics_url:
        url = _tunnel_url()
        if url:
            return url
    return settings.public_base_url.rstrip("/")


def came_through_tunnel(headers) -> bool:
    # Cloudflare adds cf-ray to every request it forwards; a request to localhost never has it
    return "cf-ray" in headers


def allowed_through_tunnel(path: str) -> bool:
    return path == "/language" or path.startswith(PUBLIC_PATHS)


def has_team_password(headers) -> bool:
    """True if the request carries TEAM_PASSWORD as an HTTP Basic login (any user name)."""
    if not settings.team_password:
        return False
    scheme, _, encoded = headers.get("authorization", "").partition(" ")
    if scheme.lower() != "basic":
        return False
    try:
        _, _, password = base64.b64decode(encoded, validate=True).decode().partition(":")
    except ValueError:  # not base64, or not text
        return False
    # compare_digest takes the same time for any wrong password, so timing gives nothing away
    return secrets.compare_digest(password.encode(), settings.team_password.encode())


def _tunnel_url() -> str | None:
    if time.monotonic() - _cache["checked_at"] < CHECK_AGAIN_AFTER:
        return _cache["url"]
    _cache["checked_at"] = time.monotonic()
    metrics = settings.tunnel_metrics_url.rstrip("/")
    try:
        hostname = httpx.get(metrics + "/quicktunnel", timeout=2).json().get("hostname")
        # Cloudflare deletes a quick tunnel after a while, but cloudflared keeps showing its
        # old address. /ready says whether it is really connected, so no email gets a dead link.
        if hostname and httpx.get(metrics + "/ready", timeout=2).status_code != 200:
            log.warning("The tunnel is not connected to Cloudflare. Restart it: "
                        "docker compose --profile tunnel up -d --force-recreate tunnel")
            hostname = None
    except (httpx.HTTPError, ValueError) as e:
        log.warning("Tunnel address not available, using PUBLIC_BASE_URL: %s", e)
        hostname = None
    url = f"https://{hostname}" if hostname else None
    if url and url != _cache["url"]:
        log.info("Links will use the tunnel address %s", url)
    _cache["url"] = url
    return url
