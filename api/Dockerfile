FROM python:3.14-slim
WORKDIR /app
COPY api/pyproject.toml ./
COPY api/app ./app
COPY api/alembic.ini ./
COPY api/alembic ./alembic
RUN python -m pip install --disable-pip-version-check .

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
