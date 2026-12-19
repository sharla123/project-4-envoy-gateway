# Sidecar and observability

Sidecar 1 listens on port 15001 and forwards to `127.0.0.1:8000`. Sidecar 2 listens on port 15002 and forwards to `127.0.0.1:8001`. Each shares a network namespace with its paired API. It can reach the API's loopback listener and log the request before forwarding it. [Sidecar 1 configuration](../envoy/sidecar-1.yaml) · [Sidecar 2 configuration](../envoy/sidecar-2.yaml)

## Four sidecar checks

| Check | Observed result |
|---|---|
| Gateway on port 10000 | `/api/tables` returned 200, with matching gateway and sidecar entries |
| Sidecar 1 on port 15001 | `/api/tables` returned 200 and listed 18 tables |
| Direct LAN request on port 8000 | The connection failed with curl error 7 |
| FastAPI services stopped | The gateway and both sidecars stayed running, and the gateway returned 503. Separate failover and recovery snapshots show the endpoint health transitions. |

[Gateway and sidecar trace](../evidence/access-logs/traffic-walkthrough.txt) · [Connectivity evidence](../evidence/access-logs/sidecar-connectivity.txt) · [Shutdown response](../evidence/access-logs/gateway-backend-shutdown.txt) · [Failover clusters](../evidence/gateway-failover-clusters.txt) · [Recovery clusters](../evidence/gateway-recovery-clusters.txt)

## Traffic walkthrough

I sent `GET /api/tables?evidence=walkthrough-20261217-221823` to the gateway. Curl returned HTTP 200 in **195.2 ms**, and `cluster.backend_cluster.upstream_rq_total` increased from **1 to 2**. The access logs show the same request ID at both proxies:

```text
gateway-1 | {"duration_ms":172,"request_id":"3a6aada2-4d7c-481d-ac67-efa329d9cb91","path":"/api/tables?evidence=walkthrough-20261217-221823","status":200,"flags":"-","upstream":"172.19.0.5:15001"}
sidecar-1 | {"status":200,"path":"/api/tables?evidence=walkthrough-20261217-221823","upstream":"127.0.0.1:8000","flags":"-","request_id":"3a6aada2-4d7c-481d-ac67-efa329d9cb91","duration_ms":165}
```

The gateway sent the request to sidecar 1. The sidecar sent it to instance 1 on loopback. FastAPI logged HTTP 200 with the same evidence tag after reading PostgreSQL table metadata. The two proxy timings overlap, so I use the curl timing to describe the complete client request. [Full walkthrough capture](../evidence/access-logs/traffic-walkthrough.txt)

## Admin evidence

| Endpoint | What I checked |
|---|---|
| `/server_info` | Envoy version, process state, and uptime |
| `/listeners` | The client-facing port on each proxy |
| `/clusters` | Upstream address, health status, active requests, and success-rate fields |
| `/stats?filter=upstream_rq` | Upstream request totals, response counters, retries, overflow, and timeouts |
| `/config_dump` | The listeners, routes, and clusters Envoy actually loaded |
| `/stats/prometheus` | Raw metrics in Prometheus format |

The admin endpoints have no built-in authentication. I accessed them locally through Docker and kept them off the public network. [Gateway capture](../evidence/envoy-admin/gateway.txt) · [Sidecar 1 capture](../evidence/envoy-admin/sidecar-1.txt) · [Sidecar 2 capture](../evidence/envoy-admin/sidecar-2.txt)

In the saved admin snapshot, the gateway's main cluster shows **2** requests and its Spark cluster shows **0**. Sidecars 1 and 2 show **72** and **73**, a combined **145**. These counters accumulate independently and were sampled separately. Gateway health probes and direct sidecar traffic can add sidecar upstream requests to FastAPI. The tagged request's counter difference is the stronger evidence for a single client request.

| Counter | What it counts |
|---|---|
| `cluster.backend_cluster.upstream_rq_total` | Upstream requests sent from the main gateway cluster |
| `cluster.backend_cluster.upstream_rq_retry` | Retry attempts sent upstream |
| `cluster.backend_cluster.upstream_rq_pending_overflow` | Upstream overflow events associated with the pending-request limit |
| `cluster.backend_cluster.upstream_rq_timeout` | Upstream requests that reached a timeout |
| `cluster.backend_cluster.health_check.failure` | Failed active health probes |
| Gateway HTTP manager `downstream_rq_total` | Client requests received by the gateway |
| Local rate-limit filter `rate_limited` | Requests the gateway rejected at the rate limit |

## Sidecar benchmark

The temporary benchmark gateway listened on port 10001 in instance 1's network namespace. Both variants targeted `/api/tables` using the same FastAPI instance, client location, request count, and pace. The default route sent requests through sidecar 1. The header `x-benchmark-path: direct` selected the path to FastAPI on port 8000.

| Path | Average | 95th percentile | HTTP 200 responses |
|---|---:|---:|---:|
| Through sidecar 1 | 7.5 ms | 20.0 ms | 100/100 |
| Direct to FastAPI | 5.0 ms | 7.1 ms | 100/100 |

I verified both routes returned HTTP 200 before timing them. The with-sidecar path averaged **2.5 ms more** for this pair of runs. [Benchmark YAML](../load/sidecar-benchmark.yaml) · [With sidecar output](../load/results/with-sidecar.txt) · [Direct output](../load/results/without-sidecar.txt)
