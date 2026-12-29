FROM python:3.14-slim
WORKDIR /app
COPY requirements.lock ./
# Before the code, so a code change doesn't install every package again.
RUN python -m pip install --disable-pip-version-check -r requirements.lock
COPY src/api/pyproject.toml ./
COPY src/api/app ./app
COPY src/engine/*.py ./engine/
COPY src/api/alembic.ini ./
RUN python -m pip install --disable-pip-version-check --no-deps .

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--no-access-log"]
