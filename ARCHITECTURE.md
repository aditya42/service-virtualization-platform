# Architecture Notes

## Primary design decision

Consumers call one stable virtual base URL per dependency. Routing policy is centralized in the platform rather than embedded in test code.

## Request lifecycle

1. A client sends a request to `/api/virtual/{service}/{path}`.
2. The backend loads the dependency configuration from PostgreSQL.
3. `REAL` mode forwards method, path, query, body and safe headers to the configured upstream.
4. `MOCK` mode resolves the active/matching scenario and returns its status, headers, body and delay.
5. `FAULT` mode injects the configured failure or a generic 503 dependency failure.
6. The platform writes an audit event for virtual traffic and activation changes.

## Scalability path

The first version keeps routing state in PostgreSQL so multiple backend replicas can share configuration. At higher volume, add Redis for read-through configuration/scenario caching while retaining PostgreSQL as the source of truth. Horizontal FastAPI replicas can then sit behind a load balancer or Kubernetes Service.

## Availability considerations

- PostgreSQL health check gates backend startup.
- Backend is stateless apart from the database.
- Frontend is a static Nginx container.
- Real upstream failures are translated to 502/504 without crashing the proxy.
- Virtualized scenarios let development continue even when dependencies are unavailable.

## Security considerations

Do not put real credentials inside scenario bodies. Production deployments should add SSO/RBAC, team namespaces, encrypted configuration/secrets, audit retention, upstream allow-lists, and network policies.
