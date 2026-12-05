from contextlib import asynccontextmanager
import os

import asyncpg
from fastapi import FastAPI, Request


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.db_pool = await asyncpg.create_pool(
        dsn=os.environ["POSTGRES_DSN"],
        min_size=1,
        max_size=5,
    )
    try:
        yield
    finally:
        await app.state.db_pool.close()


app = FastAPI(lifespan=lifespan)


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