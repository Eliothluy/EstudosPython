SHELL := /usr/bin/env bash
.DEFAULT_GOAL := help

SANDBOX_IMAGE ?= pra-python-sandbox:latest
BACKEND_DIR := backend
FRONTEND_DIR := frontend
SANDBOX_DIR := sandbox
VENV_DIR := $(BACKEND_DIR)/.venv
VENV_PYTHON := $(VENV_DIR)/bin/python
VENV_PYTEST := $(VENV_DIR)/bin/pytest
VENV_UVICORN := $(VENV_DIR)/bin/uvicorn
PYTHON_VERSION ?= 3.12

.PHONY: help setup sandbox-build dev-backend dev-frontend build-frontend test test-e2e verify-all

help:
	@echo "Python Research Academy — Alvos disponíveis:"
	@echo "  make setup           Configura ambiente Python 3.12, deps backend e pnpm frontend"
	@echo "  make sandbox-build   Constrói a imagem Docker isolada ($(SANDBOX_IMAGE))"
	@echo "  make dev-backend     Inicia FastAPI/Uvicorn em 127.0.0.1:8000"
	@echo "  make dev-frontend    Inicia Vite Dev Server via pnpm em 127.0.0.1:5173"
	@echo "  make build-frontend  Executa typecheck (pnpm exec tsc --noEmit) e pnpm build"
	@echo "  make test            Executa suíte backend exceto E2E completo de soluções"
	@echo "  make test-e2e        Executa backend/tests/test_all_solutions_e2e.py (129 soluções)"
	@echo "  make verify-all      Executa scripts/verify_all.sh (Docker, pnpm build, pytest completo)"

setup:
	@mkdir -p data/backups
	@if [ ! -d "$(VENV_DIR)" ]; then \
		if command -v uv >/dev/null 2>&1; then \
			uv venv --python $(PYTHON_VERSION) "$(VENV_DIR)"; \
		elif command -v python$(PYTHON_VERSION) >/dev/null 2>&1; then \
			python$(PYTHON_VERSION) -m venv "$(VENV_DIR)"; \
		else \
			python3 -m venv "$(VENV_DIR)"; \
		fi; \
	fi
	@if [ -f "$(BACKEND_DIR)/pyproject.toml" ]; then \
		if command -v uv >/dev/null 2>&1; then \
			uv pip install --python "$(VENV_PYTHON)" -e "$(BACKEND_DIR)[dev]" || uv pip install --python "$(VENV_PYTHON)" -e "$(BACKEND_DIR)"; \
		else \
			"$(VENV_PYTHON)" -m pip install -e "$(BACKEND_DIR)[dev]" || "$(VENV_PYTHON)" -m pip install -e "$(BACKEND_DIR)"; \
		fi; \
	elif [ -f "$(BACKEND_DIR)/requirements.txt" ]; then \
		if command -v uv >/dev/null 2>&1; then \
			uv pip install --python "$(VENV_PYTHON)" -r "$(BACKEND_DIR)/requirements.txt"; \
		else \
			"$(VENV_PYTHON)" -m pip install -r "$(BACKEND_DIR)/requirements.txt"; \
		fi; \
	else \
		echo "Aviso: Nenhum pyproject.toml ou requirements.txt encontrado em $(BACKEND_DIR)/ ainda."; \
	fi
	@if [ -f "$(FRONTEND_DIR)/package.json" ]; then \
		cd "$(FRONTEND_DIR)" && (pnpm install --frozen-lockfile || pnpm install); \
	else \
		echo "Aviso: $(FRONTEND_DIR)/package.json ainda não existe."; \
	fi

sandbox-build:
	@test -f "$(SANDBOX_DIR)/Dockerfile" || { echo "Erro: $(SANDBOX_DIR)/Dockerfile não encontrado."; exit 1; }
	docker build -t "$(SANDBOX_IMAGE)" -f "$(SANDBOX_DIR)/Dockerfile" "$(SANDBOX_DIR)"

dev-backend:
	@test -x "$(VENV_UVICORN)" || { echo "Erro: uvicorn não encontrado em $(VENV_UVICORN). Execute 'make setup'."; exit 1; }
	"$(VENV_UVICORN)" app.main:app --app-dir "$(BACKEND_DIR)" --reload --host 127.0.0.1 --port 8000

dev-frontend:
	@test -f "$(FRONTEND_DIR)/package.json" || { echo "Erro: $(FRONTEND_DIR)/package.json não encontrado."; exit 1; }
	cd "$(FRONTEND_DIR)" && pnpm dev --host 127.0.0.1 --port 5173

build-frontend:
	@test -f "$(FRONTEND_DIR)/package.json" || { echo "Erro: $(FRONTEND_DIR)/package.json não encontrado."; exit 1; }
	cd "$(FRONTEND_DIR)" && pnpm exec tsc --noEmit && pnpm build

test:
	@test -x "$(VENV_PYTEST)" || { echo "Erro: pytest não encontrado em $(VENV_PYTEST). Execute 'make setup'."; exit 1; }
	"$(VENV_PYTEST)" "$(BACKEND_DIR)/tests" -v --ignore="$(BACKEND_DIR)/tests/test_all_solutions_e2e.py"

test-e2e:
	@test -x "$(VENV_PYTEST)" || { echo "Erro: pytest não encontrado em $(VENV_PYTEST). Execute 'make setup'."; exit 1; }
	@test -f "$(BACKEND_DIR)/tests/test_all_solutions_e2e.py" || { echo "Erro: $(BACKEND_DIR)/tests/test_all_solutions_e2e.py não encontrado."; exit 1; }
	"$(VENV_PYTEST)" "$(BACKEND_DIR)/tests/test_all_solutions_e2e.py" -n auto -v

verify-all:
	./scripts/verify_all.sh
