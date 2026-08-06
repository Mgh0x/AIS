"""Authentication endpoints — FAZ 013.

`POST /v1/auth/login` is the only route: it verifies credentials and returns a
bearer access token. It is deliberately the smallest surface that makes
authentication real and end-to-end testable; refresh/revocation and the rest
of the API surface land with the API milestones.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from scout.api.deps import (
    CurrentUser,
    SessionDep,
    SettingsDep,
    authorize_token,
    enforce_login_rate_limit,
)
from scout.api.schemas import LoginRequest, LoginResponse
from scout.features.auth.application import AuthService
from scout.features.auth.infrastructure import SqlAlchemyUserRepository
from scout.features.auth.password import build_argon2_hasher
from scout.features.auth.tokens import TokenService

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
async def login(
    body: LoginRequest,
    settings: SettingsDep,
    session: SessionDep,
    _: None = Depends(enforce_login_rate_limit),
) -> LoginResponse:
    service = AuthService(
        users=SqlAlchemyUserRepository(session),
        hasher=build_argon2_hasher(),
        tokens=TokenService(settings),
    )
    result = await service.authenticate(body.email, body.password)
    return LoginResponse(
        access_token=result.access_token,
        expires_in=result.expires_in,
        user={
            "id": result.user.id,
            "email": result.user.email,
            "display_name": result.user.display_name,
            "roles": result.roles,
        },
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    session: SessionDep,
    user: Annotated[CurrentUser, Depends(authorize_token)],
) -> Response:
    await SqlAlchemyUserRepository(session).revoke_session(user.subject, user.jti or "")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
