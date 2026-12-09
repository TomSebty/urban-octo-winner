"""FastAPI auth dependencies: read the Bearer token and enforce roles."""

from collections.abc import Callable, Sequence
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import ValidationError

from app.core.security import (
    InvalidTokenError,
    TokenExpiredError,
    decode_access_token,
)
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


def require_roles(allowed: Sequence[Role]) -> Callable[..., TokenPayload]:
    """Dependency factory: allow only callers whose role is in `allowed`."""
    allowed_roles = frozenset(allowed)
    if not allowed_roles:
        raise ValueError("require_roles needs at least one role.")

    def check_role(
        payload: Annotated[TokenPayload, Depends(get_token_payload)],
    ) -> TokenPayload:
        if payload.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to do this.",
            )
        return payload

    return check_role
