"""Emit fixed auth events and omit sensitive request data from app logs."""

import logging
from enum import StrEnum


class Outcome(StrEnum):
    """Allowlist the only values recorded for sign-in outcomes."""

    SUCCESS = "success"
    GRANT_DENIED = "grant_denied"
    INCOMPLETE = "incomplete_sign_in"
    APPLICATION_FAILURE = "application_failure"
    STORE_FAILURE = "store_failure"
    PROVIDER_FAILURE = "provider_failure"


class _PathOnlyAccessFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if not isinstance(args, tuple) or len(args) != 5:
            return False
        _, method, target, version, status = args
        if not isinstance(target, str):
            return False
        record.args = ("-", method, target.partition("?")[0], version, status)
        return True


_ACCESS_FILTER = _PathOnlyAccessFilter()
_AUDIT = logging.getLogger("uvicorn.error.auth.audit")
_PLATFORM = logging.getLogger("uvicorn.error.auth.platform")


def configure_auth_logging() -> None:
    """Redact Uvicorn access targets and suppress provider transport traces."""
    logging.getLogger("uvicorn.access").addFilter(_ACCESS_FILTER)
    for name in ("authlib", "httpx", "httpx2", "httpcore", "httpcore2"):
        logging.getLogger(name).setLevel(logging.WARNING)


def record_outcome(outcome: Outcome) -> None:
    """Emit locally; hosted routing and redaction require platform setup."""
    if outcome in {
        Outcome.APPLICATION_FAILURE,
        Outcome.STORE_FAILURE,
        Outcome.PROVIDER_FAILURE,
    }:
        _PLATFORM.warning(
            "platform employee_sign_in outcome=%s", outcome.value,
        )
    else:
        _PLATFORM.info(
            "platform employee_sign_in outcome=%s", outcome.value,
        )
    _AUDIT.info("audit employee_sign_in outcome=%s", outcome.value)
