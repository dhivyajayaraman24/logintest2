# Hosted sign-in deployment gates

- **Application home (DEP-002):** Package or mount the approved application
  home HTML outside the frontend build and any public asset tree. Set
  `LOGIN_TEST_HOME_DOCUMENT` to its absolute path in the FastAPI environment.
  FastAPI serves it at the configured home route only after resolving an
  active session. Until the document is supplied, entitled requests to home
  get an uncached 503 rather than a placeholder. Verify eligible sign-in
  reaches the bound home and that the document is not publicly accessible.
- **Managed store (ARC-OQ-003):** The `api.main:app` entry point has no approved
  store adapter yet. A binding name alone does not enable hosted sign-in: auth
  stays unavailable, redirects to the generic retry page, and does not fall
  back to memory. `/api/health` remains available independently. Once the
  platform team approves the store and binding, wire its factory into the
  existing `create_app(managed_store_factory=...)` call at the entry point.
  Verify startup and a successful hosted return through `api.main:app` without
  overriding the auth runtime, and verify failure when the binding is absent.
- **Ingress redaction (ARC-OQ-006):** Before enabling hosted sign-in, configure
  the approved ingress to omit the registered callback query string and the
  `Cookie`, `Set-Cookie`, and `Authorization` headers from logs and traces before
  export. The Uvicorn access filter only protects app access logs. Verify that
  exported app and ingress telemetry omit synthetic callback and header markers
  before routing real sign-in traffic.
- **Telemetry destinations (ARC-OQ-006):** `uvicorn.error.auth.audit` and
  `uvicorn.error.auth.platform` are local emitters, not central integrations.
  Before hosted sign-in, route each logger separately to its approved audit or
  platform destination and verify delivery without duplicate export. Preserve
  the fixed outcome values and approved fields only; do not include identities,
  raw IDs, tokens, codes, verifiers, or credentials.
