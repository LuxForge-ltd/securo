from fastapi import HTTPException, status

from app.core.config import get_settings


def local_auth_enabled() -> bool:
    """True when the deployment still accepts local credentials.

    Never with ``AUTH_MODE=luxforge`` (LuxForge fork, sign-in hook 4): passwords then belong to
    the sign-in realm, so every route that would set or check a Securo password refuses, the way
    it does in OIDC-only mode.
    """
    settings = get_settings()
    return settings.local_auth_enabled and settings.auth_mode != "luxforge"


def require_local_auth_enabled() -> None:
    """Reject local credential operations when OIDC-only mode is active."""
    if not local_auth_enabled():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="LOCAL_AUTH_DISABLED",
        )
