# Recorded demo outline

Target **11–13 minutes** with screen recording and voice narration. Start with Project 2's database and Spark services ready. Use the Project 4 terminal for the commands and open the architecture and evidence files before recording.

| Time | Show | Narration |
|---|---|---|
| 0:00–2:00 | Architecture diagram and port map | “I reused PostgreSQL and Spark from Project 2. The client calls the gateway on port 10000. The gateway picks an Envoy sidecar, and that sidecar forwards to its FastAPI instance on loopback.” |
| 2:00–5:00 | Project 4 startup or service state, `/health`, `/api/tables`, and the schema route | “The backend header tells me which instance answered. The monthly sales schema shows the request reached the existing PostgreSQL data.” |
| 5:00–6:30 | Gateway and sidecar access logs with the same request ID and the gateway counter change | “The gateway sent the request to port 15001. The sidecar forwarded it to port 8000. Both logs show 200 and the same request ID.” |
| 6:30–9:30 | Show one backend become unhealthy, a successful request to the remaining instance, and recovery after restoring the backend. Show the retry and rate-limit results. | “The cluster view shows the backend health. The response header shows which instance handled the request. For retries, the log flagged URX. The rate-limit test returned 429 and the filter counter increased.” |
| 9:30–11:00 | Show the report's load-test tables and the raw result files | “Both configurations returned 200 on all 100 requests. In this run, two backends averaged 38.1 ms compared with 149.1 ms for one. In the controlled sidecar comparison, the additional hop averaged 2.5 ms.” |
| 11:00–12:00 | Brief reflection | “The sidecar added a place to trace and measure each backend. Matching the request ID helped me follow a request across both proxies. I would run more benchmark repetitions next time.” |

## Commands for the recording

```powershell
docker compose up -d
docker compose ps
curl.exe -i http://127.0.0.1:10000/health
curl.exe -i http://127.0.0.1:10000/api/tables
curl.exe -i http://127.0.0.1:10000/api/tables/analytics_monthly_sales/schema
curl.exe -i "http://127.0.0.1:10000/api/fail?code=503"
curl.exe -i "http://127.0.0.1:10000/api/slow?seconds=7"
```

For the failover segment, pause only `api2`, allow time for the active health checks to mark it unhealthy, and show a request returning 200 with the instance 1 header. Unpause `api2` afterward. Use the saved `/clusters` evidence to show the unhealthy and recovered states. Show the full-outage response separately using the saved 503 evidence.

Display the saved rate-limit log and counter alongside the walkthrough. If you repeat the demonstration live, use the tested local gateway and the same short request burst from your project notes.

After recording, open the video and check the first and last minute, the audio, and whether the terminal is readable. Upload it using the instructor's submission instructions and verify the link is accessible to the instructor.
