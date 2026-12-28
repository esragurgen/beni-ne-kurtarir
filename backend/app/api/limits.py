from collections.abc import Collection
from functools import lru_cache
from ipaddress import IPv4Address, IPv6Address, ip_address, ip_network
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, status
from pydantic import IPvAnyNetwork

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
    if not limit.take(visitor_key(request, settings.trusted_proxy_networks)):
        raise daily_limit_error()


def visitor_key(request: Request, trusted: Collection[IPvAnyNetwork]) -> str:
    """Tell visitors apart by IP address; the app has no accounts.

    Behind proxies the address is in X-Forwarded-For. Each proxy adds the address
    it sees to the end, and a visitor can write anything before that. So we go back
    from the end: the first address that is not one of our proxies is the visitor.
    """
    peer = request.client.host if request.client else "unknown"
    forwarded = ",".join(request.headers.getlist("x-forwarded-for")).split(",")
    for address in (peer, *reversed(forwarded)):
        try:
            ip = ip_address(address.strip())
        except ValueError:
            break
        if not any(ip in network for network in trusted):
            return _visitor(ip)
    return peer


def _visitor(ip: IPv4Address | IPv6Address) -> str:
    """One home usually has a whole IPv6 /64 network, so it counts as one visitor."""
    if isinstance(ip, IPv6Address):
        return str(ip_network((ip, 64), strict=False))
    return str(ip)
