# Service Virtualization Platform

A reusable dependency control plane for development and test environments. Applications call a stable virtual endpoint while engineers switch each dependency between a real upstream, deterministic mocks, and injected failures.

## What is included

- **Frontend:** React + TypeScript + Vite dashboard.
- **Backend:** FastAPI service catalog, scenario management, audit trail, and HTTP proxy.
- **Database:** PostgreSQL 17 for services, scenarios, active configuration, and audit events.
- **CLI:** Dependency-free `svp` command for developer workflows.
- **Seeded dependencies:** Payment, Authentication, Inventory, Shipping, Email, Recommendation, Orders.
- **Seeded behaviors:** payment success/decline/timeout, inventory in-stock/out-of-stock, auth valid/invalid, and others.
- **Deployment:** Docker Compose with health checks and persistent PostgreSQL volume.

## Architecture

```text
Application / Tests
       |
       | stable URL: /api/virtual/{service}/{path}
       v
+-------------------------+
| Service Proxy / Backend |
+------------+------------+
             |
       +-----+------+
       |            |
       v            v
  Real Upstream   Mock / Fault
       |            |
       +-----+------+
             |
      Audit + PostgreSQL
```

The application does not need to know which scenario is active. The proxy resolves the service key and current mode on every request.

## Run the complete stack

Prerequisites: Docker Desktop / Docker Engine with Compose.

```bash
docker compose up --build
```

Open:

- UI: `http://localhost:8080`
- Backend API: `http://localhost:8000`
- Swagger: `http://localhost:8000/docs`
- Health: `http://localhost:8000/api/health`

The platform creates the schema and seed data on first startup.

## Developer workflow

Run the CLI directly:

```bash
python3 cli/svp.py list
python3 cli/svp.py mock payment success
python3 cli/svp.py mock payment decline
python3 cli/svp.py mock payment timeout
python3 cli/svp.py mock inventory out-of-stock
python3 cli/svp.py real payment
python3 cli/svp.py fault orders
```

Optional:

```bash
export SVP_URL=http://localhost:8000/api
alias svp='python3 /path/to/service-virtualization-platform/cli/svp.py'
```

Then the intended UX becomes:

```bash
svp mock payment decline
svp mock inventory out-of-stock
```

## Calling a virtualized dependency

Instead of calling a payment host directly:

```text
https://payment-qa.company.net/authorize
```

configure the consuming application or test environment to use:

```text
http://service-virtualization:8000/api/virtual/payment/authorize
```

The route is transparent for GET, POST, PUT, PATCH, DELETE, OPTIONS, and HEAD. In `REAL` mode the remainder of the path, query string, request body, and safe headers are forwarded to `real_base_url`. In `MOCK` mode the configured scenario is returned. In `FAULT` mode the platform injects a fault response.

Example:

```bash
curl -i -X POST http://localhost:8000/api/virtual/payment/authorize \
  -H 'Content-Type: application/json' \
  -d '{"amount":49.99,"cardToken":"tok_demo"}'
```

## Core API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/services` | List virtualized dependencies and active configuration |
| POST | `/api/services` | Register a new dependency |
| PATCH | `/api/services/{id}` | Update real URL or metadata |
| GET | `/api/services/{id}/scenarios` | List dependency scenarios |
| POST | `/api/services/{id}/scenarios` | Create a scenario |
| PATCH | `/api/scenarios/{id}` | Update scenario behavior |
| POST | `/api/services/{id}/activate` | Switch REAL/MOCK/FAULT and active scenario |
| ANY | `/api/virtual/{service}/{path}` | Stable service proxy endpoint |
| GET | `/api/audit` | Recent configuration/request activity |

### Activate a mock

```bash
curl -X POST http://localhost:8000/api/services/1/activate \
  -H 'Content-Type: application/json' \
  -d '{"mode":"MOCK","scenario_id":2}'
```

### Create a scenario

```bash
curl -X POST http://localhost:8000/api/services/3/scenarios \
  -H 'Content-Type: application/json' \
  -d '{
    "key":"low-stock",
    "name":"Low Stock",
    "description":"Only one item remaining",
    "match_method":"GET",
    "match_path":"/inventory/SKU-100",
    "status_code":200,
    "delay_ms":80,
    "response_headers":{},
    "response_body":{"sku":"SKU-100","available":true,"quantity":1},
    "fault_type":"NONE"
  }'
```

## Data model

```text
service_dependencies
  id, key, name, description
  real_base_url
  mode [REAL | MOCK | FAULT]
  active_scenario_id
  enabled

scenarios
  id, service_id, key, name
  match_method, match_path
  status_code, delay_ms
  response_headers, response_body
  fault_type [NONE | TIMEOUT | CONNECTION_RESET | HTTP_ERROR]

audit_events
  id, service_key, action
  details, created_at
```

## How to extend it

Recommended next increments for organization-scale use:

1. Add SSO/RBAC and namespace ownership so teams can manage only their services.
2. Add environment/workspace isolation (`developer`, `PR`, `QA`, `release`) rather than one global active scenario.
3. Add richer request matchers for headers, query parameters, JSONPath, GraphQL operations, and body predicates.
4. Add stateful scenarios/sequences, e.g. inventory `5 -> 4 -> 0` or order `CREATED -> SHIPPED`.
5. Add OpenAPI/Swagger import to generate baseline mocks from service contracts.
6. Add contract validation to detect mock drift from production API schemas.
7. Add latency distributions, bandwidth throttling, malformed payloads, disconnects, and retry-after behavior.
8. Add Redis for high-volume scenario lookup/cache and Kafka for audit/event streaming when scaling horizontally.
9. Add Kubernetes deployment and per-namespace virtual service routing.
10. Add usage analytics: blocked-hours avoided, mock hit rate, unstable upstreams, top fault scenarios, and teams/services benefiting from virtualization.

## Production note

This repository is intentionally a runnable skeleton. For production, replace automatic `create_all` schema creation with Alembic migrations, add authentication/authorization, encrypt secrets, protect real upstream configuration, enforce rate limits, and add centralized observability.
