"""FastAPI auth dependencies: read the Bearer token, load the user, enforce roles."""

from collections.abc import Callable, Sequence
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import ValidationError

from app.core.security import (
    InvalidTokenError,
    TokenExpiredError,
    decode_access_token,
)
from app.db import SessionDep
from app.models import User
from app.schemas.auth import Role, TokenPayload

# auto_error=False: we send our own 401 instead of FastAPI's default error.
bearer_scheme = HTTPBearer(auto_error=False)


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_token_payload(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(bearer_scheme)
    ],
) -> TokenPayload:
    """Return the caller's token claims, or raise 401."""
    if credentials is None:
        raise _unauthorized("Not authenticated.")
    try:
        claims = decode_access_token(credentials.credentials)
    except TokenExpiredError:
        raise _unauthorized("Token has expired.") from None
    except InvalidTokenError:
        raise _unauthorized("Invalid token.") from None
    try:
        return TokenPayload.model_validate(claims)
    except ValidationError:
        # Signed by us but with unexpected claims, e.g. an unknown role.
        raise _unauthorized("Invalid token.") from None


def get_current_user(
    request: Request,
    payload: Annotated[TokenPayload, Depends(get_token_payload)],
    session: SessionDep,
) -> User:
    """Return the logged-in user from the database, or raise 401.

    Also stores it on `request.state.user` for code outside the route,
    such as middleware or logging.
    """
    try:
        user_id = payload.user_id
    except ValueError:
        # `sub` is not a number, so it can't be one of our user ids.
        raise _unauthorized("Invalid token.") from None
    user = session.get(User, user_id)
    if user is None:
        # The token is valid, but the user was deleted after it was issued.
        raise _unauthorized("User no longer exists.")
    if user.is_blocked:
        # 401 (not 403): the frontend treats 401 as "log out", so a blocked
        # user who is still in the app gets sent to the login page.
        raise _unauthorized("This account is blocked.")
    request.state.user = user
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(allowed: Sequence[Role]) -> Callable[..., User]:
    """Dependency factory: allow only users whose role is in `allowed`.

    The role is read from the database (via `get_current_user`), not from
    the token, so a role change or a deleted user takes effect immediately.
    """
    allowed_roles = frozenset(allowed)
    if not allowed_roles:
        raise ValueError("require_roles needs at least one role.")

    def check_role(user: CurrentUser) -> User:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to do this.",
            )
        return user

    return check_role
