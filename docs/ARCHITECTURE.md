# Architecture

The gateway is the client's entry point. Each backend has an Envoy sidecar that shares its container network namespace. Project 4 uses the existing PostgreSQL and Spark services from Project 2.

```mermaid
flowchart TD
    Client["Client"] --> Gateway["Envoy gateway · 10000"]
    Gateway --> Sidecar1["Sidecar 1 · 15001"]
    Gateway --> Sidecar2["Sidecar 2 · 15002"]
    Sidecar1 --> API1["FastAPI 1 · 8000"]
    Sidecar2 --> API2["FastAPI 2 · 8001"]
    API1 --> Database["Project 2 PostgreSQL"]
    API2 --> Database
    API1 --> Spark["Project 2 Spark"]
    API2 --> Spark
```

| Component | Port | Role |
|---|---:|---|
| Envoy gateway | 10000 | Client endpoint, routing, and traffic policies |
| Envoy gateway admin | 9901 | Gateway configuration, health, and counters |
| Sidecar 1 listener and admin | 15001 and 9902 | Routes to and monitors instance 1 |
| Sidecar 2 listener and admin | 15002 and 9903 | Routes to and monitors instance 2 |
| FastAPI instance 1 | 8000 | Local backend in the first shared network namespace |
| FastAPI instance 2 | 8001 | Local backend in the second shared network namespace |
| PostgreSQL | 5432 | Serves the Project 2 tables to FastAPI |
| Spark master | 7077 | Accepts work from the Spark client |

For a table request, the gateway selects a sidecar in `backend_cluster`. The sidecar forwards to its FastAPI process on loopback. The app reads table metadata in PostgreSQL and sends a JSON response back through both proxies. The API returns `x-backend-instance` so the client can identify the backend that answered.

The sidecar gives each backend a local entry point and a second access log. I used the matching request ID to see the gateway's selected sidecar and the sidecar's selected FastAPI endpoint. The extra hop averaged 2.5 ms more in the controlled sidecar test. The tradeoff was additional latency in exchange for a consistent way to observe and forward traffic at each backend. [Project report](PROJECT_REPORT.md) · [Benchmark configuration](../load/sidecar-benchmark.yaml)
