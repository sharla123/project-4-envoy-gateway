# Project 4 – Envoy API Gateway and Sidecars

This DATA 430 project exposes the PostgreSQL data and Spark cluster from Project 2 through FastAPI. A client connects to an Envoy gateway, which forwards requests to one of two Envoy sidecars. Each sidecar forwards to its paired API instance. The project demonstrates routing, health checks, failover, timeouts, retries, rate limiting, and circuit breaking.

## Prerequisites

- Docker Desktop with Docker Compose.
- The Project 2 checkout with its PostgreSQL data loaded and its Spark services configured.
- The local Project 4 environment settings required by Compose. Use the provided environment template and fill in the values locally.
- PowerShell or Bash with `curl`. Python is needed for the gateway integration test. The load test uses [hey](https://github.com/rakyll/hey).

## Start and verify the stack

Run this from the Project 2 folder containing its Compose file.

```powershell
docker compose up -d project-db spark-master spark-worker
```

Switch to the Project 4 repository root and run:

```powershell
docker compose up -d
docker compose ps
curl.exe -i http://127.0.0.1:10000/health
curl.exe -i http://127.0.0.1:10000/api/tables
curl.exe -i http://127.0.0.1:10000/api/tables/analytics_monthly_sales/schema
```

The health request should return `200 OK` with `{"status":"healthy"}`. The table request should return the PostgreSQL table list. The schema request should return `sales_month`, `total_revenue`, and `order_count`. The `x-backend-instance` response header identifies the API instance.

For Bash, the full startup and shutdown commands are:

```bash
bash scripts/start-all.sh /path/to/project-2
bash scripts/stop-all.sh /path/to/project-2
```

On Windows, run `docker compose stop` from the Project 4 root. Then run `docker compose stop project-db spark-master spark-worker` from Project 2 when those services are no longer needed.

## API routes

| Method | Route | Result |
|---|---|---|
| GET | `/health` | Reports backend health |
| GET | `/api/tables` | Lists the PostgreSQL tables |
| GET | `/api/tables/{name}/schema` | Lists column names and PostgreSQL types |
| POST | `/api/query` | Runs a read-only SELECT query |
| POST | `/api/spark/jobs` | Submits a small Spark job and returns its ID |
| GET | `/api/spark/jobs/{id}` | Returns the job status |
| GET | `/api/slow?seconds=7` | Delays the response for timeout testing |
| GET | `/api/fail?code=503` | Returns a controlled failure for retry testing |

## Run the tests

The integration test requires a running gateway. The unit command uses the API image and installs its test client dependency in the temporary container.

```powershell
python -m unittest discover -s tests -p "test_through_gateway.py" -v
docker compose run --rm --no-deps -v "${PWD}/tests:/tests:ro" --entrypoint sh api -c "python -m pip install --quiet httpx && python -m unittest discover -s /tests -p test_endpoints.py -v"
```

Validate the three proxy configurations with the stack running.

```powershell
docker compose exec -T gateway envoy --mode validate -c /etc/envoy/envoy.yaml
docker compose exec -T sidecar envoy --mode validate -c /etc/envoy/envoy.yaml
docker compose exec -T sidecar2 envoy --mode validate -c /etc/envoy/envoy.yaml
```

## Load test

Each recorded run used 100 requests, one worker, and a cap of four requests per second. Run the gateway benchmark with both backends ready. For the one-backend scenario, pause `api2`, wait for Envoy to report it unhealthy, repeat the command with a separate output filename, and then unpause `api2`.

```bash
bash load/run-load-test.sh two-backends-repeat.txt
```

The script writes its result under `load/results/`. The sidecar comparison used a temporary gateway on port 10001 and sent both routes to instance 1. The detailed setup is in the sidecar documentation.

## Project documents

- [Project report](docs/PROJECT_REPORT.md)
- [Architecture and ports](docs/ARCHITECTURE.md)
- [Gateway configuration and response flags](docs/ENVOY_GATEWAY.md)
- [Sidecar evidence, metrics, and benchmarks](docs/SIDECAR_AND_OBSERVABILITY.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Recorded benchmark results](load/results/)
