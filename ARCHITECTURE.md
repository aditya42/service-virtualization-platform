# Service virtualization architecture

## Request lifecycle

```mermaid
flowchart TD
    client["Application or test"] --> proxy["FastAPI virtual URL"]
    dashboard["Dashboard or CLI"] --> api["Scenario API"]
    api --> db[("PostgreSQL")]
    db --> proxy
    proxy --> mode{"Mode"}
    mode -->|REAL| upstream["Configured upstream"]
    mode -->|MOCK or FAULT| match{"Active scenario matches?"}
    match -->|No| reject["404 and audit"]
    match -->|Yes| claim["Claim a step and record the call"]
    claim --> db
    claim --> delay["Apply delay and return response"]
    api --> bundle["Versioned mapping bundle"]
    bundle --> wire["Standalone WireMock"]
    client --> wire
```

The application calls `/api/virtual/{service}/{path}`. The dashboard and CLI control the active scenario for the entire service. Each call reads one immutable revision. Matching uses only that active scenario. A mismatch creates a `NO_MATCH` audit event and returns HTTP 404. Inactive examples cannot capture the request.

The first response comes from the top-level fields. Each entry in `sequence` defines one more response with its own defaults, up to 20 responses in total. A native sequence uses an atomic database upsert keyed by scenario ID, revision and session. Concurrent callers in the same session claim distinct positions until the final step repeats. The transition and audit record commit before the simulated delay. Arrival order and completion order can differ. A client disconnect after the commit still consumes the step.

## Request and response rules

| Field | Meaning |
| --- | --- |
| `match_method`, `match_path` | An exact HTTP method and service-relative path starting with `/`, or `*` for either field |
| `match_headers` | Required header values, with case-insensitive names |
| `match_query` | Required parameter values. A repeated parameter can contain a matching value |
| `match_json` | Exact structural equality including array order, JSON types and object keys. `null` disables body matching |
| `response_body` | JSON value, or a raw string. HTTP 204, 205 and 304 send no body |
| `response_headers` | User headers. The runtime sets the version, step and transport headers |
| `delay_ms`, `jitter_ms` | Fixed wait plus uniform random jitter from zero to the configured limit. The sum must be at most 120,000 ms |
| `contract` | Optional scenario key in the same service's contract catalog. Seeded names always use their original contract |

`X-SVP-Session` accepts 1–64 letters, digits, dots, dashes or underscores. Omit it for the shared `default` session. A reset with no session clears the scenario's native cursors. Activating another scenario and switching back preserves progress. A new revision starts all sessions at the first step.

## Modes and faults

- **MOCK** applies the response and fault for the selected step. `HTTP_ERROR` requires a 4xx or 5xx status. `TIMEOUT` returns 504 after adding the configured timeout, capped at ten seconds, to the step delay.
- **FAULT** forces a 503 on a step without an explicit fault. Explicit fault types take precedence. A native `CONNECTION_RESET` is a 503 with `x-virtualization-fault: connection-reset`. Use WireMock for a transport-level reset.
- **REAL** forwards the method, path, query, body and end-to-end headers to a configured upstream. Timeouts return 504 and transport errors return 502. Redirects are returned to the caller. The internal session header is stripped. Only configure trusted targets and synthetic credentials.

## Management API

All paths below use the `/api` prefix. See [OpenAPI](http://localhost:8000/docs) for complete bodies.

| Method and path | Operation |
| --- | --- |
| `GET /services`, `POST /services` | List dependencies or register one |
| `PATCH /services/{id}` | Edit metadata, enable a dependency or set `real_base_url` |
| `GET /services/{id}/scenarios`, `POST /services/{id}/scenarios` | List current definitions or create one |
| `POST /services/{id}/activate` | Select `mode` and optionally `scenario_id` |
| `PATCH /scenarios/{id}` | Create the next revision. Send `expected_version` to reject stale edits with 409 |
| `GET /scenarios/{id}/versions` | Read snapshots, newest first |
| `POST /scenarios/{id}/versions/{v}/restore?expected_version=N` | Copy a saved definition into a new revision |
| `POST /scenarios/{id}/reset?session=cart-a` | Reset a session. Omit the query parameter for all sessions |
| `GET /scenarios/{id}/wiremock?version=N` | Export an import bundle. Defaults to the latest revision |
| `GET /contracts/check` | Inspect active and inactive scenarios. Missing seeded scenarios fail the check |
| `GET /audit`, `GET /health` | Read recent events or check application liveness |

## WireMock

Each bundle covers one stored definition in mock mode. It excludes native session cursors, the real upstream URL and the service-wide fault override. The CLI imports it into `POST /__admin/mappings/import`. Mapping IDs are stable per scenario, revision and step. Re-import overwrites only matching IDs. Run a separate WireMock instance per platform database to avoid ID collisions.

The base path is `/svp/{id}/v{version}`. To restart an exported multi-step scenario, substitute its ID and revision from the exported URL in the following command.

```bash
curl -fsS -X PUT "http://127.0.0.1:8089/__admin/scenarios/svp-${id}-v${version}/state" \
  -H 'Content-Type: application/json' -d '{"state":"Started"}'
```

The [live replay suite](backend/integration/stack_checks.py) uses a real WireMock server and PostgreSQL. It verifies every catalog example, terminal repetition, rejected requests, the version headers and CLI import/restore. The [unit suite](backend/tests/test_scenarios.py) also tests concurrency, session isolation, stale updates, invalid edits and stored contract drift.

## Persistence and operations

Startup creates `scenario_revisions` and `scenario_cursors` alongside the existing tables. It snapshots pre-versioning rows once and adds the two sequence examples where their names are free. Existing service selections and upstream URLs are retained. Back up custom databases before upgrading. Legacy definitions must satisfy the new status, path, header and delay validation. Fresh databases leave all real upstreams unset.

The Compose ports bind to loopback. The dashboard, API and WireMock administration endpoints have no authentication. Use synthetic examples and a private development network. Request audit records include paths and timing, so keep sensitive values out of paths. Scenario definitions and all revisions store configured headers and bodies. Before deployment to a shared environment, add access controls, outbound destination restrictions, tenant isolation and retention policies for sessions, revisions and audit events.
