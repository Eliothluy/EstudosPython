#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="${ROOT_DIR}/backend"
FRONTEND_DIR="${ROOT_DIR}/frontend"
UVICORN_BIN="${BACKEND_DIR}/.venv/bin/uvicorn"

if [[ ! -x "${UVICORN_BIN}" ]]; then
    if command -v uvicorn >/dev/null 2>&1; then
        UVICORN_BIN="$(command -v uvicorn)"
    else
        echo "[ERRO] uvicorn não encontrado em ${BACKEND_DIR}/.venv/bin/uvicorn nem no PATH." >&2
        echo "Execute 'make setup' antes de iniciar o ambiente de desenvolvimento." >&2
        exit 1
    fi
fi

if ! command -v pnpm >/dev/null 2>&1; then
    echo "[ERRO] pnpm não encontrado no PATH." >&2
    exit 1
fi

if [[ ! -f "${FRONTEND_DIR}/package.json" ]]; then
    echo "[ERRO] ${FRONTEND_DIR}/package.json não encontrado." >&2
    exit 1
fi

BACKEND_PID=""
FRONTEND_PID=""
CLEANED_UP=0

cleanup() {
    if [[ "${CLEANED_UP}" -eq 1 ]]; then
        return 0
    fi
    CLEANED_UP=1
    echo ""
    echo "[dev.sh] Encerrando servidores..."

    if [[ -n "${FRONTEND_PID}" ]] && kill -0 "${FRONTEND_PID}" 2>/dev/null; then
        kill -TERM "${FRONTEND_PID}" 2>/dev/null || true
    fi

    if [[ -n "${BACKEND_PID}" ]] && kill -0 "${BACKEND_PID}" 2>/dev/null; then
        kill -TERM "${BACKEND_PID}" 2>/dev/null || true
    fi

    wait "${FRONTEND_PID:-}" 2>/dev/null || true
    wait "${BACKEND_PID:-}" 2>/dev/null || true
    echo "[dev.sh] Servidores encerrados com sucesso."
}

trap cleanup INT TERM EXIT

mkdir -p "${ROOT_DIR}/data/backups"

PYTHON_BIN="${BACKEND_DIR}/.venv/bin/python"
if [[ ! -x "${PYTHON_BIN}" ]]; then
    PYTHON_BIN="$(command -v python3)"
fi

BACKEND_PORT_EXPLICIT="${PRA_BACKEND_PORT:-}"
BACKEND_PORT="${PRA_BACKEND_PORT:-8000}"
FRONTEND_PORT="${PRA_FRONTEND_PORT:-5173}"

is_port_free() {
    local port="$1"
    "${PYTHON_BIN}" -c "import socket, sys; s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1);
try:
    s.bind(('127.0.0.1', int(sys.argv[1])))
except OSError:
    sys.exit(1)
finally:
    s.close()" "${port}" >/dev/null 2>&1
}

if [[ -z "${BACKEND_PORT_EXPLICIT}" ]] && ! is_port_free "${BACKEND_PORT}"; then
    FOUND_PORT=""
    for candidate in $(seq 8010 8099); do
        if is_port_free "${candidate}"; then
            FOUND_PORT="${candidate}"
            break
        fi
    done
    if [[ -z "${FOUND_PORT}" ]]; then
        echo "[ERRO] Porta 8000 ocupada e nenhuma porta livre encontrada em 8010..8099." >&2
        exit 1
    fi
    echo "[dev.sh] Aviso: porta ${BACKEND_PORT} já está em uso; selecionando automaticamente a porta ${FOUND_PORT} para o backend."
    BACKEND_PORT="${FOUND_PORT}"
fi

export PRA_BACKEND_PORT="${BACKEND_PORT}"
export PRA_FRONTEND_PORT="${FRONTEND_PORT}"

echo "[dev.sh] Iniciando Backend FastAPI (Uvicorn) em http://127.0.0.1:${BACKEND_PORT} ..."
"${UVICORN_BIN}" app.main:app \
    --app-dir "${BACKEND_DIR}" \
    --reload \
    --reload-dir "${BACKEND_DIR}" \
    --host 127.0.0.1 \
    --port "${BACKEND_PORT}" &
BACKEND_PID=$!

echo "[dev.sh] Iniciando Frontend Vite (pnpm) em http://127.0.0.1:${FRONTEND_PORT} ..."
(
    cd "${FRONTEND_DIR}"
    exec pnpm dev --host 127.0.0.1 --port "${FRONTEND_PORT}"
) &
FRONTEND_PID=$!

echo "[dev.sh] Backend PID=${BACKEND_PID} | Frontend PID=${FRONTEND_PID}"
echo "[dev.sh] Pressione Ctrl+C para encerrar ambos os processos."

# Aguarda até que qualquer um dos processos finalize (sem polling)
wait -n "${BACKEND_PID}" "${FRONTEND_PID}" 2>/dev/null || true

echo "[dev.sh] Um dos processos foi finalizado. Encerrando ambiente..."
