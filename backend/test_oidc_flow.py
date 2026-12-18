"""Exercise auth routes and token validation with a local provider fixture."""

import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from api.auth.store import AuthStoreUnavailable, InMemoryAuthStore
from tests.support.oidc_stub import (
    ATTEMPT_COOKIE,
    CALLBACK,
    CLAIM,
    GRANT,
    ISSUER,
    SESSION_COOKIE,
)
from tests.support.oidc_stub import expect as _expect
from tests.support.oidc_stub import expect_retry as _retry_response
from tests.support.oidc_stub import open_browser as _browser
from tests.support.oidc_stub import start_attempt as _start


def test_hosted_handoff_and_valid_return() -> None:
    """FEAT-001 / TASK-002 / AC-002: Verify signed return and persistence."""
    async def exercise() -> None:
        store = InMemoryAuthStore()
        async with _browser(store) as (client, stub):
            state = await _start(client, stub)
            response = await client.get(CALLBACK, params={
                "state": state, "code": "provider-code", "iss": ISSUER,
            })
            _expect(response.headers["location"] == "/", "Not fixed home")
            _expect(response.headers["cache-control"] == "no-store", "Cached")
            cookie = response.cookies[SESSION_COOKIE]
            headers = " ".join(response.headers.get_list("set-cookie"))
            _expect(
                "Secure" in headers and "HttpOnly" in headers, "Cookie flags",
            )
            _expect(
                "SameSite=lax" in headers and "Max-Age=0" in headers, "Expiry",
            )
            _expect(
                ATTEMPT_COOKIE not in client.cookies, "Binding not cleared",
            )
            session = await store.resolve_session(cookie)
            _expect(session is not None and session.entitled, "Not persisted")
            _expect(stub.exchanges == 1, "Expected one exchange")

    asyncio.run(exercise())


@pytest.mark.parametrize(("overrides", "trusted_signature"), [
    ({CLAIM: None}, True),
    ({CLAIM: "PORTAL:ACCESS"}, True),
    ({CLAIM: [GRANT, {}]}, True),
    ({"nonce": "wrong"}, True),
    ({"aud": "another-client"}, True),
    ({"exp": 1}, True),
    ({"iss": "https://other-issuer.example"}, True),
    ({}, False),
])
def test_denied_return_retries_with_fresh_attempt(
    overrides: dict, trusted_signature: bool,
) -> None:
    """FEAT-001 / TASK-002 / AC-003: Reject bad grants and token claims."""
    async def exercise() -> None:
        async with _browser(InMemoryAuthStore()) as (client, stub):
            state = await _start(client, stub)
            original = stub.authorization
            binding = client.cookies[ATTEMPT_COOKIE]
            stub.claim_overrides = overrides
            stub.trusted_signature = trusted_signature
            response = await client.get(CALLBACK, params={
                "state": state, "code": "provider-code", CLAIM: GRANT,
            })
            _retry_response(response)
            _expect(stub.exchanges == 1, "Denied before exchange")
            _expect(
                ATTEMPT_COOKIE not in client.cookies, "Binding not cleared",
            )
            await _start(client, stub)
            for key in ("state", "nonce", "code_challenge"):
                _expect(
                    stub.authorization[key] != original[key], "Reused state",
                )
            _expect(
                client.cookies[ATTEMPT_COOKIE] != binding, "Reused binding",
            )

    asyncio.run(exercise())


def test_incomplete_and_replayed_returns_do_not_exchange() -> None:
    """FEAT-001 / TASK-002 / AC-003: Bind callbacks and consume errors once."""
    async def exercise() -> None:
        async with _browser(InMemoryAuthStore()) as (client, stub):
            state = await _start(client, stub)
            binding = client.cookies[ATTEMPT_COOKIE]
            code = {"state": state, "code": "provider-code"}
            _retry_response(await client.get(CALLBACK, params=code, headers={
                "cookie": f"{ATTEMPT_COOKIE}={token_urlsafe(32)}",
            }))
            _expect(client.cookies[ATTEMPT_COOKIE] == binding, "Lost binding")
            _retry_response(await client.get(CALLBACK, params={
                **code, "error": "access_denied",
                "error_description": "hidden",
            }))
            _expect(
                ATTEMPT_COOKIE not in client.cookies, "Binding not cleared",
            )
            _retry_response(await client.get(CALLBACK, params=code, headers={
                "cookie": f"{ATTEMPT_COOKIE}={binding}",
            }))
            _expect(
                stub.exchanges == 0, "Exchanged incomplete or replayed code",
            )

    asyncio.run(exercise())


def test_session_write_failure_issues_no_cookie() -> None:
    """FEAT-001 / TASK-002 / AC-003: Fail closed on session write failure."""
    class RejectSessionStore(InMemoryAuthStore):
        async def create_session(self, **_):
            raise AuthStoreUnavailable("Synthetic write failure")

    async def exercise() -> None:
        async with _browser(RejectSessionStore()) as (client, stub):
            state = await _start(client, stub)
            _retry_response(await client.get(CALLBACK, params={
                "state": state, "code": "provider-code",
            }))
            _expect(
                stub.exchanges == 1, "Failure did not exercise persistence",
            )
            _expect(
                ATTEMPT_COOKIE not in client.cookies, "Binding not cleared",
            )

    asyncio.run(exercise())


@pytest.fixture
def page_options(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict:
    """Bind the fixture home through the deployment setting."""
    dist = tmp_path / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    login_source = Path(__file__).resolve().parents[1] / "frontend/index.html"
    (dist / "index.html").write_bytes(login_source.read_bytes())
    (assets / "shell.js").write_text("export {};", encoding="utf-8")
    home = tmp_path / "home.html"
    home.write_text("<main>Private home</main>", encoding="utf-8")
    monkeypatch.setenv("LOGIN_TEST_HOME_DOCUMENT", str(home))
    other = tmp_path / "other.html"
    other.write_text("<main>Private other page</main>", encoding="utf-8")
    return {
        "frontend_dist": dist,
        "protected_pages": {"/other": other},
    }


def test_active_session_redirects_login_even_on_retry(page_options) -> None:
    """FEAT-001 / TASK-003 / AC-004: Send active sessions to fixed home."""
    async def exercise() -> None:
        store = InMemoryAuthStore()
        session = await store.create_session(
            issuer=ISSUER, subject="employee", entitled=True,
            expires_at=datetime.now(UTC) + timedelta(minutes=1),
        )
        async with _browser(store, **page_options) as (client, stub):
            client.cookies.set(SESSION_COOKIE, session.session_id)
            for path in ("/login", "/login?retry=1&next=/other"):
                response = await client.get(path)
                _expect(response.status_code == 303, "Served login instead")
                _expect(response.headers["location"] == "/", "Not fixed home")
                _expect(response.headers["cache-control"] == "no-store", "Cached")
            _expect(not stub.authorization, "Started provider automatically")

    asyncio.run(exercise())


def test_development_login_does_not_require_hosted_build(tmp_path: Path) -> None:
    """88aab01b795d488e9fc3026a22e4edcb TASK-004 AC-006: Select dev view."""
    async def exercise() -> None:
        async with _browser(
            InMemoryAuthStore(), frontend_dist=tmp_path / "not-built",
        ) as (client, stub):
            dev_headers = {"X-Login-Shell-Mode": "vite"}
            for suffix, has_retry in (("", False), ("?retry=1", True)):
                login = await client.get(f"/login{suffix}", headers=dev_headers)
                _expect(login.status_code == 200, "Dev login unavailable")
                _expect(
                    login.headers.get("x-login-shell-fragment") == "1",
                    "Dev fragment not identified",
                )
                _expect(
                    login.text == (
                        '<meta name="login-retry" content="1">'
                        if has_retry else ""
                    ),
                    "Wrong development view",
                )
            hosted = await client.get("/login")
            _expect(hosted.status_code == 503, "Missing build not detected")
            private = await client.get("/", headers=dev_headers)
            _expect(private.status_code == 303, "Served protected page")
            _expect(not stub.authorization, "Started provider automatically")

    asyncio.run(exercise())


def test_protected_navigation_then_eligible_sign_in(page_options) -> None:
    """FEAT-001 / TASK-003 / AC-005: Guard pages and land at fixed home."""
    async def exercise() -> None:
        async with _browser(InMemoryAuthStore(), **page_options) as browser:
            client, stub = browser
            for path in ("/", "/other?next=/other"):
                response = await client.get(path)
                _expect(response.status_code == 303, "Served protected page")
                _expect(response.headers["location"] == "/login", "Kept path")
                _expect(not response.content, "Leaked protected document")
                _expect(response.headers["cache-control"] == "no-store", "Cached")
            for path in ("/index.html", "/home.html", "/missing"):
                _expect((await client.get(path)).status_code == 404, "Fallback")
            asset = await client.get("/assets/shell.js")
            _expect(asset.status_code == 200, "Public asset unavailable")

            marker = 'name="login-retry" content="1"'
            for params, show_retry in (
                ({"retry": "1", "message": "private-marker"}, True),
                ({"retry": "01"}, False),
                ({"retry": ["1", "1"]}, False),
                ({"message": "private-marker", "next": "/other"}, False),
            ):
                login = await client.get("/login", params=params)
                _expect(login.status_code == 200, "Login unavailable")
                _expect((marker in login.text) == show_retry, "Wrong retry")
                _expect("private-marker" not in login.text, "Echoed input")
                _expect("/other" not in login.text, "Echoed destination")
                _expect(login.headers["cache-control"] == "no-store", "Cached")
                _expect("location" not in login.headers, "Redirected login")
                _expect(not login.cookies, "Login created a cookie")

            state = await _start(client, stub)
            callback = await client.get(CALLBACK, params={
                "state": state, "code": "provider-code", "next": "/other",
            })
            _expect(callback.headers["location"] == "/", "Resumed other page")
            home = await client.get(callback.headers["location"])
            _expect(home.status_code == 200, "Home unavailable after sign-in")
            _expect("Private home" in home.text, "Wrong home document")
            _expect(home.headers["cache-control"] == "no-store", "Cached")
            other = await client.get("/other")
            _expect("Private other page" in other.text, "Wrong other document")

    asyncio.run(exercise())


@pytest.mark.parametrize(
    "session_kind", ["unknown", "expired", "denied", "outage", "adapter_bug"],
)
def test_invalid_sessions_never_open_home(
    page_options, session_kind, caplog: pytest.LogCaptureFixture,
) -> None:
    """FEAT-001 / TASK-003 / AC-005: Reject unusable session records."""
    class UnavailableStore(InMemoryAuthStore):
        async def resolve_session(self, session_id):
            if session_kind == "outage":
                raise AuthStoreUnavailable("Synthetic lookup detail")
            raise TypeError("Synthetic lookup detail")

    async def exercise() -> None:
        now = datetime.now(UTC)
        store = (
            UnavailableStore() if session_kind in {"outage", "adapter_bug"}
            else InMemoryAuthStore(clock=lambda: now - timedelta(minutes=5))
        )
        session_id = token_urlsafe(32)
        if session_kind in {"expired", "denied"}:
            expiry_delta = -1 if session_kind == "expired" else 1
            session = await store.create_session(
                issuer=ISSUER, subject="employee",
                entitled=session_kind != "denied",
                expires_at=now + timedelta(minutes=expiry_delta),
            )
            session_id = session.session_id
        async with _browser(store, **page_options) as (client, _):
            client.cookies.set(SESSION_COOKIE, session_id)
            response = await client.get("/")
            _expect(response.status_code == 303, "Opened protected home")
            _expect(response.headers["location"] == "/login", "Wrong redirect")
            _expect(not response.content, "Leaked protected document")
            _expect((await client.get("/login")).status_code == 200, "No login")

    asyncio.run(exercise())
    if session_kind == "outage":
        _expect("session store unavailable" in caplog.text, "Missing warning")
    if session_kind == "adapter_bug":
        _expect(
            "Unexpected application session store failure" in caplog.text,
            "Missing adapter error",
        )
    _expect("Synthetic lookup detail" not in caplog.text, "Leaked details")
