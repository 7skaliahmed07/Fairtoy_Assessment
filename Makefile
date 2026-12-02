.PHONY: setup seed reset api web test test-postgres gen-api pipeline

setup:          ## install backend and frontend dependencies
	cd backend && uv sync
	cd web && npm install

seed:           ## reload the catalogue from data/raw (keeps flags) and report what changed for flagged suppliers
	cd backend && uv run fairtoy seed

reset:          ## delete the database (flags too) and reseed
	cd backend && uv run fairtoy reset

api:            ## FastAPI on :8000 (auto-seeds an empty DB); docs at /docs
	cd backend && uv run uvicorn fairtoy.api.app:create_app --factory --reload --port 8000

web:            ## Vite dev server on :5173, proxies /api to :8000
	cd web && npm run dev

test:           ## backend + frontend tests
	cd backend && uv run pytest -q
	cd web && npm test

test-postgres:  ## API tests on PostgreSQL: make test-postgres PG=postgresql+psycopg://user@localhost/fairtoy_test
	cd backend && uv sync --group postgres && FAIRTOY_TEST_DATABASE_URL=$(PG) uv run pytest -q

gen-api:        ## regenerate frontend types from the running API's OpenAPI
	cd web && npm run gen:api

pipeline:       ## process raw data and refresh analytical reports
	cd backend && uv run fairtoy pipeline