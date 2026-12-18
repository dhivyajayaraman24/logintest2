# Architecture Requirements Document (ARD)

## Document Metadata

- **Product/Application:** TBD — application team to confirm (ARC-OQ-001).
- **Version:** 1.0

---

## 1. Architecture Summary

This document covers one feature, **FEAT-001 — Hosted Employee Login**, for the new application at a mid-market company. React renders a single **Sign in** action. FastAPI owns the OpenID Connect (OIDC) flow, checks application access, and enforces the application session. Both run under one origin on the existing company application platform. Credentials are entered only on the company’s hosted sign-in page. After successful sign-in, eligible employees always land on the application home page.

## 2. Architecture Drivers

- PRD-FR-001 — Provide hosted employee sign-in, enforce application access grants, and handle retry, active sessions, and unauthenticated visits to protected pages.
- PRD-NFR-001 — Meet the company’s existing security and accessibility standards for the page and integration.
- CON-001 — Reuse the company’s existing authentication service and hosted sign-in page.
- CON-002 — No additional formal compliance review is required.
- CON-003 — Deliver with the new application launch; there is no separate login deadline or budget cap.

## 3. Architecture Principles

1. Keep credential entry and management with the company identity service.
2. Enforce authorization on the server. A successful identity-provider sign-in does not by itself grant application access.
3. Reuse established repository and platform patterns where appropriate.
4. Keep presentation, orchestration, domain, integration, and persistence concerns separated.

## 4. System Context

### 4.1 Actors

- **Employee with an application grant** — Signs in using an existing company account and reaches the application home page.
- **Employee without an application grant** — May authenticate with the company identity service but cannot access protected application content.
- **Company identity team** — Owns the hosted service, application registrations, and access grants.
- **Application team** — Owns the login page, FastAPI integration, session enforcement, and application-side validation.

### 4.2 External Systems

| ID | System | Purpose | Interface | Owner |
|---|---|---|---|---|
| EXT-001 | Company authentication service | Authenticate employees and assert application access | OIDC browser redirects and HTTPS discovery, signing-key, and token endpoints | Company identity team |
| EXT-002 | Company-managed session store | Persist short-lived sign-in state and application sessions | Platform-approved store interface; product and binding TBD (ARC-OQ-003) | Company platform team (assumption; ARC-OQ-003) |
| EXT-003 | Company platform security and observability services | Manage secrets and encryption; receive logs, audit events, metrics, and traces | Platform-managed bindings; exact destinations and controls TBD (ARC-OQ-006) | Company platform team (assumption; ARC-OQ-006) |

## 5. Technology Stack

| Layer | Technology | Version/Constraint | Rationale |
|---|---|---|---|
| Frontend | React | Use the repository-supported React stack | Standard frontend technology stack for generated applications. |
| Backend | FastAPI | Use the repository-supported FastAPI stack | Standard backend API technology stack for generated applications. |
| Data | Existing company-managed session store | Product, version, and binding TBD (ARC-OQ-003) | Keeps sign-in state and sessions server-side without adding an application database. |
| Hosting | Existing company application platform | One HTTPS origin for React and FastAPI per hosted environment | Keeps browser navigation and application session handling same-origin. |

## 6. Logical Architecture

### 6.1 Components

#### COMP-001 — React Login Page

- **Responsibility:** Present one **Sign in** action and a short retry message when sign-in does not complete. Do not render credential fields.
- **Inputs:** Login route and a non-sensitive retry indicator.
- **Outputs:** Accessible login or retry view; browser navigation to the FastAPI sign-in start operation.
- **Dependencies:** COMP-002 and platform routing.
- **Repository Area:** `TBD` (ARC-OQ-001).

#### COMP-002 — FastAPI Sign-In and Session Enforcement

- **Responsibility:** Handle the hosted sign-in round trip, validate identity and entitlement, create and enforce sessions, and route employees to login or home as appropriate.
- **Inputs:** Browser navigation, callback response, session cookie, and server-side OIDC configuration.
- **Outputs:** Hosted sign-in redirect, home or retry redirect, application session cookie on success, and access decisions for protected requests.
- **Dependencies:** COMP-003, EXT-001, EXT-003, and the application home page.
- **Repository Area:** `TBD` (ARC-OQ-001).

#### COMP-003 — Sign-In State and Session Persistence

- **Responsibility:** Store and consume temporary sign-in records and store, resolve, and expire application sessions.
- **Inputs:** Browser-bound sign-in transaction data and validated session attributes from COMP-002.
- **Outputs:** One-time transaction lookup, session lookup, and expiry or deletion results.
- **Dependencies:** EXT-002.
- **Repository Area:** `TBD` (ARC-OQ-001).

### 6.2 Data Flow

1. FastAPI checks the application session before serving the login view or a protected page. An active session on the login route goes directly to home. A protected-page request without a valid session goes to login before any protected content is returned.
2. The employee selects **Sign in**. FastAPI creates a short-lived transaction with state, nonce, and PKCE material, binds it to the initiating browser, and redirects to the hosted sign-in page.
3. The hosted service returns an authorization code and state or an error. FastAPI validates the callback against the browser-bound transaction, consumes the transaction once, exchanges a valid code server-to-server, and validates the ID token.
4. FastAPI checks the application-specific role or entitlement in the validated ID token. Only an eligible employee receives a fresh application session. The browser receives an opaque session ID in a cookie and is redirected to home, never to the originally requested page.
5. If sign-in does not produce a valid session, FastAPI returns the browser to login with a generic message such as “Sign-in didn’t complete. Try again.” Selecting **Sign in** starts a new transaction. Protected content remains unavailable.

## 7. Architecture Decisions

### ARD-DEC-001 — Hosted OIDC and Entitlement-Based Access

- **Status:** Accepted
- **Related Requirements:** PRD-FR-001, PRD-NFR-001

**Decision**

Use OIDC Authorization Code flow with PKCE through the existing authentication service. FastAPI validates the ID token and checks its application-specific role or entitlement before creating a session. Recheck entitlement at the next sign-in after the application session expires under company policy.

**Rationale**

Reuse the existing employee identity and access-grant systems without collecting credentials or adding a grant lookup to every protected request.

**Consequences**

- Grant changes are not picked up by an active application session; expiry and policy compatibility are tracked in ARC-OQ-004.
- The identity team owns registration and grants; the application team owns integration code and enforcement.

**Alternatives Considered**

- SAML and a managed gateway were not selected because the company confirmed OIDC with PKCE.
- Group membership, a separate entitlement API, and in-session rechecks were not selected; the agreed authorization source is the application-specific token claim at sign-in.

### ARD-DEC-002 — Same-Origin Application and Server-Side Sessions

- **Status:** Accepted
- **Related Requirements:** PRD-FR-001, PRD-NFR-001

**Decision**

Host React and FastAPI under one origin on the existing company platform. Use the company-managed session store for temporary sign-in state and application sessions. Keep only opaque transaction or session identifiers in application cookies.

**Rationale**

Keep session and transaction state off the browser and use the platform’s existing storage and routing controls.

**Consequences**

- The managed store is required to start and complete sign-in and to verify protected requests. A missing or unavailable session must not grant access.
- FastAPI instances share state through the managed store rather than relying on process-local storage.

**Alternatives Considered**

- Separate origins, encrypted client-side session records, and an application database were not selected in favor of the agreed same-origin platform and managed store.

### ARD-DEC-003 — Company-Managed Controls and Operations

- **Status:** Accepted
- **Related Requirements:** PRD-FR-001, PRD-NFR-001

**Decision**

Use company-managed secrets, encryption controls, central audit logging, dashboards, tracing, and alerting. Use a local identity stub for development and a separate staging identity registration for hosted end-to-end testing. Apply company platform availability and response-time targets to application-owned routes and track hosted sign-in separately where observable.

**Rationale**

Use established platform controls and verify the real identity integration before launch without relying on production identity registration in development.

**Consequences**

- Staging acceptance depends on a working staging registration and eligible and ineligible employee test accounts.
- Exact benchmarks, audit bindings, and applicable security and accessibility checks must be confirmed before acceptance testing.

**Alternatives Considered**

- A shared nonproduction identity registration and a separate login monitoring stack were not selected; staging has a separate registration and uses existing platform observability.

## 8. API and Integration Architecture

### ARD-API-001 — Login Page Navigation

- **Type:** REST
- **Operation/Topic:** `GET /login` (proposed path; assumption, ARC-OQ-008).
- **Provider:** COMP-002 routes the request; COMP-001 renders the page.
- **Consumers:** Employee browser; protected-page routing.
- **Authentication:** Public entry; FastAPI resolves an application session if present.
- **Versioning:** Application-internal browser route; no separate public API version.

**Request/Input Contract**

Optional application session cookie and non-sensitive retry indicator. No credentials or return destination.

**Response/Output Contract**

Redirect a valid application session to home. Otherwise serve the login view, adding the retry message when sign-in did not complete.

**Error Handling**

An invalid or expired session does not grant access. Opening the page or retry view does not itself start hosted sign-in.

### ARD-API-002 — Start Hosted Sign-In

- **Type:** REST
- **Operation/Topic:** `GET /auth/login` (proposed path; assumption, ARC-OQ-008).
- **Provider:** COMP-002.
- **Consumers:** Employee browser via the **Sign in** action.
- **Authentication:** No application session required; bind the transaction to the browser.
- **Versioning:** Application-internal browser route; OIDC governs the provider handoff.

**Request/Input Contract**

Browser navigation to start sign-in. No credentials or caller-supplied redirect destination.

**Response/Output Contract**

Create temporary state and redirect to the configured provider with the registered callback, state, nonce, and PKCE challenge.

**Error Handling**

If sign-in cannot be started, show the generic retry state without opening a session. A deliberate retry starts a new transaction; it does not reuse an earlier one.

### ARD-API-003 — OIDC Callback and Provider Exchange

- **Type:** REST
- **Operation/Topic:** `GET /auth/callback` (proposed path and query-response mode; assumption, ARC-OQ-002 and ARC-OQ-008). FastAPI exchanges the code with the provider’s configured HTTPS token endpoint.
- **Provider:** COMP-002 provides the callback; EXT-001 provides the OIDC endpoints.
- **Consumers:** Employee browser delivers the callback; COMP-002 consumes the provider endpoints.
- **Authentication:** Browser-bound state, PKCE, nonce, validated ID token, and the identity team’s registered client authentication method (ARC-OQ-002).
- **Versioning:** OIDC provider contract per environment; the callback path must match the registration.

**Request/Input Contract**

An authorization code and state, or a provider error response. Use the registered callback and server-side PKCE verifier for the exchange. The exact entitlement claim and allowed value are TBD (ARC-OQ-002).

**Response/Output Contract**

For a validated, entitled employee, issue a fresh application session and redirect to the fixed home destination. Otherwise return to the login retry view without issuing a session or exposing provider details.

**Error Handling**

Reject missing, mismatched, expired, or consumed transactions, invalid tokens, and missing grants. Do not replay a callback or reuse a code; retry starts a fresh sign-in. Record a sanitized outcome that distinguishes access denial from application or provider failure where observable.

### ARD-API-004 — Protected Page Session Enforcement

- **Type:** REST
- **Operation/Topic:** `GET` on application home and other protected page routes; exact route inventory TBD (ARC-OQ-008).
- **Provider:** COMP-002.
- **Consumers:** Employee browser.
- **Authentication:** Valid, unexpired application session resolved server-side.
- **Versioning:** Follows the application’s page-routing contract.

**Request/Input Contract**

Protected-page navigation with an optional opaque session cookie.

**Response/Output Contract**

Serve protected content only after a valid session is resolved. Without one, redirect to login without preserving the originally requested page as a post-login destination.

**Error Handling**

Expired, missing, or unresolvable sessions do not authorize the request. A store failure must not expose protected content.

## 9. Data Architecture

### DATA-001 — Temporary Sign-In Transaction

- **Purpose:** Bind the callback to the initiating browser and support state, nonce, and PKCE validation.
- **System of Record:** EXT-002.
- **Classification:** Confidential (assumption; ARC-OQ-005).
- **Retention:** Delete after use or expiry. The exact transaction lifetime is TBD (ARC-OQ-004).
- **Key Relationships:** One browser-bound transaction per sign-in attempt; only successful validation can lead to DATA-002.

### DATA-002 — Application Session

- **Purpose:** Record the authenticated employee and the application access decision needed for protected requests.
- **System of Record:** EXT-002 for application sessions; EXT-001 remains authoritative for employee identity and application grants.
- **Classification:** Confidential (assumption; ARC-OQ-005).
- **Retention:** Delete at company-policy expiry. The exact expiry settings are TBD (ARC-OQ-004).
- **Key Relationships:** An opaque browser session ID resolves to one server-side session associated with a validated employee identity and entitlement decision. Do not retain raw OIDC tokens in the session record.

### DATA-003 — Sign-In Audit Event

- **Purpose:** Record sanitized sign-in outcomes, including access denials, for company audit and investigation.
- **System of Record:** EXT-003 central audit service.
- **Classification:** TBD (ARC-OQ-005).
- **Retention:** Follow the central audit policy; exact schedule and required fields are TBD (ARC-OQ-005 and ARC-OQ-006).
- **Key Relationships:** Corresponds to a sign-in outcome; use approved correlation metadata rather than credentials, session IDs, codes, or tokens.

### Data Migration

- **Required:** No.
- **Approach:** Not applicable. Reuse existing company accounts and grants; do not migrate them into application storage.

## 10. Security Architecture

### ARD-SEC-001 — Protect Hosted Sign-In and Application Access

- **Related Requirements:** PRD-FR-001, PRD-NFR-001

The implementation must:

- Use OIDC Authorization Code flow with PKCE, browser-bound single-use state, and nonce validation. Validate the ID token signature against trusted provider keys and verify issuer, audience, expiry, nonce, and other claims required by the registered OIDC profile.
- Check the configured entitlement before creating a session. Enforce an unexpired server-side session before returning protected content, including on direct navigation.
- Use opaque identifiers in `Secure` and `HttpOnly` cookies with a `SameSite` policy compatible with the approved callback mode (ARC-OQ-002 and ARC-OQ-004). Issue a fresh session identifier after successful sign-in.
- Meet existing company security and accessibility standards for the login page and hosted integration. Confirm the applicable checklist under ARC-OQ-007; no additional formal compliance review is required.

The implementation must not:

- Collect employee credentials, expose OIDC tokens to React, or grant access based on an unvalidated token or a browser-supplied entitlement.
- Accept untrusted post-authentication destinations or recreate sessions from consumed callbacks.
- Record credentials, raw tokens, authorization codes, PKCE verifiers, client secrets, or raw transaction and session identifiers in logs, traces, metrics, or audit events.

### Security Controls

- **Authentication:** Company-hosted OIDC with PKCE; FastAPI handles callback validation and token exchange.
- **Authorization:** Check the application-specific role or entitlement from the validated ID token at session creation; enforce the resulting session on protected requests and recheck the entitlement on the next sign-in after expiry.
- **Secrets Management:** Use the company platform’s managed secret store for confidential client material, if required by the registration, and for managed-store credentials. Do not embed secrets in frontend bundles or repository configuration.
- **Encryption:** Use HTTPS and the company platform’s approved in-transit encryption for integration and store connections, and approved at-rest encryption for managed persistence and audit records.
- **Audit Logging:** Record approved success, denial, and failure outcomes in central audit logging. Apply company-approved fields, redaction, and retention (ARC-OQ-005 and ARC-OQ-006).
- **Dependency/CVE Scanning:** Enforced by BuildIQ's build checks
- **SBOM:** Not in scope for now

## 11. Reliability, Performance, and Scalability

### ARD-OPS-001 — Application Route Availability

- **Target:** Meet the existing platform availability objective for the application-owned login, sign-in start, and callback routes. The threshold, measurement window, success criteria, and dependency-attribution rules are TBD (ARC-OQ-009). Track hosted sign-in separately where observable.
- **Validation Method:** Run representative synthetic journeys in staging with platform monitoring enabled. Apply the platform’s success criteria and measurement rules; verify expected redirects and denials are distinguished from application failures and that observable provider failures are reported separately.

### ARD-OPS-002 — Application Route Response Time

- **Target:** Meet the existing platform response-time objective for the application-owned login routes. The percentile, latency limit, and representative load profile are TBD (ARC-OQ-009). Exclude time spent interacting with the hosted sign-in page; report observable provider dependency timing separately according to the platform measurement rules.
- **Validation Method:** Exercise the application-owned routes under the agreed staging load profile. Compare per-route latency distributions with the platform target and use traces to distinguish application processing and dependency time.

## 12. Observability

- **Logging:** Use platform central logs for sanitized application events and the central audit destination for approved sign-in outcomes. Distinguish incomplete sign-in, access denial, application failure, and observable provider failure.
- **Metrics:** Track request counts, outcome counts, errors, and route latency using the platform’s existing dashboards. Report observable hosted sign-in failures separately; do not infer results for browser journeys that never return to the application.
- **Tracing:** Use platform tracing for FastAPI, managed store operations, and server-side provider calls. Do not assume visibility into interactions on the hosted page.
- **Alerting:** Use existing platform alerts and ownership routing for login availability, latency, and failure signals. Confirm thresholds and destinations under ARC-OQ-006 and ARC-OQ-009.
- **Sensitive Data Restrictions:** Omit sensitive callback query values, cookies, and authorization headers from telemetry. Do not use employee identities or raw transaction or session identifiers as metric labels.

## 13. Deployment Architecture

- **Environments:** Local development uses an identity stub. Staging on the existing company platform uses a separate identity registration for full hosted acceptance testing. Production uses the company-hosted service and its production registration. The local stub is not deployed to either hosted environment.
- **Deployment Model:** Serve React and FastAPI under one HTTPS origin per hosted environment on the existing company application platform. Release to all eligible employees with the new application after all agreed acceptance tests pass.
- **Configuration Management:** Keep issuer, client registration, registered callback, entitlement mapping, session policy, and managed-store bindings in environment-specific server configuration. Store secrets only through the company-managed secret store. Exact values and bindings are tracked in Section 17.
- **Rollback:** Not in scope for now
- **Infrastructure as Code:** Not in scope for now

## 14. Testing Architecture

Required test levels:

- Unit tests — Verify entitlement decisions, session validity and expiry, retry-state handling, and fixed home routing.
- Integration tests — Verify the managed store transaction lifecycle and session enforcement, including that store failure cannot grant access.
- Contract tests — Verify the staging OIDC registration, callback mode, issuer, audience, entitlement claim, and configured client authentication against the identity team’s contract.
- End-to-end tests — Cover the six PRD-FR-001 acceptance criteria in staging: credential-free hosted handoff, eligible sign-in to home, grant denial, incomplete sign-in and retry, active-session routing, and unauthenticated protected-page navigation to login then home. Run the agreed accessibility checks under PRD-NFR-001.
- Security tests — Confirm that invalid or consumed transactions, invalid tokens, and missing grants produce no session or protected content. Verify cookie controls and telemetry redaction against the agreed company checks.
- Performance tests, where applicable — Run the staging availability and response-time validation in Section 11 using the confirmed platform measurements.

Minimum quality expectations:

- **Coverage Threshold:** Enforced by BuildIQ's build checks
- **Blocking Security Severity:** Enforced by BuildIQ's build checks
- **Required Build/Lint Checks:** Enforced by BuildIQ's build checks

Record pass/fail for all agreed acceptance tests before launch, as specified by KPI-001.

## 15. Architecture Constraints

- ARC-CON-001 — The implementation must follow the mandated technology stack in Section 5: React for the frontend and FastAPI for the backend.
- ARC-CON-002 — Use the existing company authentication service and hosted sign-in page. No application-hosted credential entry, new authentication backend, or application-managed access provisioning.
- ARC-CON-003 — Meet the company’s existing security and accessibility standards; no additional formal compliance review is required.
- ARC-CON-004 — Use the existing company application platform, a same-origin deployment, and the company-managed session store.
- ARC-CON-005 — Deliver the single hosted employee login feature with the new application. Release to all eligible employees after all agreed acceptance tests pass; no separate deadline or budget cap applies.
- ARC-CON-006 — Successful sign-in and login requests with a valid application session go to home. Do not restore a protected-page destination from before sign-in.

## 16. Risks and Trade-offs

| ID | Risk/Trade-off | Impact | Mitigation |
|---|---|---|---|
| ARC-RISK-001 | Provider registration or entitlement mapping is incorrect | Eligible employees cannot sign in, or access is granted incorrectly | Validate the staging contract and test accounts with and without grants before launch. |
| ARC-RISK-002 | Grant removal does not end an existing application session | An employee whose grant is removed may retain application access until session expiry | Confirm company-approved expiry and revocation policy (ARC-OQ-004); never extend an expired session without a new entitlement check. |
| ARC-RISK-003 | Identity service or managed session store is unavailable | Provider outages block new sign-in; store outages can block both sign-in and protected traffic | Fail closed, provide the retry state when possible, and distinguish application, store, and observable provider failures in platform monitoring. |

## 17. Open Architecture Questions

| ID | Question | Owner | Status | Decision/Due Date |
|---|---|---|---|---|
| ARC-OQ-001 | What is the application name, and which repository areas contain the React page, FastAPI integration, and store adapter? | Application team | Open | TBD |
| ARC-OQ-002 | What are the environment-specific OIDC registration values, callback response mode, client authentication method, and exact entitlement claim and allowed value? The query-mode callback is an assumption. | Company identity team | Open | Before staging integration testing |
| ARC-OQ-003 | Which managed-store product, version, binding, and operational owner apply? Platform-team ownership is an assumption. | Company platform team (proposed) | Open | Before store integration |
| ARC-OQ-004 | What are the policy-aligned transaction lifetime, application session expiry and cookie settings, and is rechecking grants only after expiry compatible with company revocation policy? | Application team, with company identity team | Open | Before staging acceptance testing |
| ARC-OQ-005 | Does company policy confirm Confidential for transaction and session records, and what classification and retention schedule apply to centrally stored audit events? | Company data classification and audit policy owners (proposed) | Open | Before staging acceptance testing |
| ARC-OQ-006 | Which approved secret, encryption, and telemetry bindings, audit fields, and alert destinations apply, and who owns them? Platform-team ownership is an assumption. | Company platform team (proposed), with central audit owner | Open | Before staging acceptance testing |
| ARC-OQ-007 | Which existing company security and accessibility checks apply to the login page and hosted integration? Resolves Product Requirements OQ-001. | Application team, with company security and accessibility owners (proposed) | Open | Before launch acceptance testing |
| ARC-OQ-008 | What are the final login, sign-in start, callback, home, and protected-page routes? The example paths in Section 8 are assumptions. | Application team, with company identity team for callback registration | Open | Before callback registration and route integration |
| ARC-OQ-009 | What are the exact platform availability and latency targets, measurement windows, load profile, and dependency-attribution rules? | Company platform team (proposed) | Open | Before staging performance validation |

## 18. Feature Mapping

| Feature | Relevant Components | Decision IDs | Interface IDs | Security IDs |
|---|---|---|---|---|
| FEAT-001 — Hosted Employee Login | COMP-001, COMP-002, COMP-003 | ARD-DEC-001, ARD-DEC-002, ARD-DEC-003 | ARD-API-001, ARD-API-002, ARD-API-003, ARD-API-004 | ARD-SEC-001 |