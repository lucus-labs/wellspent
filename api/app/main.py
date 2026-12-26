import os

import psycopg
from fastapi import FastAPI
from fastapi.responses import JSONResponse

app = FastAPI(title="wellspent API")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


def database_is_ready() -> bool:
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        return False

    try:
        with psycopg.connect(database_url, connect_timeout=2) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
        return True
    except psycopg.Error:
        return False


@app.get("/ready")
def ready() -> JSONResponse:
    if database_is_ready():
        return JSONResponse(
            status_code=200,
            content={"status": "ready", "database": "ok"},
        )

    return JSONResponse(
        status_code=503,
        content={"status": "not_ready", "database": "unavailable"},
    )
