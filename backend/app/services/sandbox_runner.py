"""Isolated Python code execution runners (Docker primary + Bubblewrap fallback)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
import json
import math
import os
from pathlib import Path
import re
import resource
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any, Mapping, Sequence
import uuid

DEFAULT_SANDBOX_IMAGE = "pra-python-sandbox:latest"
DEFAULT_TIMEOUT_SECONDS = 5
DEFAULT_MEMORY_LIMIT_MB = 256
MAX_OUTPUT_BYTES = 65536
MAX_EXTRA_RO_FILES = 5
MAX_EXTRA_RO_FILE_BYTES = 2 * 1024 * 1024
MAX_EXTRA_RO_TOTAL_BYTES = 5 * 1024 * 1024
EXTRA_RO_FILENAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
HARNESS_CONTAINER_PATH = "/opt/sandbox/runner_harness.py"
DEFAULT_HARNESS_HOST_PATH = (
    Path(__file__).resolve().parents[3] / "sandbox" / "runner_harness.py"
)

THREAD_LIMIT_ENV: dict[str, str] = {
    "OPENBLAS_NUM_THREADS": "1",
    "OMP_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "NUMEXPR_NUM_THREADS": "1",
    "VECLIB_MAXIMUM_THREADS": "1",
    "TORCH_NUM_THREADS": "1",
}


class SandboxError(RuntimeError):
    """Base error raised by sandbox infrastructure failures."""


class SecurityViolationError(SandboxError):
    """Raised or classified when sandbox output fails cryptographic nonce validation."""


@dataclass
class SandboxTestCase:
    """Single public or hidden test case sent to the isolated sandbox harness."""

    id: str
    name: str
    test_code: str
    is_hidden: bool = False
    hint_on_fail: str | None = None

    def model_dump(self) -> dict[str, Any]:
        return asdict(self)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SandboxTestResult:
    """Sanitized result of a single executed test case."""

    id: str
    name: str
    is_hidden: bool = False
    passed: bool = False
    error_type: str | None = None
    message: str | None = None
    hint_on_fail: str | None = None

    def model_dump(self) -> dict[str, Any]:
        return asdict(self)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SandboxExecutionResult:
    """Structured outcome returned by any SandboxRunner implementation."""

    passed: bool
    score: float
    public_passed: int
    public_total: int
    hidden_passed: int
    hidden_total: int
    stdout: str = ""
    stderr: str = ""
    error_type: str | None = None
    error_message: str | None = None
    execution_time_ms: float = 0.0
    timed_out: bool = False
    sandbox_engine: str = "docker"
    test_results: list[SandboxTestResult] = field(default_factory=list)
    load_ok: bool = True

    def model_dump(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "score": self.score,
            "public_passed": self.public_passed,
            "public_total": self.public_total,
            "hidden_passed": self.hidden_passed,
            "hidden_total": self.hidden_total,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "error_type": self.error_type,
            "error_message": self.error_message,
            "execution_time_ms": self.execution_time_ms,
            "timed_out": self.timed_out,
            "sandbox_engine": self.sandbox_engine,
            "test_results": [item.model_dump() for item in self.test_results],
            "load_ok": self.load_ok,
        }

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump()


def _truncate_utf8(text: str, max_bytes: int = MAX_OUTPUT_BYTES) -> str:
    encoded = text.encode("utf-8", errors="replace")
    if len(encoded) <= max_bytes:
        return encoded.decode("utf-8", errors="replace")
    return encoded[:max_bytes].decode("utf-8", errors="ignore")


def _resolve_sandbox_image(image: str | None = None) -> str:
    return (
        image
        or os.getenv("PRA_SANDBOX_IMAGE")
        or os.getenv("SANDBOX_DOCKER_IMAGE")
        or DEFAULT_SANDBOX_IMAGE
    )


def validate_extra_ro_files(
    extra_ro_files: Mapping[str, bytes] | None,
) -> dict[str, bytes]:
    """Validate extra read-only workspace trace filenames and byte budgets."""
    if extra_ro_files is None:
        return {}
    if not isinstance(extra_ro_files, Mapping):
        raise ValueError("extra_ro_files deve ser um mapeamento nome -> bytes.")
    if len(extra_ro_files) == 0:
        return {}
    if len(extra_ro_files) > MAX_EXTRA_RO_FILES:
        raise ValueError(
            f"Máximo de {MAX_EXTRA_RO_FILES} arquivos extras permitidos (recebidos {len(extra_ro_files)})."
        )

    validated: dict[str, bytes] = {}
    total_bytes = 0
    for raw_name, raw_content in extra_ro_files.items():
        if not isinstance(raw_name, str) or not raw_name:
            raise ValueError("Nome de arquivo extra inválido: não pode ser vazio.")
        if ".." in raw_name or "/" in raw_name or "\\" in raw_name or "\x00" in raw_name:
            raise ValueError(
                f"Nome de arquivo extra inválido {raw_name!r}: '..', '/' e '\\\\' são proibidos."
            )
        if not EXTRA_RO_FILENAME_RE.fullmatch(raw_name):
            raise ValueError(
                f"Nome de arquivo extra inválido {raw_name!r}: deve corresponder a ^[A-Za-z0-9][A-Za-z0-9._-]{{0,63}}$."
            )
        if not isinstance(raw_content, (bytes, bytearray)):
            raise ValueError(
                f"Conteúdo do arquivo extra {raw_name!r} deve ser bytes."
            )
        content_bytes = bytes(raw_content)
        if len(content_bytes) > MAX_EXTRA_RO_FILE_BYTES:
            raise ValueError(
                f"Arquivo extra {raw_name!r} excede o limite de 2 MiB ({len(content_bytes)} bytes)."
            )
        total_bytes += len(content_bytes)
        if total_bytes > MAX_EXTRA_RO_TOTAL_BYTES:
            raise ValueError(
                f"Tamanho total dos arquivos extras excede o limite de 5 MiB ({total_bytes} bytes)."
            )
        validated[raw_name] = content_bytes
    return validated


def _normalize_test_cases(
    tests: Sequence[SandboxTestCase | Mapping[str, Any]] | None = None,
    *,
    public_tests: Sequence[SandboxTestCase | Mapping[str, Any]] | None = None,
    hidden_tests: Sequence[SandboxTestCase | Mapping[str, Any]] | None = None,
) -> list[SandboxTestCase]:
    normalized: list[SandboxTestCase] = []

    def _coerce(
        item: SandboxTestCase | Mapping[str, Any], default_hidden: bool, idx: int
    ) -> SandboxTestCase:
        if isinstance(item, SandboxTestCase):
            return item
        return SandboxTestCase(
            id=str(item.get("id") or f"test-{idx + 1}"),
            name=str(item.get("name") or f"Test {idx + 1}"),
            test_code=str(item.get("test_code") or ""),
            is_hidden=bool(item.get("is_hidden", default_hidden)),
            hint_on_fail=item.get("hint_on_fail"),
        )

    if tests is not None:
        for idx, item in enumerate(tests):
            normalized.append(_coerce(item, False, idx))
    if public_tests:
        for idx, item in enumerate(public_tests):
            coerced = _coerce(item, False, idx)
            coerced.is_hidden = False
            normalized.append(coerced)
    if hidden_tests:
        for idx, item in enumerate(hidden_tests):
            coerced = _coerce(item, True, idx)
            coerced.is_hidden = True
            normalized.append(coerced)
    return normalized


class SandboxRunner(ABC):
    """Abstract base protocol for isolated student Python code execution."""

    engine_name: str = "docker"

    @abstractmethod
    def execute(
        self,
        code: str,
        tests: Sequence[SandboxTestCase | Mapping[str, Any]] | None = None,
        timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
        memory_limit_mb: int = DEFAULT_MEMORY_LIMIT_MB,
        *,
        public_tests: Sequence[SandboxTestCase | Mapping[str, Any]] | None = None,
        hidden_tests: Sequence[SandboxTestCase | Mapping[str, Any]] | None = None,
        extra_ro_files: Mapping[str, bytes] | None = None,
        execution_mode: str = "module",
    ) -> SandboxExecutionResult:
        """Execute student code against tests inside an isolated sandbox."""

    @staticmethod
    def _prepare_temp_solution(
        code: str, prefix: str, *, dir_mode: int = 0o755
    ) -> tuple[Path, Path]:
        tmp_dir = Path(tempfile.mkdtemp(prefix=prefix))
        solution_path = tmp_dir / "solution.py"
        solution_path.write_text(code, encoding="utf-8")
        os.chmod(solution_path, 0o444)
        os.chmod(tmp_dir, dir_mode)
        return tmp_dir, solution_path

    @staticmethod
    def _prepare_extra_ro_traces(
        tmp_dir: Path,
        extra_ro_files: Mapping[str, bytes] | None,
    ) -> Path | None:
        validated = validate_extra_ro_files(extra_ro_files)
        if not validated:
            return None
        traces_dir = tmp_dir / "traces"
        traces_dir.mkdir(mode=0o755, exist_ok=False)
        os.chmod(traces_dir, 0o755)
        for filename, content_bytes in validated.items():
            target_path = traces_dir / filename
            target_path.write_bytes(content_bytes)
            os.chmod(target_path, 0o444)
        os.chmod(traces_dir, 0o555)
        return traces_dir

    @staticmethod
    def _cleanup_temp_workspace(
        tmp_dir: Path | None,
        traces_dir: Path | None = None,
    ) -> None:
        if tmp_dir is None:
            return
        try:
            os.chmod(tmp_dir, 0o700)
        except OSError:
            pass
        candidate_traces = traces_dir if traces_dir is not None else (tmp_dir / "traces")
        if candidate_traces.exists():
            try:
                os.chmod(candidate_traces, 0o700)
            except OSError:
                pass
        shutil.rmtree(tmp_dir, ignore_errors=True)

    @staticmethod
    def _build_failed_test_results(
        tests: list[SandboxTestCase],
        error_type: str,
        public_message: str,
        hidden_message: str,
    ) -> list[SandboxTestResult]:
        return [
            SandboxTestResult(
                id=t.id,
                name=t.name,
                is_hidden=t.is_hidden,
                passed=False,
                error_type=error_type,
                message=hidden_message if t.is_hidden else public_message,
                hint_on_fail=t.hint_on_fail,
            )
            for t in tests
        ]

    @classmethod
    def _parse_harness_output(
        cls,
        *,
        stdout_bytes: bytes,
        stderr_bytes: bytes,
        returncode: int | None,
        timed_out: bool,
        nonce: str,
        tests: list[SandboxTestCase],
        elapsed_ms: float,
        engine_name: str,
        timeout_seconds: int,
    ) -> SandboxExecutionResult:
        stdout_text = stdout_bytes.decode("utf-8", errors="replace")
        stderr_text = stderr_bytes.decode("utf-8", errors="replace")
        stderr_clipped = _truncate_utf8(stderr_text, MAX_OUTPUT_BYTES)

        public_total = sum(1 for t in tests if not t.is_hidden)
        hidden_total = sum(1 for t in tests if t.is_hidden)

        if timed_out:
            msg = f"Tempo limite de execução ({timeout_seconds}s) excedido."
            return SandboxExecutionResult(
                passed=False,
                score=0.0,
                public_passed=0,
                public_total=public_total,
                hidden_passed=0,
                hidden_total=hidden_total,
                stdout=_truncate_utf8(stdout_text, MAX_OUTPUT_BYTES),
                stderr=stderr_clipped,
                error_type="TimeoutError",
                error_message=msg,
                execution_time_ms=elapsed_ms,
                timed_out=True,
                sandbox_engine=engine_name,
                test_results=cls._build_failed_test_results(
                    tests, "TimeoutError", msg, "Tempo limite de execução excedido."
                ),
                load_ok=False,
            )

        begin_tag = f"__PRA_RESULT_{nonce}__"
        end_tag = f"__PRA_END_{nonce}__"
        begin_count = stdout_text.count(begin_tag)
        end_count = stdout_text.count(end_tag)

        pattern = re.compile(
            rf"{re.escape(begin_tag)}\n(.*?)\n{re.escape(end_tag)}",
            re.DOTALL,
        )
        matches = pattern.findall(stdout_text)

        if begin_count != 1 or end_count != 1 or len(matches) != 1:
            if begin_count > 1 or end_count > 1 or len(matches) > 1:
                err_type = "SecurityViolationError"
                err_msg = (
                    "Violação de protocolo: múltiplos blocos de resultado para o nonce."
                )
                is_timeout = False
            elif returncode == 137:
                err_type = "MemoryError"
                err_msg = (
                    "Execução encerrada por excesso de memória (OOM / SIGKILL 137)."
                )
                is_timeout = False
            elif returncode in (142, 152):
                err_type = "TimeoutError"
                err_msg = (
                    f"Tempo limite de CPU/execução ({timeout_seconds}s) excedido."
                )
                is_timeout = True
            elif "MemoryError" in stderr_text:
                err_type = "MemoryError"
                err_msg = "Limite de memória excedido durante a execução."
                is_timeout = False
            else:
                err_type = "SecurityViolationError"
                err_msg = (
                    "Saída autenticada pelo nonce ausente ou inválida"
                    + (f" (código de saída {returncode})." if returncode is not None else ".")
                )
                is_timeout = False

            return SandboxExecutionResult(
                passed=False,
                score=0.0,
                public_passed=0,
                public_total=public_total,
                hidden_passed=0,
                hidden_total=hidden_total,
                stdout=_truncate_utf8(stdout_text, MAX_OUTPUT_BYTES),
                stderr=stderr_clipped,
                error_type=err_type,
                error_message=err_msg,
                execution_time_ms=elapsed_ms,
                timed_out=is_timeout,
                sandbox_engine=engine_name,
                test_results=cls._build_failed_test_results(
                    tests, err_type, err_msg, f"Falha de execução ({err_type})."
                ),
                load_ok=False,
            )

        outside_payload = pattern.sub("", stdout_text)
        if "__PRA_RESULT_" in outside_payload or "__PRA_END_" in outside_payload:
            err_msg = "Tentativa de spoofing de marcador detectada fora do payload autenticado."
            return SandboxExecutionResult(
                passed=False,
                score=0.0,
                public_passed=0,
                public_total=public_total,
                hidden_passed=0,
                hidden_total=hidden_total,
                stdout="",
                stderr=stderr_clipped,
                error_type="SecurityViolationError",
                error_message=err_msg,
                execution_time_ms=elapsed_ms,
                timed_out=False,
                sandbox_engine=engine_name,
                test_results=cls._build_failed_test_results(
                    tests,
                    "SecurityViolationError",
                    err_msg,
                    "Violação de integridade detectada.",
                ),
                load_ok=False,
            )

        try:
            parsed = json.loads(matches[0])
        except json.JSONDecodeError as exc:
            err_msg = f"Payload JSON autenticado corrompido: {exc}"
            return SandboxExecutionResult(
                passed=False,
                score=0.0,
                public_passed=0,
                public_total=public_total,
                hidden_passed=0,
                hidden_total=hidden_total,
                stdout="",
                stderr=stderr_clipped,
                error_type="SecurityViolationError",
                error_message=err_msg,
                execution_time_ms=elapsed_ms,
                timed_out=False,
                sandbox_engine=engine_name,
                test_results=cls._build_failed_test_results(
                    tests,
                    "SecurityViolationError",
                    err_msg,
                    "Violação de integridade detectada.",
                ),
                load_ok=False,
            )

        if not isinstance(parsed, dict):
            err_msg = "Formato inválido no payload JSON do harness."
            return SandboxExecutionResult(
                passed=False,
                score=0.0,
                public_passed=0,
                public_total=public_total,
                hidden_passed=0,
                hidden_total=hidden_total,
                stdout="",
                stderr=stderr_clipped,
                error_type="SecurityViolationError",
                error_message=err_msg,
                execution_time_ms=elapsed_ms,
                timed_out=False,
                sandbox_engine=engine_name,
                test_results=cls._build_failed_test_results(
                    tests,
                    "SecurityViolationError",
                    err_msg,
                    "Violação de integridade detectada.",
                ),
                load_ok=False,
            )

        raw_results = parsed.get("test_results") or []
        test_results: list[SandboxTestResult] = []
        calc_public_passed = 0
        calc_public_total = 0
        calc_hidden_passed = 0
        calc_hidden_total = 0

        for item in raw_results:
            is_hidden = bool(item.get("is_hidden", False))
            item_passed = bool(item.get("passed", False))
            if is_hidden:
                calc_hidden_total += 1
                if item_passed:
                    calc_hidden_passed += 1
            else:
                calc_public_total += 1
                if item_passed:
                    calc_public_passed += 1

            test_results.append(
                SandboxTestResult(
                    id=str(item.get("id") or ""),
                    name=str(item.get("name") or ""),
                    is_hidden=is_hidden,
                    passed=item_passed,
                    error_type=item.get("error_type"),
                    message=item.get("message"),
                    hint_on_fail=None if item_passed else item.get("hint_on_fail"),
                )
            )

        if not raw_results and tests:
            calc_public_total = public_total
            calc_hidden_total = hidden_total

        load_ok = bool(parsed.get("load_ok", True))
        harness_timed_out = bool(parsed.get("timed_out", False))
        overall_passed = bool(
            load_ok
            and not harness_timed_out
            and calc_public_passed == calc_public_total
            and calc_hidden_passed == calc_hidden_total
            and len(test_results) == len(tests)
        )
        total_count = calc_public_total + calc_hidden_total
        score = (calc_public_passed + calc_hidden_passed) / max(1, total_count)

        harness_stdout = _truncate_utf8(str(parsed.get("stdout") or ""), MAX_OUTPUT_BYTES)
        harness_stderr = str(parsed.get("stderr") or "")
        if stderr_clipped and stderr_clipped not in harness_stderr:
            combined_stderr = (
                f"{harness_stderr}\n{stderr_clipped}".strip()
                if harness_stderr
                else stderr_clipped
            )
        else:
            combined_stderr = harness_stderr
        combined_stderr = _truncate_utf8(combined_stderr, MAX_OUTPUT_BYTES)

        exec_ms = float(parsed.get("execution_time_ms") or elapsed_ms)

        return SandboxExecutionResult(
            passed=overall_passed,
            score=score,
            public_passed=calc_public_passed,
            public_total=calc_public_total,
            hidden_passed=calc_hidden_passed,
            hidden_total=calc_hidden_total,
            stdout=harness_stdout,
            stderr=combined_stderr,
            error_type=parsed.get("error_type"),
            error_message=parsed.get("error_message"),
            execution_time_ms=round(exec_ms, 3),
            timed_out=harness_timed_out,
            sandbox_engine=engine_name,
            test_results=test_results,
            load_ok=load_ok,
        )


class DockerSandboxRunner(SandboxRunner):
    """Primary sandbox runner using ephemeral non-root Docker containers."""

    engine_name = "docker"

    def __init__(self, image: str | None = None) -> None:
        self.image = _resolve_sandbox_image(image)

    def build_command(
        self,
        *,
        container_name: str,
        solution_path: Path,
        timeout_seconds: int,
        memory_limit_mb: int,
        traces_dir: Path | None = None,
        extra_ro_files: Mapping[str, bytes] | None = None,
    ) -> list[str]:
        validated_files = validate_extra_ro_files(extra_ro_files)
        effective_traces_dir = traces_dir
        if effective_traces_dir is None and validated_files:
            effective_traces_dir = solution_path.parent / "traces"

        # Keep kernel CPU ulimit slightly above host timeout (timeout + 4s) so SIGALRM
        # or host TimeoutExpired classifies timeouts cleanly instead of raw SIGKILL 137.
        cpu_limit = max(2, int(math.ceil(timeout_seconds)) + 5)
        cmd = [
            "docker",
            "run",
            "--rm",
            "-i",
            "--name",
            container_name,
            "--network",
            "none",
            "--read-only",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges:true",
            "--user",
            "10001:10001",
            "--cpus",
            "1.0",
            "--memory",
            f"{memory_limit_mb}m",
            "--memory-swap",
            f"{memory_limit_mb}m",
            "--pids-limit",
            "64",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=64m",
            "--ulimit",
            f"cpu={cpu_limit}:{cpu_limit}",
            "--ulimit",
            "fsize=10485760",
            "--ulimit",
            "nofile=64:64",
            "-e",
            "PYTHONDONTWRITEBYTECODE=1",
            "-e",
            "PYTHONNOUSERSITE=1",
            "-e",
            "HOME=/tmp",
            "-e",
            "OPENBLAS_NUM_THREADS=1",
            "-e",
            "OMP_NUM_THREADS=1",
            "-e",
            "MKL_NUM_THREADS=1",
            "-e",
            "NUMEXPR_NUM_THREADS=1",
            "-e",
            "VECLIB_MAXIMUM_THREADS=1",
            "-e",
            "TORCH_NUM_THREADS=1",
            "-v",
            f"{solution_path}:/workspace/solution.py:ro",
        ]
        if effective_traces_dir is not None:
            cmd.extend(["-v", f"{effective_traces_dir}:/workspace/traces:ro"])
        cmd.extend(
            [
                self.image,
                "python3",
                "-B",
                HARNESS_CONTAINER_PATH,
            ]
        )
        return cmd

    def execute(
        self,
        code: str,
        tests: Sequence[SandboxTestCase | Mapping[str, Any]] | None = None,
        timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
        memory_limit_mb: int = DEFAULT_MEMORY_LIMIT_MB,
        *,
        public_tests: Sequence[SandboxTestCase | Mapping[str, Any]] | None = None,
        hidden_tests: Sequence[SandboxTestCase | Mapping[str, Any]] | None = None,
        extra_ro_files: Mapping[str, bytes] | None = None,
        execution_mode: str = "module",
    ) -> SandboxExecutionResult:
        validated_files = validate_extra_ro_files(extra_ro_files)
        normalized_tests = _normalize_test_cases(
            tests, public_tests=public_tests, hidden_tests=hidden_tests
        )
        timeout_val = max(1, int(timeout_seconds))
        memory_val = max(64, int(memory_limit_mb))
        mode = execution_mode if execution_mode in ("module", "script") else "module"

        nonce = secrets.token_hex(32)
        container_name = f"pra-run-{uuid.uuid4().hex[:12]}"
        payload_bytes = json.dumps(
            {
                "nonce": nonce,
                "tests": [t.to_dict() for t in normalized_tests],
                "timeout_seconds": timeout_val,
                "execution_mode": mode,
            }
        ).encode("utf-8")

        tmp_dir: Path | None = None
        traces_dir: Path | None = None
        proc: subprocess.Popen[bytes] | None = None
        stdout_bytes = b""
        stderr_bytes = b""
        timed_out = False
        needs_container_cleanup = True
        started = time.monotonic()

        try:
            tmp_dir, solution_path = self._prepare_temp_solution(code, "pra-docker-")
            traces_dir = self._prepare_extra_ro_traces(tmp_dir, validated_files)
            cmd = self.build_command(
                container_name=container_name,
                solution_path=solution_path,
                timeout_seconds=timeout_val,
                memory_limit_mb=memory_val,
                traces_dir=traces_dir,
                extra_ro_files=validated_files,
            )
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            try:
                stdout_bytes, stderr_bytes = proc.communicate(
                    input=payload_bytes,
                    timeout=timeout_val + 4,
                )
                if proc.returncode == 0:
                    needs_container_cleanup = False
            except subprocess.TimeoutExpired:
                timed_out = True
                proc.kill()
                try:
                    stdout_bytes, stderr_bytes = proc.communicate(timeout=2)
                except Exception:
                    stdout_bytes, stderr_bytes = b"", b""
        finally:
            if proc is not None and proc.poll() is None:
                try:
                    proc.kill()
                    proc.wait(timeout=2)
                except Exception:
                    pass
            if needs_container_cleanup:
                try:
                    subprocess.run(
                        ["docker", "rm", "-f", container_name],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=10,
                        check=False,
                    )
                except Exception:
                    pass
            self._cleanup_temp_workspace(tmp_dir, traces_dir)

        elapsed_ms = round((time.monotonic() - started) * 1000.0, 3)
        returncode = proc.returncode if proc is not None else None
        return self._parse_harness_output(
            stdout_bytes=stdout_bytes,
            stderr_bytes=stderr_bytes,
            returncode=returncode,
            timed_out=timed_out,
            nonce=nonce,
            tests=normalized_tests,
            elapsed_ms=elapsed_ms,
            engine_name=self.engine_name,
            timeout_seconds=timeout_val,
        )


class BwrapSandboxRunner(SandboxRunner):
    """Fallback sandbox runner using Linux Bubblewrap namespaces and rlimits."""

    engine_name = "bwrap"

    def __init__(
        self,
        bwrap_path: str | None = None,
        harness_path: Path | str | None = None,
        python_executable: str | None = None,
    ) -> None:
        resolved_bwrap = bwrap_path or _find_bwrap_path()
        if not resolved_bwrap:
            raise SandboxError("Bubblewrap (bwrap) binary not found on system.")
        self.bwrap_path = resolved_bwrap
        env_harness = os.getenv("PRA_HARNESS_PATH")
        self.harness_path = Path(
            harness_path or env_harness or DEFAULT_HARNESS_HOST_PATH
        ).resolve()
        if not self.harness_path.is_file():
            raise SandboxError(f"Sandbox harness not found at {self.harness_path}.")
        self.python_executable = os.path.abspath(python_executable or sys.executable)

    def _collect_python_roots(self) -> list[str]:
        """Collect non-/usr Python environment roots and symlink hop targets for bwrap."""
        candidates: set[str] = set()
        for prefix in (
            sys.prefix,
            os.path.realpath(sys.prefix),
            sys.base_prefix,
            os.path.realpath(sys.base_prefix),
        ):
            if prefix:
                candidates.add(os.path.normpath(prefix))

        cur = self.python_executable
        for _ in range(12):
            parent = os.path.dirname(cur)
            if os.path.basename(parent) == "bin":
                candidates.add(os.path.normpath(os.path.dirname(parent)))
            else:
                candidates.add(os.path.normpath(parent))
            if not os.path.islink(cur):
                break
            target = os.readlink(cur)
            cur = (
                os.path.normpath(target)
                if os.path.isabs(target)
                else os.path.normpath(os.path.join(parent, target))
            )

        selected: list[str] = []
        for path in sorted(candidates, key=lambda p: (len(Path(p).parts), p)):
            if path in ("", "/", "/usr") or path.startswith("/usr/"):
                continue
            if not os.path.exists(path):
                continue
            if any(path == root or path.startswith(root + os.sep) for root in selected):
                continue
            selected.append(path)
        return selected

    def build_command(
        self,
        solution_path: Path,
        traces_dir: Path | None = None,
        extra_ro_files: Mapping[str, bytes] | None = None,
    ) -> list[str]:
        validated_files = validate_extra_ro_files(extra_ro_files)
        effective_traces_dir = traces_dir
        if effective_traces_dir is None and validated_files:
            effective_traces_dir = solution_path.parent / "traces"

        cmd: list[str] = [
            self.bwrap_path,
            "--unshare-all",
            "--unshare-net",
            "--uid",
            "10001",
            "--gid",
            "10001",
            "--cap-drop",
            "ALL",
            "--die-with-parent",
            "--new-session",
            "--clearenv",
        ]

        path_parts = ["/usr/local/bin", "/usr/bin", "/bin"]
        if sys.prefix and sys.prefix != "/usr":
            path_parts.insert(0, os.path.join(sys.prefix, "bin"))

        env_vars = {
            "PATH": ":".join(path_parts),
            "HOME": "/tmp",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONNOUSERSITE": "1",
            **THREAD_LIMIT_ENV,
        }
        for key, value in env_vars.items():
            cmd.extend(["--setenv", key, value])

        bound_dests: set[str] = set()

        def _ro_bind(path: str) -> None:
            if path and os.path.exists(path) and path not in bound_dests:
                cmd.extend(["--ro-bind", path, path])
                bound_dests.add(path)

        _ro_bind("/usr")
        for sys_path in ("/bin", "/sbin", "/lib", "/lib64"):
            if os.path.islink(sys_path):
                cmd.extend(["--symlink", os.readlink(sys_path), sys_path])
            elif os.path.isdir(sys_path):
                _ro_bind(sys_path)

        for etc_path in (
            "/etc/ld.so.cache",
            "/etc/ld.so.conf",
            "/etc/ld.so.conf.d",
            "/etc/alternatives",
        ):
            _ro_bind(etc_path)

        for py_root in self._collect_python_roots():
            _ro_bind(py_root)

        cmd.extend(
            [
                "--proc",
                "/proc",
                "--dev",
                "/dev",
                "--tmpfs",
                "/tmp",
                "--dir",
                "/opt/sandbox",
                "--ro-bind",
                str(self.harness_path),
                HARNESS_CONTAINER_PATH,
                "--ro-bind",
                str(solution_path.parent),
                "/workspace",
            ]
        )
        if effective_traces_dir is not None:
            cmd.extend(["--ro-bind", str(effective_traces_dir), "/workspace/traces"])
        cmd.extend(
            [
                "--chdir",
                "/workspace",
                self.python_executable,
                "-B",
                HARNESS_CONTAINER_PATH,
            ]
        )
        return cmd

    @staticmethod
    def _make_preexec_rlimit(timeout_seconds: int, memory_limit_mb: int) -> Any:
        cpu_limit = max(2, int(math.ceil(timeout_seconds)) + 5)
        fsize_bytes = 10485760
        data_bytes = max(64, int(memory_limit_mb)) * 1024 * 1024

        def _apply_limits() -> None:
            resource.setrlimit(resource.RLIMIT_CPU, (cpu_limit, cpu_limit))
            resource.setrlimit(resource.RLIMIT_FSIZE, (fsize_bytes, fsize_bytes))
            resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
            try:
                resource.setrlimit(resource.RLIMIT_DATA, (data_bytes, data_bytes))
            except (ValueError, OSError):
                pass

        return _apply_limits

    def execute(
        self,
        code: str,
        tests: Sequence[SandboxTestCase | Mapping[str, Any]] | None = None,
        timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
        memory_limit_mb: int = DEFAULT_MEMORY_LIMIT_MB,
        *,
        public_tests: Sequence[SandboxTestCase | Mapping[str, Any]] | None = None,
        hidden_tests: Sequence[SandboxTestCase | Mapping[str, Any]] | None = None,
        extra_ro_files: Mapping[str, bytes] | None = None,
        execution_mode: str = "module",
    ) -> SandboxExecutionResult:
        validated_files = validate_extra_ro_files(extra_ro_files)
        normalized_tests = _normalize_test_cases(
            tests, public_tests=public_tests, hidden_tests=hidden_tests
        )
        timeout_val = max(1, int(timeout_seconds))
        memory_val = max(64, int(memory_limit_mb))
        mode = execution_mode if execution_mode in ("module", "script") else "module"

        nonce = secrets.token_hex(32)
        payload_bytes = json.dumps(
            {
                "nonce": nonce,
                "tests": [t.to_dict() for t in normalized_tests],
                "timeout_seconds": timeout_val,
                "execution_mode": mode,
            }
        ).encode("utf-8")

        tmp_dir: Path | None = None
        traces_dir: Path | None = None
        proc: subprocess.Popen[bytes] | None = None
        stdout_bytes = b""
        stderr_bytes = b""
        timed_out = False
        started = time.monotonic()

        try:
            tmp_dir, solution_path = self._prepare_temp_solution(
                code, "pra-bwrap-", dir_mode=0o755
            )
            traces_dir = self._prepare_extra_ro_traces(tmp_dir, validated_files)
            os.chmod(tmp_dir, 0o555)
            cmd = self.build_command(
                solution_path,
                traces_dir=traces_dir,
                extra_ro_files=validated_files,
            )
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                preexec_fn=self._make_preexec_rlimit(timeout_val, memory_val),
            )
            try:
                stdout_bytes, stderr_bytes = proc.communicate(
                    input=payload_bytes,
                    timeout=timeout_val + 4,
                )
            except subprocess.TimeoutExpired:
                timed_out = True
                proc.kill()
                try:
                    stdout_bytes, stderr_bytes = proc.communicate(timeout=2)
                except Exception:
                    stdout_bytes, stderr_bytes = b"", b""
        finally:
            if proc is not None and proc.poll() is None:
                try:
                    proc.kill()
                    proc.wait(timeout=2)
                except Exception:
                    pass
            self._cleanup_temp_workspace(tmp_dir, traces_dir)

        elapsed_ms = round((time.monotonic() - started) * 1000.0, 3)
        returncode = proc.returncode if proc is not None else None
        return self._parse_harness_output(
            stdout_bytes=stdout_bytes,
            stderr_bytes=stderr_bytes,
            returncode=returncode,
            timed_out=timed_out,
            nonce=nonce,
            tests=normalized_tests,
            elapsed_ms=elapsed_ms,
            engine_name=self.engine_name,
            timeout_seconds=timeout_val,
        )


def _is_docker_daemon_available() -> bool:
    if shutil.which("docker") is None:
        return False
    try:
        res = subprocess.run(
            ["docker", "info"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
            check=False,
        )
        return res.returncode == 0
    except Exception:
        return False


def _is_docker_image_available(image: str) -> bool:
    if shutil.which("docker") is None:
        return False
    try:
        res = subprocess.run(
            ["docker", "image", "inspect", image],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
            check=False,
        )
        return res.returncode == 0
    except Exception:
        return False


def _find_bwrap_path() -> str | None:
    found = shutil.which("bwrap")
    if found and os.access(found, os.X_OK):
        return found
    default_path = "/usr/bin/bwrap"
    if os.path.isfile(default_path) and os.access(default_path, os.X_OK):
        return default_path
    return None


def check_sandbox_health(image: str | None = None) -> dict[str, Any]:
    """Inspect availability of Docker daemon, sandbox image, and bwrap fallback."""
    resolved_image = _resolve_sandbox_image(image)
    docker_daemon = _is_docker_daemon_available()
    image_available = (
        _is_docker_image_available(resolved_image) if docker_daemon else False
    )
    docker_ready = docker_daemon and image_available
    bwrap_path = _find_bwrap_path()
    bwrap_available = bwrap_path is not None

    backend_pref = os.getenv("PRA_SANDBOX_BACKEND", "auto").strip().lower() or "auto"
    if backend_pref == "bwrap":
        active_engine = "bwrap" if bwrap_available else "unavailable"
    elif backend_pref == "docker":
        active_engine = "docker" if docker_ready else "unavailable"
    else:
        if docker_ready:
            active_engine = "docker"
        elif bwrap_available:
            active_engine = "bwrap"
        else:
            active_engine = "unavailable"

    return {
        "active_engine": active_engine,
        "docker_available": docker_ready,
        "docker_daemon_available": docker_daemon,
        "image_available": image_available,
        "bwrap_available": bwrap_available,
        "bwrap_path": bwrap_path,
        "image": resolved_image,
        "backend_preference": backend_pref,
        "healthy": active_engine in ("docker", "bwrap"),
    }


def get_sandbox_runner(
    backend: str | None = None,
    image: str | None = None,
) -> SandboxRunner:
    """Return configured SandboxRunner (Docker primary or bwrap fallback)."""
    pref = (backend or os.getenv("PRA_SANDBOX_BACKEND") or "auto").strip().lower()
    resolved_image = _resolve_sandbox_image(image)

    if pref == "docker":
        return DockerSandboxRunner(image=resolved_image)
    if pref == "bwrap":
        return BwrapSandboxRunner()
    if pref != "auto":
        raise ValueError(
            f"Unsupported sandbox backend '{pref}'. Expected 'auto', 'docker', or 'bwrap'."
        )

    if _is_docker_daemon_available() and _is_docker_image_available(resolved_image):
        return DockerSandboxRunner(image=resolved_image)

    if _find_bwrap_path() is not None:
        return BwrapSandboxRunner()

    raise SandboxError(
        f"Neither Docker image '{resolved_image}' nor bwrap fallback is available."
    )
