# Project 4 – Envoy API Gateway and Sidecar Project

Sharla Allen  
DATA 430 – Data Engineering Technologies

## 1. Introduction

For this project, I built an API that uses the PostgreSQL database and Spark cluster from my Project 2 pipeline. The earlier project focused on generating, cleaning, and loading data but this project focused on how a client can request that data and what happens when a backend is slow, unavailable, or receiving more requests than it can handle. The API needed to provide access to the existing data and give me a way to observe the same request at more than one point.I used FastAPI for the application and Envoy for the gateway and sidecars. My main goals were to prove that a client request passed through both proxies, check that the gateway could route traffic to both API instances, and show how failures were handled. I also was tasked to measure whether adding a sidecar changed response times and how the one-backend and two-backend setups performed under the same workload. My work included the API, Docker Compose setup, Envoy configurations, tests, evidence collection, and performance comparisons. I used my Project 2 data already stored in PostgreSQL and ran a small PySpark job against the existing Spark environment.

## 2. Architecture

Docker Compose starts two FastAPI containers, two Envoy sidecars, and one Envoy gateway for this project. Supplied already from Project 2 was PostgreSQL, the Spark master, and the Spark worker. Keeping the two stacks separate let me reuse the data and Spark services while testing changes to the API and proxies.

```mermaid
flowchart TD
    Client["Client"] --> Gateway["Envoy gateway · 10000"]
    Gateway --> Sidecar1["Envoy sidecar 1 · 15001"]
    Gateway --> Sidecar2["Envoy sidecar 2 · 15002"]
    Sidecar1 --> API1["FastAPI instance 1 · 8000"]
    Sidecar2 --> API2["FastAPI instance 2 · 8001"]
    API1 --> Postgres["Project 2 PostgreSQL"]
    API2 --> Postgres
    API1 --> Spark["Project 2 Spark cluster"]
    API2 --> Spark
```

| Component                 |  Port | What it does                                                      |
| ------------------------- | ----: | ----------------------------------------------------------------- |
| Envoy gateway             | 10000 | Receives client requests and routes them to a sidecar             |
| Gateway admin interface   |  9901 | Shows the gateway’s runtime configuration, clusters, and counters |
| Sidecar 1                 | 15001 | Proxies requests to FastAPI instance 1                            |
| Sidecar 1 admin interface |  9902 | Shows sidecar 1’s local upstream and counters                     |
| Sidecar 2                 | 15002 | Proxies requests to FastAPI instance 2                            |
| Sidecar 2 admin interface |  9903 | Shows sidecar 2’s local upstream and counters                     |
| FastAPI instance 1        |  8000 | Serves the API on loopback within its container network           |
| FastAPI instance 2        |  8001 | Serves the same API as a second instance                          |
| Project 2 PostgreSQL      |  5432 | Stores the tables made available through the API                  |
| Project 2 Spark master    |  7077 | Coordinates Spark work with the worker                            |

For a table request, the client connects to the gateway on port 10000. The gateway selects an available sidecar. That sidecar forwards the request to its paired FastAPI instance over loopback. FastAPI reads table names from PostgreSQL and returns JSON. The response passes back through the sidecar and gateway. A Spark job request also enters through the gateway. The application submits the work to Spark and returns a job ID that the client can use to check its status.The gateway and sidecars have different jobs. The gateway applies policies at the entry point, including the rate limit and routing across the two instances. Each sidecar handles the connection to one API instance and gives me a second place to inspect the request. The API bound to loopback can be reached by its paired sidecar, which shares the network namespace. The admin ports are for the diagnostics. Envoy’s admin interface has no built-in authentication, so I accessed it locally through Docker.FastAPI gave me a small Python service that could connect to both PostgreSQL and Spark. Docker Compose made it practical to start the same five Project 4 services together and restart them after testing a failure. I used Envoy’s logs and admin endpoints to observe proxy behavior directly. I used `curl` for individual requests and `hey` for repeatable benchmarks.

## 3. Implementation

### FastAPI service

I started by connecting FastAPI to the PostgreSQL database from Project 2 and checking that it could list the tables. Then I added a way to view a table’s columns and run read-only SQL queries. I tested this with the analytics_monthly_sales table and found 9 distinct sales months. I also tested /api/tables/analytics_monthly_sales/schema through the gateway. Instance 1 returned 200 OK and showed the table’s column names and data types.

| Column          | PostgreSQL type returned by the API |
| --------------- | ----------------------------------- |
| `sales_month`   | `character varying`                 |
| `total_revenue` | `numeric`                           |
| `order_count`   | `bigint`                            |

These checks showed that I was reading the existing analytics data and its metadata through the API.

I set up the SQL endpoint to accept read-only SELECT queries. I tested it with a different SQL command and got a message saying that only SELECT queries are allowed. For Spark, I used one endpoint to start a small PySpark job and get a job ID. Then I used that ID with the second endpoint to check the job’s status.I added /health so Envoy could check whether each backend was responding. I also added two routes for testing. With /api/slow, I could set a delay long enough to trigger a timeout. With /api/fail, I could return an error like 503 and see how Envoy handled retries.Both FastAPI instances include an X-Backend-Instance header in their responses. During the failover test, I used that header to confirm that the gateway sent requests to the instance that was still available.

### Gateway

I set the gateway to listen on port 10000 and send regular API requests to the two sidecars in backend_cluster. I used round-robin routing so Envoy takes turns sending requests to the healthy sidecars. Envoy also calls /health through each sidecar to check whether its FastAPI instance is available. I tested the five-second timeout by asking /api/slow to wait seven seconds. The gateway returned 504 Gateway Timeout after about five seconds. I also tested retries by having /api/fail return 503. For Spark, I used a separate route and a different timeout in the spark_backend cluster. I turned off automatic retries for Spark submissions because a second attempt could start the same job twice.I used the circuit breaker to limit how many requests could wait for a connection to the backend. I also set the gateway’s rate limit to five requests per second. When I sent a burst of requests, I saw 429 Too Many Requests once the rate limit was reached. The rate limiter controls how quickly requests come into the gateway, while the circuit breaker limits how much work can wait to go to the backend.

### Sidecars and logging

I paired each sidecar with one FastAPI container. The first sidecar listens on port 15001 and sends requests to loopback port 8000. The second listens on port 15002 and sends requests to loopback port 8001. Each sidecar has its own admin port, so I can view the status and counters for each instance independently and I set up the proxies to include the request ID, request path, HTTP status, upstream address, response flags, and duration in their access logs. The matching request ID makes it possible to trace a request through both logs even when several requests arrive close together. The upstream address shows which component received the request at the next step, and the response flags help explain why a response failed.

## 4. Results and Validation

### One request through both proxies

I sent a GET /api/tables request through the gateway and added a tag to the URL so I could find that specific request in the logs. I got 200 OK, and curl measured 195.2 ms for the full request. The gateway’s upstream request counter went from 1 to 2, and I found the same request ID in both the gateway and sidecar logs.

```text
gateway-1 | {"duration_ms":172,"request_id":"3a6aada2-4d7c-481d-ac67-efa329d9cb91","path":"/api/tables?evidence=walkthrough-20261217-221823","status":200,"flags":"-","upstream":"172.19.0.5:15001"}
sidecar-1 | {"status":200,"path":"/api/tables?evidence=walkthrough-20261217-221823","upstream":"127.0.0.1:8000","flags":"-","request_id":"3a6aada2-4d7c-481d-ac67-efa329d9cb91","duration_ms":165}
```

The gateway log shows that it sent the request to sidecar 1 on port 15001 and recorded 172 ms. The sidecar log shows that it sent the request to FastAPI on port 8000 and recorded 165 ms. FastAPI also logged a successful request with the same tag after getting the table names from PostgreSQL. The two proxy timings overlap because they’re tracking the same request, so I used the curl timing for the total. [Traffic walkthrough capture](../evidence/access-logs/traffic-walkthrough.txt)

### Sidecar path, failover, and recovery

| Check                                                      | Observed result                                                                            |
| ---------------------------------------------------------- | ------------------------------------------------------------------------------------------ |
| Gateway to `/api/tables`                                   | HTTP 200, with matching gateway and sidecar records                                        |
| Sidecar-only request on port 15001                         | HTTP 200 from instance 1 with 18 table names                                               |
| Direct request to the host LAN address on port 8000        | `curl` error 7, connection failed                                                          |
| Both API services stopped while the proxies stayed running | HTTP 503 from Envoy, with an upstream connection timeout                                   |
| One backend unavailable                                    | The unhealthy and continuing traffic evidence was saved from the two-backend failover test |
| API services restarted                                     | `/health` returned HTTP 200 with `{"status":"healthy"}`                                    |

I used `/clusters` to capture health in the failover and recovery tests. A backend’s health status changed when its application became unavailable, and the recovery capture documented its return. I used the response header to verify that requests could reach each backend when both were available. Stopping both FastAPI services produced a different result from losing one backend. The gateway and both sidecars still showed as running, but the request had no working application to execute it. The gateway returned **503 Service Unavailable**. [Connectivity evidence](../evidence/access-logs/sidecar-connectivity.txt) · [Shutdown response](../evidence/access-logs/gateway-backend-shutdown.txt) · [Failover clusters](../evidence/gateway-failover-clusters.txt) · [Recovery clusters](../evidence/gateway-recovery-clusters.txt) · [Instance headers](../evidence/gateway-load-balancing.txt)The gateway’s access log showed URX,UF on the 503 response. This showed that the upstream connection timed out and Envoy used up its retry attempts. [Connection failure log](../evidence/access-logs/gateway-upstream-connection-failure.txt)

### Retry, timeout, rate limit, and circuit breaker

| Test            | What I observed                                                                                                                                                     |
| --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Retry           | I requested `/api/fail?code=503`. The gateway eventually returned 503 and the access log showed `URX`, which indicates the upstream retry limit was reached.        |
| Timeout         | I requested a seven-second delay. The gateway returned **504** after about **5.002 seconds** and logged `UT`. A separate one-second request completed successfully. |
| Rate limit      | A request burst exceeded the local rate limit. The saved gateway log records the rate-limited responses, and the stats file captures the filter counter.            |
| Circuit breaker | The overflow test returned **three 503 responses**. The gateway log and stats capture record the request burst and overflow behavior.                               |

These tests helped me understand why the gateway returned a different response in each case. In the slow test, the request reached the backend, but the gateway stopped waiting after five seconds and returned 504. In the rate-limit test, the gateway ran out of tokens and returned 429. When I filled the queue in the circuit-breaker test, new requests that needed to wait could get a 503. Requests that already had a connection could still finish. In the retry test, I checked the log for URX, which showed that Envoy had used up its retry attempts. [Retry log](../evidence/access-logs/gateway-retry.log) · [Timeout and failure log](../evidence/access-logs/gateway-timeout-and-failure.log) · [Rate-limit log](../evidence/access-logs/gateway-rate-limit.log) · [Circuit-breaker log](../evidence/access-logs/gateway-circuit-breaker.log)

### Admin output and counters

I saved the admin output for the gateway and both sidecars. I used /server_info to check the Envoy version, /listeners to see which ports each proxy was listening on, and /clusters to check which backend addresses Envoy could reach and whether they were healthy. I used /stats?filter=upstream_rq to check the request counters and /config_dump to see the configuration Envoy was actually using. I also saved /stats/prometheus so the metrics were available in a format Prometheus could read. In one set of captures, the gateway showed 2 requests for backend_cluster and 0 for spark_backend. Sidecar 1 showed 72 requests, and sidecar 2 showed 73, for a total of 145. Each proxy keeps its own running count, and I saved the outputs at different times. The sidecars also count requests they forward to FastAPI for health checks and requests I sent directly to a sidecar. For the walkthrough, I followed one tagged request in both logs and checked that the gateway counter went from 1 to 2. [Gateway admin](../evidence/envoy-admin/gateway.txt) · [Sidecar 1 admin](../evidence/envoy-admin/sidecar-1.txt) · [Sidecar 2 admin](../evidence/envoy-admin/sidecar-2.txt)

### Load test results

I used `hey` to send **100 requests** to `/api/tables` with **one worker** and a cap of **four requests per second**. I kept those settings the same across both comparisons. The rate cap was below the live gateway’s configured five-per-second rate limit so that I could compare successful response times under the selected workload.

| Live gateway setup     |  Average | 95th percentile | HTTP 200 responses |
| ---------------------- | -------: | --------------: | -----------------: |
| One available backend  | 149.1 ms |      2,020.3 ms |            100/100 |
| Two available backends |  38.1 ms |        245.1 ms |            100/100 |

With two available backends, average latency was about **74% lower in this run**. The 95th percentile also fell, which shows that the slower responses completed sooner in the two-backend run. The request pace was capped and I ran a single comparison, so I use this as an observation for the tested workload. A separate test with more repetitions and different request rates would be needed to estimate capacity. For the sidecar comparison, I used a temporary benchmark gateway on port 10001. Both routes used the same FastAPI instance and the same table endpoint. One route passed through sidecar 1. The other matched a benchmark header and forwarded directly to FastAPI. I used the same client location and request settings for both runs.

| Benchmark gateway path | Average | 95th percentile | HTTP 200 responses |
| ---------------------- | ------: | --------------: | -----------------: |
| Through sidecar 1      |  7.5 ms |         20.0 ms |            100/100 |
| Direct to FastAPI      |  5.0 ms |          7.1 ms |            100/100 |

The sidecar path averaged **2.5 ms more**, and the 95th percentile was **12.9 ms higher** in this pair of runs. The extra hop gave me a local point for routing, logging, and measurement at each instance. I kept the sidecar comparison separate from the live gateway comparison because the benchmark gateway and client were running inside Docker on a different request path. The absolute times from the two experiments reflect those different setups. [One backend](../load/results/one-backend.txt) · [Two backends](../load/results/two-backends.txt) · [With sidecar](../load/results/with-sidecar.txt) · [Without sidecar](../load/results/without-sidecar.txt) · [Benchmark YAML](../load/sidecar-benchmark.yaml)

## 5. Testing

I wrote two automated FastAPI unit tests and a gateway integration test. The unit tests used FastAPI’s `TestClient` to check that a zero-second delay returned 200 and that asking the failure endpoint for 503 returned 503. The integration test sent an HTTP request to port 10000 and checked the 200 response, the healthy JSON status, and the backend-instance header. All three tests passed.

| Test area             | How I checked it                                                                        | Result                                                                                 |
| --------------------- | --------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------- |
| API unit tests        | Run the two tests in `tests/test_endpoints.py`                                          | 2 passed                                                                               |
| Gateway integration   | Run `tests/test_through_gateway.py` against the running gateway                         | 1 passed                                                                               |
| PostgreSQL operations | List tables, call the required `/api/tables/{name}/schema` route, and run a count query | 18 tables, 3 schema columns from an HTTP 200 response, and a distinct-month count of 9 |
| Invalid API requests  | Request a missing table and submit a non-SELECT command                                 | The API reported that the table was missing or that the request was rejected           |
| Spark job             | Submit a job and check the returned job ID                                              | Result saved in the repository                                                         |
| Proxy configuration   | Run `envoy --mode validate` against all three running configurations                    | Gateway and both sidecars returned configuration OK                                    |
| Failure and recovery  | Collect client responses, proxy logs, and cluster health                                | Failover, 503 during shutdown, and healthy response after restart observed             |

The automated tests focused on what could be repeated. For the behavior that depends on timing or running containers, I used manual tests and kept the outputs. In particular, an HTTP 503 by itself could have come from different components. Checking the access log or cluster status alongside the response helped me explain which action the gateway took. [Unit tests](../tests/test_endpoints.py) · [Gateway integration test](../tests/test_through_gateway.py) · [Spark job result](../evidence/spark-job-result.json)

## 6. Challenges and Resolutions

**Getting Docker Compose started.** The first time I ran Docker Compose for Project 2, I was one folder above the folder with the Compose file. Docker said it couldn’t find the configuration. Once I switched to the right folder, I was able to start the services. I also found and fixed a duplicate image entry during setup. After that, I knew to check the folder and the Compose file first when Docker gave me a startup error

**The benchmark gateway would not start.** The temporary gateway failed to start because it shared a network with sidecar 1 and both were trying to use Envoy base ID 0. I found the socket error in the Docker logs and restarted the benchmark gateway with base ID 101. Once both routes returned 200 OK, I ran the timed tests.

**Finding the same request in all logs.** MMy first search only showed the FastAPI entry. I searched the gateway logs for /api/tables, found the request I had tagged, and copied its request ID. Searching for that ID pulled up both proxy entries. That made it easier to show where the request went and match up the two logs for the demo.

**Testing what happens when a backend goes down.** When I paused one backend, the gateway still returned 200 OK. I checked the X-Backend-Instance header and saw that the other instance was handling the requests. I also checked the cluster health to confirm which backend was unavailable. Then I stopped both FastAPI services and got 503 Service Unavailable. After restarting them, I verified that /health returned 200 OK again.

## 7. Lessons Learned

The biggest thing I learned was how to follow a request through the system. The HTTP status told me what the client received, the proxy logs showed where Envoy sent the request, and the cluster view showed which backends were healthy. Once I matched the request ID in the gateway and sidecar logs, it was easier to see where the request went and how long each proxy recorded it taking. I also learned to set up each test based on what I wanted to see. I used a seven-second delay to trigger the gateway’s five-second timeout and sent a burst of requests to test rate limiting and circuit breaking. When I compared response times, I kept the number of requests and the pace the same. If I did this project again, I’d write down each command, what I expected to see, and where I wanted to save the output. I’d also repeat each benchmark a few times to see how consistent the results were. Using the data from Project 2 helped me see how the projects fit together. In Project 2, I built a pipeline that loaded data into PostgreSQL. In this project, I built an API so a client could request that data through the gateway. Adding a second backend let me see load balancing and failover in action. I could tell which instance answered and verify that requests still worked when one instance went down.

## 8. References and Appendices

### References

- Docker. (n.d.). _Networking in Compose_. [Docker documentation](https://docs.docker.com/compose/how-tos/networking/)
- Envoy Project. (n.d.). _Access logging_. [Envoy documentation](https://www.envoyproxy.io/docs/envoy/latest/configuration/observability/access_log/usage)
- Envoy Project. (n.d.). _Command line options_. [Envoy documentation](https://www.envoyproxy.io/docs/envoy/latest/operations/cli)
- Envoy Project. (n.d.). _HTTP routing_. [Envoy documentation](https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/http/http_routing)
- FastAPI. (n.d.). _Testing_. [FastAPI documentation](https://fastapi.tiangolo.com/tutorial/testing/)
- Dogan, J. B. (n.d.). _hey_. [GitHub repository](https://github.com/rakyll/hey)

### Appendix A – Configurations

- [Gateway YAML](../envoy/gateway.yaml)
- [Sidecar 1 YAML](../envoy/sidecar-1.yaml)
- [Sidecar 2 YAML](../envoy/sidecar-2.yaml)
- [Sidecar benchmark YAML](../load/sidecar-benchmark.yaml)

### Appendix B – Additional evidence

- [Successful gateway request](../evidence/access-logs/gateway-tables-success.log)
- [Failover response headers](../evidence/gateway-failover-headers.txt)
- [Recovery response headers](../evidence/gateway-recovery-headers.txt)
- [Circuit-breaker counters](../evidence/gateway-circuit-breaker-stats.txt)
- [Rate-limit counters](../evidence/gateway-rate-limit-stats.txt)
