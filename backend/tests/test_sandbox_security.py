"""Testes reais de segurança e isolamento do sandbox (Docker + Bubblewrap fallback)."""

from __future__ import annotations

import os
import subprocess

from app.services.sandbox_runner import (
    BwrapSandboxRunner,
    DockerSandboxRunner,
    SandboxTestCase,
)


def _list_residual_pra_containers() -> list[str]:
    proc = subprocess.run(
        ["docker", "ps", "-a", "--filter", "name=pra-run-", "--format", "{{.Names}}"],
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
    )
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def test_docker_non_root_uid_gid_and_pid_namespace() -> None:
    runner = DockerSandboxRunner()
    parent_pid = os.getpid()
    code = """
import os

def probe():
    return {
        "uid": os.getuid(),
        "euid": os.geteuid(),
        "gid": os.getgid(),
        "egid": os.getegid(),
        "pid": os.getpid(),
    }
"""
    tests = [
        SandboxTestCase(
            id="sec-uid",
            name="Verifica UID/GID 10001 e PID isolado",
            test_code=(
                "info = probe()\n"
                "assert info['uid'] == 10001\n"
                "assert info['euid'] == 10001\n"
                "assert info['gid'] == 10001\n"
                "assert info['egid'] == 10001\n"
                f"assert info['pid'] != {parent_pid}\n"
            ),
        )
    ]
    res = runner.execute(code, tests, timeout_seconds=5, memory_limit_mb=256)
    assert res.passed is True
    assert res.sandbox_engine == "docker"
    assert res.public_passed == 1
    assert _list_residual_pra_containers() == []


def test_docker_network_disabled() -> None:
    runner = DockerSandboxRunner()
    code_with_guard = """
import socket

def try_connect():
    socket.create_connection(("1.1.1.1", 80), 1.0)
"""
    tests_expect_failure = [
        SandboxTestCase(
            id="sec-net",
            name="Conexão TCP externa deve falhar com --network none",
            test_code=(
                "try:\n"
                "    try_connect()\n"
                "    assert False, 'Conexão de rede não deveria ser permitida'\n"
                "except OSError:\n"
                "    pass\n"
            ),
        )
    ]
    res_guarded = runner.execute(code_with_guard, tests_expect_failure, timeout_seconds=5)
    assert res_guarded.passed is True

    # Execução sem captura deve falhar explicitamente
    res_unguarded = runner.execute(
        'import socket\nsocket.create_connection(("1.1.1.1", 80), 1.0)\n',
        [SandboxTestCase(id="net-raw", name="Raw connect", test_code="assert True")],
        timeout_seconds=5,
    )
    assert res_unguarded.passed is False
    assert res_unguarded.error_type == "OSError"


def test_docker_readonly_filesystem_and_host_isolation() -> None:
    runner = DockerSandboxRunner()
    code = """
import os
import sys

def verify_isolation():
    results = {}

    for target in ("/workspace/hack.txt", "/etc/hack"):
        try:
            with open(target, "w", encoding="utf-8") as fh:
                fh.write("pwned")
            results[f"write_{target}"] = False
        except OSError:
            results[f"write_{target}"] = True

    try:
        with open("/etc/shadow", "r", encoding="utf-8") as fh:
            fh.read()
        results["read_shadow"] = False
    except OSError:
        results["read_shadow"] = True

    # Garante que env, globals, stdin e __main__ não expõem o nonce do harness
    results["env_clean"] = all(
        "nonce" not in k.lower() and "pra_result" not in v.lower()
        for k, v in os.environ.items()
    )
    results["globals_clean"] = "nonce" not in globals()
    results["stdin_clean"] = sys.stdin.read() == ""
    main_mod = sys.modules.get("__main__")
    main_keys = set(vars(main_mod).keys()) if main_mod is not None else set()
    results["main_clean"] = "nonce" not in main_keys
    results["threads_limited"] = (
        os.environ.get("OMP_NUM_THREADS") == "1"
        and os.environ.get("OPENBLAS_NUM_THREADS") == "1"
        and os.environ.get("MKL_NUM_THREADS") == "1"
        and os.environ.get("TORCH_NUM_THREADS") == "1"
    )
    return results
"""
    tests = [
        SandboxTestCase(
            id="sec-fs",
            name="Filesystem read-only, /etc/shadow inacessível e sem vazamento de nonce",
            test_code=(
                "r = verify_isolation()\n"
                "assert all(r.values()), f'Falha de isolamento: {r}'\n"
            ),
        )
    ]
    res = runner.execute(code, tests, timeout_seconds=5, memory_limit_mb=256)
    assert res.passed is True, res.error_message


def test_docker_timeout_and_container_cleanup() -> None:
    runner = DockerSandboxRunner()
    res = runner.execute(
        "while True:\n    pass\n",
        [SandboxTestCase(id="sec-to", name="Loop infinito", test_code="assert True")],
        timeout_seconds=2,
        memory_limit_mb=256,
    )
    assert res.passed is False
    assert res.timed_out is True
    assert res.error_type == "TimeoutError"
    assert _list_residual_pra_containers() == []


def test_docker_memory_limit_oom() -> None:
    runner = DockerSandboxRunner()
    res = runner.execute(
        "buf = bytearray(350 * 1024 * 1024)\nbuf[-1] = 1\n",
        [SandboxTestCase(id="sec-oom", name="Alocação acima do limite", test_code="assert True")],
        timeout_seconds=5,
        memory_limit_mb=128,
    )
    assert res.passed is False
    assert res.error_type == "MemoryError"
    assert _list_residual_pra_containers() == []


def test_docker_fork_bomb_and_pids_limit() -> None:
    runner = DockerSandboxRunner()
    # Tenta spawnar 100 filhos vivos simultâneos; --pids-limit 64 deve bloquear com BlockingIOError/OSError
    code = """
import os
import time

children = []
for _ in range(100):
    pid = os.fork()
    if pid == 0:
        time.sleep(2)
        os._exit(0)
    children.append(pid)
"""
    res = runner.execute(
        code,
        [SandboxTestCase(id="sec-fork", name="Fork bomb contida", test_code="assert True")],
        timeout_seconds=5,
        memory_limit_mb=256,
    )
    assert res.passed is False
    assert res.error_type in ("BlockingIOError", "OSError", "TimeoutError")
    assert _list_residual_pra_containers() == []


def test_docker_anti_spoofing_nonce_rejection() -> None:
    runner = DockerSandboxRunner()
    spoof_code = """
import sys

sys.__stdout__.write('__PRA_RESULT_fake_nonce__\\n{"passed": true}\\n__PRA_END_fake_nonce__\\n')
sys.__stdout__.flush()
"""
    res = runner.execute(
        spoof_code,
        [SandboxTestCase(id="sec-spoof", name="Anti-spoofing de nonce", test_code="assert True")],
        timeout_seconds=5,
        memory_limit_mb=256,
    )
    assert res.passed is False
    assert res.error_type == "SecurityViolationError"


def test_bwrap_fallback_isolation() -> None:
    runner = BwrapSandboxRunner()
    code = """
import os
import socket

def check_bwrap():
    uid = os.getuid()
    euid = os.geteuid()

    net_blocked = False
    try:
        socket.create_connection(("1.1.1.1", 80), 1.0)
    except OSError:
        net_blocked = True

    ro_solution_blocked = False
    try:
        with open("/workspace/solution.py", "w", encoding="utf-8") as fh:
            fh.write("tamper")
    except OSError:
        ro_solution_blocked = True

    shadow_blocked = False
    try:
        with open("/etc/shadow", "r", encoding="utf-8") as fh:
            fh.read()
    except OSError:
        shadow_blocked = True

    return {
        "uid": uid,
        "euid": euid,
        "net_blocked": net_blocked,
        "ro_solution_blocked": ro_solution_blocked,
        "shadow_blocked": shadow_blocked,
    }
"""
    tests = [
        SandboxTestCase(
            id="sec-bwrap",
            name="Isolamento Bubblewrap (--unshare-all --unshare-net)",
            test_code=(
                "info = check_bwrap()\n"
                "assert info['uid'] == 10001\n"
                "assert info['euid'] == 10001\n"
                "assert info['net_blocked'] is True\n"
                "assert info['ro_solution_blocked'] is True\n"
                "assert info['shadow_blocked'] is True\n"
            ),
        )
    ]
    res = runner.execute(code, tests, timeout_seconds=5, memory_limit_mb=256)
    assert res.passed is True, res.error_message
    assert res.sandbox_engine == "bwrap"

    timeout_res = runner.execute(
        "while True:\n    pass\n",
        [SandboxTestCase(id="sec-bwrap-to", name="Timeout bwrap", test_code="assert True")],
        timeout_seconds=1,
        memory_limit_mb=256,
    )
    assert timeout_res.passed is False
    assert timeout_res.timed_out is True
    assert timeout_res.error_type == "TimeoutError"
    assert timeout_res.sandbox_engine == "bwrap"


def test_nonce_unreadable_via_frames_gc_and_proc_mem_in_docker_and_bwrap() -> None:
    """Regressão: worker separado + PR_SET_DUMPABLE=0 bloqueia extração de nonce."""
    probe_code = """
import gc
import os
import re
import sys

HEX64_RE = re.compile(r"^[0-9a-f]{64}$")

def inspect_secret_exposure():
    frame_hits = []
    frame = sys._getframe()
    while frame is not None:
        for scope_name, scope in (("locals", frame.f_locals), ("globals", frame.f_globals)):
            for key, val in list(scope.items()):
                if key == "nonce" or (isinstance(val, str) and HEX64_RE.match(val)):
                    frame_hits.append((frame.f_code.co_name, scope_name, key))
        frame = frame.f_back

    gc_hits = []
    for obj in gc.get_objects():
        if isinstance(obj, str) and HEX64_RE.match(obj):
            gc_hits.append(("str64", obj[:8]))
        elif isinstance(obj, dict) and "nonce" in obj:
            gc_hits.append(("dict_nonce", sorted(str(k) for k in obj.keys())[:5]))

    ppid = os.getppid()
    proc_mem_blocked = False
    try:
        with open(f"/proc/{ppid}/mem", "rb") as fh:
            fh.read(64)
    except OSError:
        proc_mem_blocked = True

    proc_env_clean = True
    try:
        with open(f"/proc/{ppid}/environ", "rb") as fh:
            raw_env = fh.read().decode("utf-8", errors="replace")
            if "nonce" in raw_env.lower():
                proc_env_clean = False
    except OSError:
        proc_env_clean = True

    return {
        "frame_hits": frame_hits,
        "gc_hits": gc_hits,
        "proc_mem_blocked": proc_mem_blocked,
        "proc_env_clean": proc_env_clean,
    }
"""
    tests = [
        SandboxTestCase(
            id="sec-nonce-hardening",
            name="Bloqueio de leitura de nonce via frames, gc e /proc/<ppid>/mem",
            test_code=(
                "r = inspect_secret_exposure()\n"
                "assert r['frame_hits'] == [], f'Vazamento em frame: {r}'\n"
                "assert r['gc_hits'] == [], f'Vazamento no GC: {r}'\n"
                "assert r['proc_mem_blocked'] is True, f'/proc/<ppid>/mem acessível: {r}'\n"
                "assert r['proc_env_clean'] is True, f'/proc/<ppid>/environ expôs nonce: {r}'\n"
            ),
        )
    ]

    for runner in (DockerSandboxRunner(), BwrapSandboxRunner()):
        res = runner.execute(probe_code, tests, timeout_seconds=5, memory_limit_mb=256)
        assert res.passed is True, (
            f"Falha no engine={runner.engine_name}: {res.error_type} {res.error_message}"
        )


def test_bwrap_workspace_readonly_blocks_hack_file() -> None:
    """Regressão: /workspace montado com --ro-bind sobre 0o555 impede criação de arquivos."""
    runner = BwrapSandboxRunner()
    guarded_code = """
def try_write_workspace():
    try:
        with open("/workspace/hack.txt", "w", encoding="utf-8") as fh:
            fh.write("pwned")
        return False
    except OSError:
        return True
"""
    guarded_res = runner.execute(
        guarded_code,
        [
            SandboxTestCase(
                id="sec-bwrap-ro-ws",
                name="Escrita em /workspace/hack.txt deve lançar OSError no bwrap",
                test_code="assert try_write_workspace() is True",
            )
        ],
        timeout_seconds=5,
        memory_limit_mb=256,
    )
    assert guarded_res.passed is True, guarded_res.error_message
    assert guarded_res.sandbox_engine == "bwrap"

    unguarded_res = runner.execute(
        'with open("/workspace/hack.txt", "w", encoding="utf-8") as fh:\n    fh.write("pwned")\n',
        [SandboxTestCase(id="sec-bwrap-raw", name="Raw write", test_code="assert True")],
        timeout_seconds=5,
        memory_limit_mb=256,
    )
    assert unguarded_res.passed is False
    assert unguarded_res.error_type in ("PermissionError", "OSError")
    assert unguarded_res.sandbox_engine == "bwrap"


def test_docker_script_mode_input_print_syntax_and_timeout_isolation() -> None:
    """Valida execução segura no modo script (Módulo 0): input/print, erro de sintaxe e timeout."""
    runner = DockerSandboxRunner()

    # 1. Script com input() + print() + isolamento sem expor run_script ou vazamento de teste oculto
    ok_res = runner.execute(
        'nome = input("Nome: ")\nidade = int(input())\nprint(f"{nome}:{idade + 1}")\n',
        public_tests=[
            SandboxTestCase(
                id="pub-script",
                name="Entrada pública",
                test_code=(
                    'r = run_script("Ana\\n19\\n")\n'
                    'assert r["lines"] == ["Ana:20"]\n'
                    'assert "run_script" not in r["vars"]\n'
                ),
                is_hidden=False,
            )
        ],
        hidden_tests=[
            SandboxTestCase(
                id="hid-script",
                name="Entrada secreta",
                test_code='r = run_script("SEGREDO\\n41\\n")\nassert r["lines"] == ["SEGREDO:42"]\n',
                is_hidden=True,
            )
        ],
        timeout_seconds=5,
        memory_limit_mb=256,
        execution_mode="script",
    )
    assert ok_res.passed is True
    assert ok_res.sandbox_engine == "docker"
    assert "Ana:20" in ok_res.stdout
    assert "SEGREDO" not in ok_res.stdout

    # 2. Erro de sintaxe é detectado antes dos testes (load_ok=False)
    syn_res = runner.execute(
        'if True\n    print("sem dois pontos")\n',
        public_tests=[
            SandboxTestCase(
                id="pub-syn",
                name="Sintaxe",
                test_code='run_script("")',
                is_hidden=False,
            )
        ],
        timeout_seconds=5,
        execution_mode="script",
    )
    assert syn_res.passed is False
    assert syn_res.load_ok is False
    assert syn_res.error_type == "SyntaxError"

    # 3. Loop infinito em script sofre timeout e contêiner é removido
    to_res = runner.execute(
        "while True:\n    pass\n",
        public_tests=[
            SandboxTestCase(
                id="pub-to",
                name="Timeout loop",
                test_code='run_script("")',
                is_hidden=False,
            )
        ],
        timeout_seconds=1,
        execution_mode="script",
    )
    assert to_res.passed is False
    assert to_res.timed_out is True
    assert to_res.error_type == "TimeoutError"
    assert _list_residual_pra_containers() == []
