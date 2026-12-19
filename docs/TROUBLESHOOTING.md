# Troubleshooting

| Symptom | Diagnosis | Resolution |
|---|---|---|
| Compose says no configuration file was provided | PowerShell was one folder above the Project 2 Compose file | Change into the Project 2 checkout with the Compose file and run startup again |
| Compose reports that `image` is already defined | A service definition contained a duplicate key | Remove the duplicate and restart the affected services |
| The temporary benchmark gateway exits with a socket bind error at base ID 0 | Both Envoy processes used the same base ID in the shared network namespace | Start the temporary benchmark gateway with `--base-id 101` and verify both routes before measuring |
| The first walkthrough filter only shows the FastAPI line | The filtered snapshot missed the matching proxy lines | Find the tagged request in the gateway logs, then search all service logs for the exact request ID |
| `/api/tables` returns 503 while both apps are stopped | The gateway has no reachable API service and the response reports an upstream connection timeout | Restore the two API services and check that `/health` returns 200 |
| A seven-second slow request returns 504 | The request exceeded the five-second route timeout | Check the gateway access log for `UT` and compare it with the successful one-second request |
| A controlled 503 logs `URX` | The gateway used its retry policy and reached the limit | Compare the gateway and sidecar logs for the retry test |
| Burst requests return 429 | The gateway's rate limiter rejected excess requests | Check the rate-limit counter and use a paced workload for latency comparisons |

For a quick check, start with `docker compose ps`, then send a health request through port 10000. If the request fails, check the gateway's cluster health and the selected sidecar's logs. When correlating two proxy logs, search both for the same request ID.

```powershell
docker compose ps
curl.exe -i http://127.0.0.1:10000/health
docker compose logs --no-color --tail 50 gateway sidecar sidecar2
```

The final run recovered with HTTP 200 after the shutdown test. All three Envoy configurations passed `envoy --mode validate`. Envoy also printed an `internal_address_config` migration warning alongside the successful validations. [Shutdown evidence](../evidence/access-logs/gateway-backend-shutdown.txt) · [Retry evidence](../evidence/access-logs/gateway-retry.log) · [Timeout evidence](../evidence/access-logs/gateway-timeout-and-failure.log)
