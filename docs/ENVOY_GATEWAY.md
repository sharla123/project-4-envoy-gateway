# Envoy gateway

## Routing and health

The gateway listens on port 10000. The regular API routes go to `backend_cluster`, which contains the two sidecar endpoints. Envoy uses round robin across the healthy endpoints. Each HTTP health check goes through a sidecar to the corresponding app's `/health` route. I checked the selected backend using `x-backend-instance` and compared the saved cluster snapshots before and after recovery. [Gateway YAML](../envoy/gateway.yaml) · [Balancing evidence](../evidence/gateway-load-balancing.txt) · [Failover clusters](../evidence/gateway-failover-clusters.txt) · [Recovery clusters](../evidence/gateway-recovery-clusters.txt)

## Request policies

| Policy           | Purpose                                                           | Test                                                                        |
| ---------------- | ----------------------------------------------------------------- | --------------------------------------------------------------------------- |
| Route timeout    | Sets a limit on how long a client request can wait                | A seven-second delay returned `504` after about five seconds                |
| Retry            | Gives eligible requests another attempt after an upstream failure | A controlled `503` reached the retry limit and logged `URX`                 |
| Circuit breaker  | Limits upstream connections and queued requests                   | The burst produced three `503` responses and the overflow counter increased |
| Local rate limit | Limits incoming traffic at the gateway                            | A burst above the five-per-second setting produced `429` responses          |

When the pending queue reaches `max_pending_requests`, a new request that would have to enter that queue can receive a local `503`. Requests already assigned an upstream connection can continue. I checked the overflow result using the logs and the gateway's pending overflow counter. [Timeout and failure log](../evidence/access-logs/gateway-timeout-and-failure.log) · [Retry log](../evidence/access-logs/gateway-retry.log) · [Circuit-breaker counter](../evidence/gateway-circuit-breaker-stats.txt) · [Rate-limit counter](../evidence/gateway-rate-limit-stats.txt)

The Spark submission route uses a separate timeout because starting work can take longer than a regular metadata request. It is excluded from automatic retries because another attempt could start a second job after the first submission reached the application. The gateway admin capture lists a separate `spark_backend` cluster. [Gateway admin capture](../evidence/envoy-admin/gateway.txt)

## Response flags

| Flag  | Meaning                                           | Evidence or verification                                                                                                                                                                                                             |
| ----- | ------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `UF`  | Envoy failed to connect to the upstream           | I stopped both FastAPI services and requested `/api/tables`. Envoy returned `503` and logged `URX,UF` after the connection timed out. [Connection failure evidence](../evidence/access-logs/gateway-upstream-connection-failure.txt) |
| `URX` | The HTTP upstream retry limit was reached         | Request `/api/fail?code=503` and check the saved gateway retry log                                                                                                                                                                   |
| `NR`  | Envoy found no matching route                     | I requested `/project4-no-route-221046`. Envoy returned `404` and logged `NR` with `upstream:null`. [No-route evidence](../evidence/access-logs/gateway-no-route.txt)                                                                |
| `UT`  | Envoy timed out waiting for the upstream response | Request `/api/slow?seconds=7` and check the saved timeout log                                                                                                                                                                        |

An HTTP response code and an Envoy flag answer different questions. For example, an application-generated 404 can mean a table name was missing. An Envoy `NR` flag shows that the request failed earlier, at route selection. [Envoy access-log reference](https://www.envoyproxy.io/docs/envoy/latest/configuration/observability/access_log/usage) · [Shutdown response](../evidence/access-logs/gateway-backend-shutdown.txt)
