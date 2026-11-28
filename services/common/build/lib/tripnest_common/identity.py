"""Caller identity, as asserted by the API gateway.

Services never validate tokens themselves. The gateway authenticates the caller
and forwards trusted identity headers. Services are only reachable on the
internal network, so these headers can't be forged by outside clients (the
gateway strips any copies a client sends).

    X-User-Id     subject of an end-user token (travelers)
    X-User-Email  email claim of that user
    X-Client-Id   OAuth client of a machine-to-machine token (partners, agents)
    X-Groups      comma-separated groups, e.g. "partner-premium"
"""

from dataclasses import dataclass, field
from typing import Annotated

from fastapi import Depends, Header

from tripnest_common.errors import UnauthorizedError


@dataclass(frozen=True)
class Identity:
    user_id: str | None = None
    email: str | None = None
    client_id: str | None = None
    groups: frozenset[str] = field(default_factory=frozenset)

    @property
    def is_authenticated(self) -> bool:
        return bool(self.user_id or self.client_id)

    @property
    def owner(self) -> tuple[str, str]:
        """(owner_type, owner_id) used to scope data to the caller."""
        if self.user_id:
            return "user", self.user_id
        if self.client_id:
            return "client", self.client_id
        raise UnauthorizedError("Caller identity is missing")


def get_identity(
    x_user_id: Annotated[str | None, Header(include_in_schema=False)] = None,
    x_user_email: Annotated[str | None, Header(include_in_schema=False)] = None,
    x_client_id: Annotated[str | None, Header(include_in_schema=False)] = None,
    x_groups: Annotated[str | None, Header(include_in_schema=False)] = None,
) -> Identity:
    groups = frozenset(g.strip() for g in (x_groups or "").split(",") if g.strip())
    return Identity(user_id=x_user_id or None, email=x_user_email or None, client_id=x_client_id or None, groups=groups)


def require_identity(identity: Annotated[Identity, Depends(get_identity)]) -> Identity:
    if not identity.is_authenticated:
        raise UnauthorizedError("Authentication required")
    return identity


CurrentIdentity = Annotated[Identity, Depends(require_identity)]
