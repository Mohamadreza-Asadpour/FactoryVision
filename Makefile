.PHONY: help install-backend install-frontend build-cpp test-cpp run-backend run-frontend seed benchmark test test-all docker-up docker-down

help:
	@echo "FactoryVision AI - targets:"
	@echo "  install-backend   : pip install backend requirements (+ alembic table setup on first run)"
	@echo "  install-frontend  : npm install (frontend)"
	@echo "  build-cpp         : build C++ core + pybind11 extension"
	@echo "  run-backend       : uvicorn on :8000"
	@echo "  run-frontend      : vite dev server on :3000"
	@echo "  seed              : seed demo data (lines, products, rules, users) via real pipeline"
	@echo "  benchmark         : run performance benchmark"
	@echo "  test / test-all   : pytest / pytest + C++ tests"

install-backend:
	pip install -r backend/requirements.txt
	pip install pybind11

install-frontend:
	cd frontend && npm install

build-cpp:
	cd cpp && cmake -S . -B build -DCMAKE_BUILD_TYPE=Release && cmake --build build -j

test-cpp:
	cd cpp && cmake --build build -j && ctest --test-dir build --output-on-failure

run-backend:
	python -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload

run-frontend:
	cd frontend && npm run dev -- --host 0.0.0.0 --port 3000

seed:
	python scripts/seed_demo.py

benchmark:
	python scripts/benchmark.py

test:
	python -m pytest backend/tests -q

test-all: test
	cd cpp && ctest --test-dir build --output-on-failure

docker-up:
	docker compose up -d --build

docker-down:
	docker compose down
