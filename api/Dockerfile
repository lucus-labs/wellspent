FROM python:3.14-slim
WORKDIR /app
COPY requirements.lock ./
COPY api/pyproject.toml ./
COPY api/app ./app
COPY api/alembic.ini ./
COPY api/alembic ./alembic
RUN python -m pip install --disable-pip-version-check -r requirements.lock \
    && python -m pip install --disable-pip-version-check --no-deps .

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--no-access-log"]
