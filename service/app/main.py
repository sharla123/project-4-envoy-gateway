import asyncio
import logging
import os
import re
from contextlib import asynccontextmanager
from urllib.parse import urlparse
from uuid import uuid4

import asyncpg
from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request
from pydantic import BaseModel

from .spark_jobs import run_sample_job



@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.db_pool = await asyncpg.create_pool(
        dsn=os.environ["POSTGRES_DSN"],
        min_size=0,
        max_size=5,
    )
    try:
        yield
    finally:
        await app.state.db_pool.close()


app = FastAPI(lifespan=lifespan)
@app.middleware("http")
async def add_instance_header(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Backend-Instance"] = os.getenv("BACKEND_INSTANCE", "instance-1")
    return response


@app.get("/health")
async def health(request: Request):
    try:
        await asyncio.wait_for(
            request.app.state.db_pool.fetchval("SELECT 1"),
            timeout=1,
        )
    except (asyncpg.PostgresError, OSError, asyncio.TimeoutError):
        raise HTTPException(status_code=503, detail="PostgreSQL is unavailable")

    spark_master = urlparse(
        os.getenv("SPARK_MASTER", "spark://spark-master:7077")
    )
    try:
        _, connection = await asyncio.wait_for(
            asyncio.open_connection(spark_master.hostname, spark_master.port),
            timeout=1,
        )
        connection.close()
        await connection.wait_closed()
    except (OSError, asyncio.TimeoutError):
        raise HTTPException(status_code=503, detail="Spark master is unavailable")

    return {"status": "healthy"}


@app.get("/api/tables")
async def list_tables(request: Request):
    rows = await request.app.state.db_pool.fetch(
        """
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = 'public'
          AND table_type = 'BASE TABLE'
        ORDER BY table_name
        """
    )
    return {"tables": [row["table_name"] for row in rows]}

@app.get("/api/tables/{name}/schema")
async def table_schema(name: str, request: Request):
    rows = await request.app.state.db_pool.fetch(
        """
        SELECT column_name, data_type
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = $1
        ORDER BY ordinal_position
        """,
        name,
    )

    if not rows:
        raise HTTPException(status_code=404, detail="Table not found")

    return {"table": name, "columns": [dict(row) for row in rows]}

class QueryRequest(BaseModel):
    sql: str


@app.post("/api/query")
async def run_query(query: QueryRequest, request: Request):
    sql = query.sql.strip()

    if not re.match(r"SELECT\b", sql, re.IGNORECASE):
        raise HTTPException(status_code=400, detail="Only SELECT queries are allowed")

    pool = request.app.state.db_pool
    try:
        async with pool.acquire(timeout=3) as connection:
            async with connection.transaction(readonly=True):
                rows = await connection.fetch(sql, timeout=3)
    except asyncio.TimeoutError:
        raise HTTPException(status_code=504, detail="The query timed out")
    except (asyncpg.PostgresConnectionError, OSError):
        raise HTTPException(status_code=503, detail="PostgreSQL is unavailable")
    except asyncpg.PostgresError:
        raise HTTPException(status_code=400, detail="PostgreSQL rejected the query")

    return {"rows": [dict(row) for row in rows]}

@app.get("/api/slow")
async def slow_response(seconds: float = Query(1, ge=0)):
    await asyncio.sleep(seconds)
    return {"waited_seconds": seconds}


@app.get("/api/fail")
async def fail_response(code: int = Query(500, ge=400, le=599)):
    raise HTTPException(status_code=code, detail="Test failure")

jobs = {}
spark_job_lock = asyncio.Lock()


async def run_spark_job(job_id: str):
    job = jobs[job_id]

    async with spark_job_lock:
        job["status"] = "running"
        try:
            row_count = await asyncio.to_thread(run_sample_job)
        except Exception:
            logging.exception("Spark job %s failed", job_id)
            job["status"] = "failed"
        else:
            job["row_count"] = row_count
            job["status"] = "completed"


@app.post("/api/spark/jobs", status_code=202)
async def submit_spark_job(background_tasks: BackgroundTasks):
    job_id = str(uuid4())
    jobs[job_id] = {"job_id": job_id, "status": "queued"}
    background_tasks.add_task(run_spark_job, job_id)
    return {"job_id": job_id, "status": "queued"}


@app.get("/api/spark/jobs/{job_id}")
async def get_spark_job(job_id: str):
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="Spark job not found")
    return jobs[job_id]