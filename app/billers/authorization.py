"""Authorization helpers for administrative Biller Catalog operations."""

from fastapi import HTTPException, Request, status


def require_admin(request: Request):
    """Require an authenticated Admin supplied by the application's auth layer.

    The project does not currently implement authentication middleware. The
    dependency intentionally fails closed until that middleware sets
    ``request.state.authenticated_user`` to the authenticated User model.
    """
    user = getattr(request.state, "authenticated_user", None)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication is required",
        )
    if getattr(user, "role", None) != "Admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin role is required",
        )
    return user
