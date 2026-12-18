# Employee login launch acceptance

**Launch decision: not ready. KPI-001: pending.** The local identity stub and
store double are test-only. They exercise application contracts but do not
confirm the company identity registration, managed store, or hosted controls.
Do not include the stub in staging or production images. Record evidence by
environment and release revision; keep raw credentials, tokens, cookies,
callback parameters, and employee identifiers out of this document.

## Environment binding and staging contract

Confirm the items below with the owning teams. Keep separate staging and
production identity registrations, client IDs, credentials, callback URIs,
and environment-specific store bindings. Do not copy staging credentials or
test accounts to production. Use the approved secret manager to inject
credentials into the backend only. See [backend deployment gates](../backend/AUTH_DEPLOYMENT.md)
for the existing runtime wiring and ingress requirements.

| Gate | Evidence to capture | Status |
| --- | --- | --- |
| ARC-OQ-001 / 008 / DEP-002 | Application and identity owners confirm the app name, code ownership, same-origin HTTPS deployment, final login/callback/home paths, and protected-page inventory. Mount the real private home document and choose a distinct protected page for journey 6. | Pending |
| ARC-OQ-002 / 008 | Identity team confirms each environment's issuer, client registration, audience, callback mode and exact HTTPS URI, grant claim/value, client authentication, and token signing algorithms. Capture sanitized registration and staging contract evidence. | Pending |
| ARC-OQ-003 | Platform confirms product/version, binding, and shared-store access. Wire the approved adapter through `create_app(managed_store_factory=...)`; do not use memory in hosted deployments. Verify cross-instance consume and session resolution, TTL boundaries, concurrent/replayed consume, and fail-closed store outage. | Pending; local double only |
| ARC-OQ-004 | Application and identity owners approve attempt/session TTLs, cookie scope and attributes, and grant recheck behavior after expiry. Verify deployed behavior against the approved settings. | Pending |
| ARC-OQ-005 / 006 | Data, audit, and platform owners approve classifications, retention, encryption, secrets, telemetry destinations, audit fields, and alert bindings. Verify ingress and export redaction with synthetic markers before real traffic. | Pending |

From the **running staging application**, confirm discovery issuer and the
ID-token issuer match the approved allowlist, the audience matches the
staging registration, and the signed claim grants access only on the approved
value. Verify that the browser handoff uses the registered callback URI and
mode and the backend exchange uses the registered client authentication
method. The implementation currently accepts query-mode callbacks only and
uses `/login`, `/api/auth/login`, `/auth/callback`, and `/` as working
defaults; these are not confirmed company registration values. A different
approved callback profile requires an application change and re-verification.

## Staging journeys (KPI-001)

Run on the real hosted identity integration with approved staging accounts
both with and without the application grant. Use a fresh browser session
except where the journey explicitly requires an active session. Record the
release revision, run date, reviewer, Pass/Fail, and sanitized evidence
reference for each journey. Pending means not run, not passed or failed.

| # | Journey and expected result | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Open login without a session. Verify **Sign in** and no credential fields; select it and confirm a top-level handoff to the approved company sign-in page. | Pending | — |
| 2 | Complete hosted sign-in with the grant. Verify the approved application home opens and is usable. | Pending | — |
| 3 | Authenticate without the grant. Verify no application session is established and direct navigation cannot display protected content. | Pending | — |
| 4 | Use an approved provider path that returns without a session. Verify the incomplete message and that **Sign in** starts a fresh hosted attempt. | Pending | — |
| 5 | With the active session from an eligible sign-in, open login again. Verify fixed home opens without another sign-in prompt. | Pending | — |
| 6 | Open the separate protected page without a session. Verify redirection to login with no protected content; complete eligible sign-in and verify fixed home opens, not the original page. | Pending | — |

Record KPI-001 as **Pass** only after all agreed launch acceptance tests
pass. Record **Fail** for a run with any failed agreed test. Leave it pending
when the evidence set is incomplete; it is not a release approval.

## Separate security and accessibility evidence

Under PRD OQ-001 / ARC-OQ-007, obtain the agreed company checklists from the
security and accessibility owners and record their results separately from
the staging journeys. For security, capture negative callback and session
checks, deployed cookie policy, and redaction across ingress, application,
audit, and tracing, using approved synthetic inputs. For accessibility,
capture the agreed evidence on the initial and retry views and the hosted
handoff, with ownership for any checks on the provider's page. Record each
owner, policy reference, result, and evidence location. Both sign-offs are
pending; local tests are not a substitute for either.

## Observability and platform validation

The application emits local audit and platform outcomes. Central delivery,
counters, dashboards, traces, and alerts have not been verified or wired to
company destinations. Under ARC-OQ-006 and ARC-OQ-009, the platform and audit
owners must configure and evidence the approved bindings before launch:

- Route the audit and operational streams separately. Verify sanitized
  delivery and approved access and retention. Do not export callback query
  strings, cookies, authorization headers, provider bodies, or raw IDs.
- Count requests, outcomes, and errors using bounded route templates and
  fixed outcome/error categories. Treat expected redirects, grant denials,
  and incomplete returns separately from failures. Report observable hosted
  dependency failures and timings separately from application/store signals.
  Do not infer a result when an employee never returns to the application.
- Publish route latency dashboards. In staging, capture sanitized FastAPI
  request spans for the application-owned login routes (login page, sign-in
  start, and callback). Verify that store and server-to-server provider spans,
  when those calls occur, share the originating request's trace ID and are
  descendants of its request span. Record sanitized trace examples showing
  request and dependency timings so slow requests can be attributed without
  including employee interaction time on the hosted page.
- Exercise availability, latency, and failure alerts; record each destination,
  acknowledged owner, and drill evidence.
- Before the staging load run, record the approved route scope, availability
  threshold and success rules, window, latency percentile/limit, load
  profile, and dependency attribution. Run representative synthetic
  journeys on login, sign-in start, and callback under that load. Exclude
  employee interaction time on the hosted provider page, and keep observable
  provider timings distinct. Record results and evidence against the
  approved rules, not against guessed targets.

Platform validation: **pending**. No company endpoints, staging accounts,
shared-store binding, telemetry destinations, or approved load targets were
supplied for this run. BuildIQ's existing build, lint, coverage, and security
gates still apply before launch.
