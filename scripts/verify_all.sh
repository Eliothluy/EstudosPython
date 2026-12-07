#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="${ROOT_DIR}/backend"
FRONTEND_DIR="${ROOT_DIR}/frontend"
SANDBOX_IMAGE="${SANDBOX_DOCKER_IMAGE:-pra-python-sandbox:latest}"
PYTEST_BIN="${BACKEND_DIR}/.venv/bin/pytest"

log_step() {
    echo ""
    echo "============================================================"
    echo "[verify_all] $1"
    echo "============================================================"
}

# 1. Verificação da imagem Docker sandbox
log_step "1/3 Verificando imagem Docker sandbox (${SANDBOX_IMAGE})"
if ! command -v docker >/dev/null 2>&1; then
    echo "[FAIL] Docker CLI não encontrado no PATH." >&2
    exit 1
fi

if ! docker info >/dev/null 2>&1; then
    echo "[FAIL] Docker daemon não está acessível." >&2
    exit 1
fi

if ! docker image inspect "${SANDBOX_IMAGE}" >/dev/null 2>&1; then
    echo "[FAIL] Imagem Docker '${SANDBOX_IMAGE}' não encontrada. Execute 'make sandbox-build'." >&2
    exit 1
fi

docker run \
    --rm \
    --network none \
    --read-only \
    --cap-drop ALL \
    --security-opt no-new-privileges:true \
    --user 10001:10001 \
    --pids-limit 64 \
    --memory 256m \
    --tmpfs /tmp:rw,noexec,nosuid,size=32m \
    "${SANDBOX_IMAGE}" \
    python3 -c "import os, sys; assert os.getuid() == 10001; print(f'Sandbox OK: Python {sys.version_info.major}.{sys.version_info.minor} UID={os.getuid()}')"
echo "[PASS] Imagem Docker sandbox verificada com flags de segurança."

# 2. Typecheck + Build do Frontend com pnpm
log_step "2/3 Executando typecheck e build do Frontend (pnpm)"
if ! command -v pnpm >/dev/null 2>&1; then
    echo "[FAIL] pnpm não encontrado no PATH." >&2
    exit 1
fi

if [[ ! -f "${FRONTEND_DIR}/package.json" ]]; then
    echo "[FAIL] ${FRONTEND_DIR}/package.json não encontrado." >&2
    exit 1
fi

(
    cd "${FRONTEND_DIR}"
    pnpm exec tsc --noEmit
    pnpm build
)
echo "[PASS] Frontend typecheck e build concluídos sem erros."

# 3. Pytest completo do Backend (inclui test_all_solutions_e2e.py)
log_step "3/3 Executando suíte pytest completa do Backend"
if [[ ! -x "${PYTEST_BIN}" ]]; then
    if command -v pytest >/dev/null 2>&1; then
        PYTEST_BIN="$(command -v pytest)"
    else
        echo "[FAIL] pytest não encontrado em ${BACKEND_DIR}/.venv/bin/pytest nem no PATH." >&2
        exit 1
    fi
fi

if [[ ! -d "${BACKEND_DIR}/tests" ]]; then
    echo "[FAIL] Diretório ${BACKEND_DIR}/tests não encontrado." >&2
    exit 1
fi

"${PYTEST_BIN}" "${BACKEND_DIR}/tests" --ignore="${BACKEND_DIR}/tests/test_all_solutions_e2e.py" -v
"${PYTEST_BIN}" "${BACKEND_DIR}/tests/test_all_solutions_e2e.py" -n auto -v
echo "[PASS] Suíte pytest completa aprovada."

echo ""
echo "[verify_all] TODAS AS VERIFICAÇÕES CONCLUÍDAS COM SUCESSO."
