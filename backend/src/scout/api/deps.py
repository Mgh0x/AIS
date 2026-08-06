"""FastAPI dependencies: settings, DB session factory, security, rate limiting.

The composition root (PipelineRoot) is built once at startup and shared;
services are created per-request with a request-scoped DB session.
"""

from __future__ import annotations

import time
from collections import defaultdict, deque
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from scout.common.config import Settings, get_settings
from scout.common.errors import (
    ForbiddenError,
    NotFoundError,
    TenantRequiredError,
    UnauthorizedError,
)
from scout.common.tenant import TenantContext
from scout.features.auth.infrastructure import SqlAlchemyUserRepository
from scout.features.auth.roles import has_role
from scout.features.auth.tokens import TokenService
from scout.features.tenants.application import resolve_tenant_context
from scout.features.tenants.infrastructure import SqlAlchemyTenantRepository
from scout.infrastructure.db.session import SessionFactory
from scout.infrastructure.ml.wiring import PipelineRoot, build_root

_session_factory: SessionFactory | None = None
_root: PipelineRoot | None = None


def configure_runtime(settings: Settings) -> None:
    global _session_factory, _root
    if _session_factory is None:
        _session_factory = SessionFactory(settings)
    if _root is None:
        _root = build_root(settings, _session_factory)


def get_session_factory() -> SessionFactory:
    if _session_factory is None:
        raise RuntimeError("runtime not configured")
    return _session_factory


def get_root() -> PipelineRoot:
    if _root is None:
        raise RuntimeError("runtime not configured")
    return _root


RootDep = Annotated[PipelineRoot, Depends(get_root)]


SettingsDep = Annotated[Settings, Depends(get_settings)]
SessionFactoryDep = Annotated[SessionFactory, Depends(get_session_factory)]


# ---------------------------------------------------------------- persistence


async def get_session(sf: SessionFactoryDep) -> AsyncIterator[AsyncSession]:
    """One request-scoped ``AsyncSession`` per request (ADR-012).

    Commits at the end of a successful request, rolls back on error: a
    request either persists as a whole or not at all.
    """
    async with sf.session() as session:
        try:
            yield session
            await session.commit()
        except BaseException:
            await session.rollback()
            raise


SessionDep = Annotated[AsyncSession, Depends(get_session)]


# ---------------------------------------------------------------- security


class CurrentUser:
    def __init__(self, subject: str, roles: list[str], jti: str | None = None) -> None:
        self.subject = subject
        self.roles = roles
        self.jti = jti


class RateLimiter:
    def __init__(self, per_minute: int) -> None:
        self._per_minute = per_minute
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        window = now - 60.0
        q = self._hits[key]
        while q and q[0] < window:
            q.popleft()
        if len(q) >= self._per_minute:
            return False
        q.append(now)
        return True


_limiter: RateLimiter | None = None


def get_limiter(settings: Settings) -> RateLimiter:
    global _limiter
    if _limiter is None:
        _limiter = RateLimiter(settings.rate_limit_per_minute)
    return _limiter


async def authorize_token(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    session: SessionDep,
) -> CurrentUser:
    limiter = get_limiter(settings)
    ip = request.client.host if request.client else "unknown"
    if not limiter.allow(f"ip:{ip}"):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "RATE_LIMITED", "detail": "rate limit exceeded"},
        )
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "unauthorized", "detail": "missing bearer token"},
        )
    token = auth.removeprefix("Bearer ").strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "unauthorized", "detail": "missing bearer token"},
        )
    try:
        claims = TokenService(settings).verify(token)
    except UnauthorizedError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": exc.code, "detail": exc.detail},
        ) from None
    if session is None:
        return CurrentUser(subject=claims.subject, roles=claims.roles, jti=claims.jti)
    users = SqlAlchemyUserRepository(session)
    user = await users.get_by_id(claims.subject)
    if user is None or not user.active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "UNAUTHORIZED", "detail": "user is inactive or unavailable"},
        )
    if not await users.is_session_active(user.id, claims.jti):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "unauthorized", "detail": "session is revoked or unavailable"},
        )
    roles = await users.roles_for(user.id)
    return CurrentUser(subject=claims.subject, roles=roles, jti=claims.jti)


def enforce_login_rate_limit(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    """Throttle password verification before Argon2 work begins."""
    ip = request.client.host if request.client else "unknown"
    if not get_limiter(settings).allow(f"login:ip:{ip}"):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "RATE_LIMITED", "detail": "rate limit exceeded"},
        )


def require_any_role(*roles: str) -> Any:
    def _check(user: Annotated[CurrentUser, Depends(authorize_token)]) -> CurrentUser:
        if not any(has_role(user.roles, role) for role in roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "FORBIDDEN",
                    "detail": f"requires one of roles: {', '.join(roles)}",
                },
            )
        return user

    return _check


def require_role(role: str) -> Any:
    """Single-role gate; hierarchy-aware since FAZ 014."""
    return require_any_role(role)


# ---------------------------------------------------------------- tenancy (BC-1)


async def get_tenant_context(
    request: Request,
    settings: SettingsDep,
    session: SessionDep,
    user: Annotated[CurrentUser, Depends(authorize_token)],
) -> TenantContext:
    """Resolve the request's tenant from the ``SC_TENANT_HEADER`` header.

    BC-1 boundary contract: the tenant context enters at the boundary and
    nothing reaches back into BC-1's model. Missing header -> 400; unknown
    tenant id -> 404.
    """
    try:
        return await resolve_tenant_context(
            SqlAlchemyTenantRepository(session),
            request.headers.get(settings.tenant_header),
            user.subject,
        )
    except TenantRequiredError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": exc.code, "detail": exc.detail},
        ) from None
    except NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": exc.code, "detail": exc.detail},
        ) from None
    except ForbiddenError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": exc.code, "detail": exc.detail},
        ) from None


TenantContextDep = Annotated[TenantContext, Depends(get_tenant_context)]
