# Enterprise Service Virtualization Platform

[![Virtualization quality](https://github.com/aditya42/service-virtualization-platform/actions/workflows/quality.yml/badge.svg)](https://github.com/aditya42/service-virtualization-platform/actions/workflows/quality.yml)

Test a checkout against a busy payment processor or a warehouse that runs out of stock. The application keeps a stable base URL while a tester changes the active scenario, timing and failure mode. Each native test session can progress independently.

**Seven dependencies · 17 seeded scenarios · FastAPI, PostgreSQL, React, WireMock and Mockito**

## Start the lab

Use Docker Compose v2 with `--wait` support. The CLI needs Python 3.10 or newer and uses the standard library.

```bash
docker compose up -d --build --wait
python3 cli/svp.py list
python3 cli/svp.py check
```

Open the [dashboard](http://localhost:8080), [OpenAPI console](http://localhost:8000/docs) or [WireMock mappings](http://localhost:8089/__admin/mappings). The first startup creates the database and scenarios. Use `docker compose down` to stop the stack and keep the data.

## Demonstrate a retry

```bash
python3 cli/svp.py mock payment retry-once
python3 cli/svp.py reset payment retry-once --session checkout-42

authorize() {
  curl -si 'http://localhost:8000/api/virtual/payment/authorize?currency=USD' \
    -H 'Content-Type: application/json' \
    -H 'X-Channel: web' -H 'X-SVP-Session: checkout-42' \
    -d '{"amount":49.99}'
}

authorize
sleep 1
authorize
```

The first request returns `503`, `PROCESSOR_BUSY` and `Retry-After: 1` after a configured delay of 25–50 ms. The second returns `200` and `APPROVED`. Inspect `X-SVP-Version` and `X-SVP-Step` on each response. Removing the channel header produces a `404` and leaves the next step available. A different session starts at step one.

In **Payment**, select **Retry after busy processor** and click **Edit**. Change the delay and save. The editor shows the new revision. Select the earlier revision to inspect, download or restore it. A restore creates another revision, preserving the intermediate edit. To switch an inactive scenario into service, select it on the card and click **Apply**.

## Replay the same inventory scenario in two runtimes

```bash
python3 cli/svp.py mock inventory depletion
python3 cli/svp.py reset inventory depletion --session cart-a
wire=$(python3 cli/svp.py wiremock inventory depletion)
for n in 1 2 3 4
do
  curl -sS -H 'X-SVP-Session: cart-a' \
    http://localhost:8000/api/virtual/inventory/stock/SKU-100
  echo
  curl -sS "$wire/stock/SKU-100"
  echo
done
```

On a fresh WireMock instance, both runtimes return quantities **5 → 4 → 0 → 0**. The last response repeats. FastAPI tracks each `X-SVP-Session` separately. Standalone WireMock shares one sequence per exported scenario revision. Importing again can preserve WireMock state. See [reset and export semantics](ARCHITECTURE.md#wiremock) to restart a single export.

```bash
python3 cli/svp.py versions inventory depletion
python3 cli/svp.py wiremock inventory depletion --version 1 --export-only > inventory-v1.json
python3 cli/svp.py restore inventory depletion 1
python3 cli/svp.py fault orders
python3 cli/svp.py mock orders created
```

The CLI accepts `SVP_URL` (default `http://localhost:8000/api`) and `WIREMOCK_URL` (default `http://127.0.0.1:8089`). The export command prints the base URL after import, or emits the import JSON with `--export-only`. Use synthetic data only. The administration endpoints are unauthenticated and intended for local development. Configure a trusted `real_base_url` before enabling `REAL` mode.

## Catalog

| Service | Scenarios |
| --- | --- |
| Payment | `success`, `decline`, `timeout`, `retry-once` |
| Inventory | `in-stock`, `out-of-stock`, `depletion` |
| Authentication | `valid-user`, `invalid-token` |
| Shipping | `standard`, `unavailable` |
| Email | `accepted`, `provider-error` |
| Recommendation | `personalized`, `empty` |
| Orders | `created`, `dependency-error` |

[contracts.json](backend/app/contracts.json) defines one example request per service and the expected status, required headers and JSON Schema for each response step. A save that breaks a bound contract returns `422`. An unbound custom scenario is listed separately. The live checks replay the catalog against both servers and compare the actual response bodies and HTTP status codes. These checks cover the example requests and the declared constraints. Run separate provider verification before treating an upstream API as compatible.

## Verification

For local development use Python 3.12, Maven with JDK 17 or 21 and Node.js 22. From the repository root run the following commands.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements-dev.txt
make test
npm --prefix frontend ci
npm --prefix frontend run build
```

`make test` runs isolated SQLite API tests and the [Java inventory consumer tests](java-client/src/test/java/dev/svp/InventoryClientTest.java). The consumer uses Mockito to exercise low stock, malformed data, timeouts and service errors. A dependency failure must never look like zero inventory.

Run `make integration` **only against a fresh disposable local stack** on the default ports. It activates scenarios, resets sessions, appends inventory revisions and imports mappings. Use a separate Compose project if preserving an existing database. Stop other stacks on the same ports first.

```bash
docker compose -p svp-check up -d --build --wait
make integration
python3 scripts/report.py
docker compose -p svp-check down --volumes
```

[GitHub Actions](https://github.com/aditya42/service-virtualization-platform/actions/workflows/quality.yml) runs the checks for pull requests, pushes to `main` and manual runs. Download `virtualization-evidence` for the self-contained HTML report, JUnit XML, contract results and a WireMock import. The report requires all three suites, zero failed or skipped tests and complete seeded contract coverage on the clean stack.

See [architecture and API reference](ARCHITECTURE.md) for request rules, failure modes, upgrade behavior and deployment limits.

## Payment resilience

Run `make integration` on the disposable lab above. The payment probe uses a fixed
synthetic checkout, a 500 ms read timeout and three attempts. It keeps the same
idempotency key and session on retry, respects the seeded one-second Retry-After,
and never retries a decline. A failed budget opens the circuit for two seconds.
One half-open request can close it or reopen it. Unknown outcomes stay PENDING.

The integration test exercises both a simulated timeout and a delayed HTTP 200,
restores the delay, and checks that a repeated checkout reuses the cached decision.
See reports/payment-recovery.json in virtualization-evidence for attempts and time
from processor restoration to approval, including cooldown. This is a sequential,
in-memory client simulation. It cannot guarantee deduplication at a real processor.
