.PHONY: build test web-build api-build engine-build taxdata-build deploy-check

build:
	./scripts/build.sh

test:
	.venv/bin/python -m pytest tests -q

web-build:
	cd web && npm ci && npm run build

api-build:
	.venv/bin/python -m pip install --disable-pip-version-check -e ./api

engine-build:
	.venv/bin/python -m pip install --disable-pip-version-check -e ./engine

taxdata-build:
	.venv/bin/python -m pip install --disable-pip-version-check -e ./taxdata

deploy-check:
	docker compose -f deploy/docker-compose.yml config
