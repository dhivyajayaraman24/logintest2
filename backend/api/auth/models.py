"""Server-side DATA-001 and DATA-002 records; no OIDC token fields."""

from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictBool

RequiredText = Annotated[str, Field(min_length=1)]


class SignInAttempt(BaseModel):
    """Hold the short-lived secrets for a browser-bound OIDC round trip."""

    model_config = ConfigDict(
        frozen=True, extra="forbid", hide_input_in_errors=True
    )

    browser_binding: RequiredText = Field(repr=False)
    state: RequiredText = Field(repr=False)
    nonce: RequiredText = Field(repr=False)
    pkce_verifier: RequiredText = Field(repr=False)
    expires_at: AwareDatetime


class ApplicationSession(BaseModel):
    """Hold identity and entitlement already validated by the caller."""

    model_config = ConfigDict(
        frozen=True, extra="forbid", hide_input_in_errors=True
    )

    session_id: RequiredText = Field(repr=False)
    issuer: RequiredText
    subject: RequiredText = Field(repr=False)
    entitled: StrictBool
    expires_at: AwareDatetime
