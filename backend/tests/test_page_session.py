"""Exercise private-page routing through an eligible browser journey."""

import asyncio
from pathlib import Path

from api.auth.store import InMemoryAuthStore
from tests.support.oidc_stub import SESSION_COOKIE, Clock, browser, expect


def test_protected_navigation_then_fixed_home_and_expiry(
    tmp_path: Path,
) -> None:
    """FEAT-001 TASK-005 AC-008: Use fixed home until session expiry."""
    home = tmp_path / "home.html"
    home.write_text("<main>Test home</main>", encoding="utf-8")
    protected = tmp_path / "report.html"
    protected.write_text("<main>Private report</main>", encoding="utf-8")

    async def exercise() -> None:
        clock = Clock()
        store = InMemoryAuthStore(clock)
        async with browser(
            store, "granted",
            protected_pages={"/": home, "/report": protected},
        ) as journey:
            client = journey.client
            direct = await client.get("/report")
            expect(direct.status_code == 303, "Report not protected")
            expect(direct.headers["location"] == "/login", "Wrong login path")
            expect("Private report" not in direct.text, "Leaked report")

            state = await journey.start()
            callback = await journey.complete(state, return_to="/report")
            expect(callback.status_code == 303, "Not redirected after login")
            expect(callback.headers["location"] == "/", "Not fixed home")
            session_id = client.cookies[SESSION_COOKIE]
            session = await store.resolve_session(session_id)
            expect(session is not None and session.entitled, "No active grant")
            landing = await client.get(callback.headers["location"])
            expect(landing.status_code == 200, "Home not served")
            expect("Test home" in landing.text, "Did not serve protected home")

            login = await client.get("/login?retry=1&next=/report")
            expect(login.status_code == 303, "Prompted with active session")
            expect(login.headers["location"] == "/", "Overrode fixed home")
            expect(journey.provider.exchanges == 1, "Repeated sign-in")

            clock.advance(601)
            expired = await client.get("/")
            expect(expired.status_code == 303, "Expired session served home")
            expect(expired.headers["location"] == "/login",
                   "Wrong expiry path")
            expect("Test home" not in expired.text, "Leaked home after expiry")

    asyncio.run(exercise())
