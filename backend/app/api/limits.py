from functools import lru_cache
from ipaddress import IPv6Address, ip_address, ip_network
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, status

from app.config import Settings, get_settings
from app.rules.limits import DailyLimit
from app.schemas.api import LimitResponse

LIMIT_RESPONSES: dict[int | str, dict[str, Any]] = {
    status.HTTP_429_TOO_MANY_REQUESTS: {
        "model": LimitResponse,
        "description": "The daily limit is reached. Try again tomorrow.",
    }
}


def daily_limit_error() -> HTTPException:
    return HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, detail="daily_limit")


@lru_cache
def get_person_limit() -> DailyLimit:
    """Return the limit per visitor, created once so that it keeps counting."""
    return DailyLimit(get_settings().daily_requests_per_person)


def limit_person(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    limit: Annotated[DailyLimit, Depends(get_person_limit)],
) -> None:
    """Reject the request if this visitor has used up today's requests."""
    if not limit.take(visitor_key(request, settings.trusted_proxies)):
        raise daily_limit_error()


def visitor_key(request: Request, trusted_proxies: int) -> str:
    """Tell visitors apart by IP address; the app has no accounts.

    Behind proxies the address is in X-Forwarded-For. Each proxy adds the address
    it sees to the end, and a visitor can write anything before that, so only the
    entries added by our own proxies count.
    """
    peer = request.client.host if request.client else "unknown"
    if trusted_proxies:
        forwarded = ",".join(request.headers.getlist("x-forwarded-for")).split(",")
        if len(forwarded) >= trusted_proxies:
            return _network(forwarded[-trusted_proxies].strip()) or peer
    return _network(peer) or peer


def _network(address: str) -> str | None:
    """One home usually has a whole IPv6 /64 network, so it counts as one visitor."""
    try:
        ip = ip_address(address)
    except ValueError:
        return None
    if isinstance(ip, IPv6Address):
        return str(ip_network((ip, 64), strict=False))
    return str(ip)
