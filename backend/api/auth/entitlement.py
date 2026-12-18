"""Decide access using only the configured claim in a validated ID token."""

from api.auth.config import AuthSettings


def has_application_grant(
    claims: dict[str, object], settings: AuthSettings
) -> bool:
    """Match one exact grant in a string or a well-formed string array."""
    grant = claims.get(settings.entitlement_claim)
    if isinstance(grant, str):
        return bool(grant.strip()) and grant == settings.entitlement_value
    return (
        isinstance(grant, list)
        and all(isinstance(item, str) and item.strip() for item in grant)
        and settings.entitlement_value in grant
    )
