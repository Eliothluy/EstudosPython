"""Isolated execution harness executed inside the Python Research Academy sandbox."""

from __future__ import annotations

import builtins
import io
import json
import os
import selectors
import signal
import subprocess
import sys
import time
import traceback
import types
from typing import Any

MAX_OUTPUT_BYTES = 65536
MAX_RESULT_BYTES = 1024 * 1024
MAX_TRACEBACK_CHARS = 4096
SOLUTION_PATH = "/workspace/solution.py"


class _SandboxTimeoutError(BaseException):
    """Raised when execution exceeds timeout_seconds via SIGALRM."""


class _BoundedTextBuffer(io.TextIOBase):
    """In-memory text stream bounded to a maximum UTF-8 byte budget."""

    def __init__(self, max_bytes: int = MAX_OUTPUT_BYTES) -> None:
        super().__init__()
        self._max_bytes = max_bytes
        self._byte_count = 0
        self._chunks: list[str] = []
        self.truncated = False

    @property
    def encoding(self) -> str:
        return "utf-8"

    @property
    def errors(self) -> str:
        return "replace"

    def writable(self) -> bool:
        return True

    def readable(self) -> bool:
        return False

    def seekable(self) -> bool:
        return False

    def isatty(self) -> bool:
        return False

    def flush(self) -> None:
        return None

    def write(self, s: str) -> int:
        if not isinstance(s, str):
            raise TypeError(f"write() argument must be str, not {type(s).__name__}")
        if not s:
            return 0
        if self._byte_count < self._max_bytes:
            raw = s.encode("utf-8", errors="replace")
            remaining = self._max_bytes - self._byte_count
            if len(raw) <= remaining:
                self._chunks.append(raw.decode("utf-8", errors="replace"))
                self._byte_count += len(raw)
            else:
                clipped = raw[:remaining].decode("utf-8", errors="ignore")
                self._chunks.append(clipped)
                self._byte_count = self._max_bytes
                self.truncated = True
        else:
            self.truncated = True
        return len(s)

    def writelines(self, lines: Any) -> None:
        for line in lines:
            self.write(line)

    def getvalue(self) -> str:
        return "".join(self._chunks)


def _safe_utf8(text: str) -> str:
    return text.encode("utf-8", errors="replace").decode("utf-8")


def _truncate_utf8_text(text: str, max_bytes: int = MAX_OUTPUT_BYTES) -> str:
    encoded = text.encode("utf-8", errors="replace")
    if len(encoded) <= max_bytes:
        return encoded.decode("utf-8", errors="replace")
    return encoded[:max_bytes].decode("utf-8", errors="ignore")


def _decode_bounded_bytes(data: bytes, max_bytes: int = MAX_OUTPUT_BYTES) -> str:
    if not data:
        return ""
    return _truncate_utf8_text(data.decode("utf-8", errors="replace"), max_bytes)


def _harden_parent_process() -> None:
    """Mark trusted parent non-dumpable so worker cannot read /proc/<ppid>/mem."""
    try:
        import ctypes

        libc = ctypes.CDLL(None)
        prctl = getattr(libc, "prctl", None)
        if prctl is not None:
            prctl(
                ctypes.c_int(4),  # PR_SET_DUMPABLE
                ctypes.c_ulong(0),
                ctypes.c_ulong(0),
                ctypes.c_ulong(0),
                ctypes.c_ulong(0),
            )
    except Exception:
        pass


def _format_sanitized_traceback(exc: BaseException, harness_file: str) -> str:
    """Format exception traceback stripping internal runner_harness frames."""
    if isinstance(exc, SyntaxError):
        lines = traceback.format_exception_only(type(exc), exc)
        return _safe_utf8("".join(lines).strip())[:MAX_TRACEBACK_CHARS]

    harness_abs = os.path.abspath(harness_file)
    tb_entries = traceback.extract_tb(exc.__traceback__)
    filtered = [
        frame for frame in tb_entries if os.path.abspath(frame.filename) != harness_abs
    ]
    parts: list[str] = []
    if filtered:
        parts.append("Traceback (most recent call last):\n")
        parts.extend(traceback.format_list(filtered))
    parts.extend(traceback.format_exception_only(type(exc), exc))
    return _safe_utf8("".join(parts).strip())[:MAX_TRACEBACK_CHARS]


def _hidden_failure_message(error_type: str) -> str:
    """Return a non-leaking summary message for hidden test failures."""
    if error_type == "TimeoutError":
        return "Tempo limite de execução excedido no teste oculto."
    if error_type == "AssertionError":
        return "Falha na verificação do teste oculto."
    return f"Erro durante execução do teste oculto ({error_type})."


def _normalize_tests(payload: dict[str, Any]) -> list[dict[str, Any]]:
    raw_tests = payload.get("tests")
    normalized: list[dict[str, Any]] = []
    if isinstance(raw_tests, list) and raw_tests:
        for idx, item in enumerate(raw_tests):
            normalized.append(
                {
                    "id": str(item.get("id") or f"test-{idx + 1}"),
                    "name": str(item.get("name") or f"Test {idx + 1}"),
                    "test_code": str(item.get("test_code") or ""),
                    "is_hidden": bool(item.get("is_hidden", False)),
                    "hint_on_fail": item.get("hint_on_fail"),
                }
            )
        return normalized

    for idx, item in enumerate(payload.get("public_tests") or []):
        normalized.append(
            {
                "id": str(item.get("id") or f"pub-{idx + 1}"),
                "name": str(item.get("name") or f"Public Test {idx + 1}"),
                "test_code": str(item.get("test_code") or ""),
                "is_hidden": False,
                "hint_on_fail": item.get("hint_on_fail"),
            }
        )
    for idx, item in enumerate(payload.get("hidden_tests") or []):
        normalized.append(
            {
                "id": str(item.get("id") or f"hid-{idx + 1}"),
                "name": str(item.get("name") or f"Hidden Test {idx + 1}"),
                "test_code": str(item.get("test_code") or ""),
                "is_hidden": True,
                "hint_on_fail": item.get("hint_on_fail"),
            }
        )
    return normalized


def _alarm_handler(_signum: int, _frame: Any) -> None:
    raise _SandboxTimeoutError("Execution timed out")


def _make_run_script(
    *,
    compiled_sol: Any,
    solution_file: str,
    is_hidden: bool,
    mirror_state: dict[str, bool],
    outer_stdout: _BoundedTextBuffer | None,
    outer_stderr: _BoundedTextBuffer | None,
) -> Any:
    """Create an isolated run_script(stdin_text='') helper for beginner script exercises."""

    def run_script(stdin_text: str = "") -> dict[str, Any]:
        stdin_stream = io.StringIO("" if stdin_text is None else str(stdin_text))
        cap_out = _BoundedTextBuffer(MAX_OUTPUT_BYTES)
        cap_err = _BoundedTextBuffer(MAX_OUTPUT_BYTES)
        prev_input = builtins.input
        prev_stdout = sys.stdout
        prev_stderr = sys.stderr

        def _mock_input(prompt: Any = "") -> str:
            _ = prompt
            line = stdin_stream.readline()
            if line == "":
                raise EOFError(
                    "EOF ao ler entrada com input(): verifique quantas vezes input() está sendo chamado."
                )
            return line.rstrip("\r\n")

        ns: dict[str, Any] = {
            "__name__": "__main__",
            "__file__": solution_file,
        }
        builtins.input = _mock_input
        sys.stdout = cap_out
        sys.stderr = cap_err
        try:
            exec(compiled_sol, ns)
        finally:
            builtins.input = prev_input
            sys.stdout = prev_stdout
            sys.stderr = prev_stderr
            out_preview = _safe_utf8(cap_out.getvalue())
            err_preview = _safe_utf8(cap_err.getvalue())
            if not is_hidden and not mirror_state["captured"]:
                mirror_state["captured"] = True
                if outer_stdout is not None and out_preview:
                    outer_stdout.write(out_preview)
                if outer_stderr is not None and err_preview:
                    outer_stderr.write(err_preview)

        out_text = _safe_utf8(cap_out.getvalue())
        err_text = _safe_utf8(cap_err.getvalue())
        user_vars = {k: v for k, v in ns.items() if not k.startswith("__")}
        return {
            "stdout": out_text,
            "stderr": err_text,
            "lines": out_text.splitlines(),
            "vars": user_vars,
        }

    return run_script


def _execute_isolated(
    solution_source: str | None,
    solution_error: tuple[str, str] | None,
    solution_file: str,
    tests: list[dict[str, Any]],
    timeout_seconds: float,
    harness_file: str,
    *,
    execution_mode: str = "module",
    stdout_buf: _BoundedTextBuffer | None = None,
    stderr_buf: _BoundedTextBuffer | None = None,
) -> dict[str, Any]:
    """Load solution module (or compile beginner script) and run tests without nonce access."""
    started = time.monotonic()
    deadline = started + max(0.1, timeout_seconds)
    old_handler = signal.getsignal(signal.SIGALRM)
    mode = execution_mode if execution_mode in ("module", "script") else "module"

    load_ok = False
    timed_out = False
    top_error_type: str | None = None
    top_error_message: str | None = None
    compiled_sol: Any = None
    mirror_state = {"captured": False}

    solution_mod = types.ModuleType("solution")
    solution_mod.__file__ = solution_file
    solution_mod.__package__ = None
    solution_mod.__dict__["__name__"] = "solution"
    solution_mod.__dict__["__file__"] = solution_file
    sys.modules["solution"] = solution_mod

    test_results: list[dict[str, Any]] = []
    public_passed = 0
    public_total = 0
    hidden_passed = 0
    hidden_total = 0

    try:
        signal.signal(signal.SIGALRM, _alarm_handler)

        if solution_error is not None:
            load_ok = False
            top_error_type, top_error_message = solution_error
        else:
            remaining = max(0.05, deadline - time.monotonic())
            signal.setitimer(signal.ITIMER_REAL, remaining)
            try:
                compiled_sol = compile(solution_source or "", solution_file, "exec")
                if mode == "module":
                    exec(compiled_sol, solution_mod.__dict__)
                load_ok = True
            except _SandboxTimeoutError:
                timed_out = True
                load_ok = False
                top_error_type = "TimeoutError"
                top_error_message = (
                    f"Tempo limite de execução ({timeout_seconds:g}s) excedido."
                )
            except BaseException as exc:
                load_ok = False
                top_error_type = type(exc).__name__
                top_error_message = _format_sanitized_traceback(exc, harness_file)

        for test_item in tests:
            is_hidden = bool(test_item["is_hidden"])
            if is_hidden:
                hidden_total += 1
            else:
                public_total += 1

            if not load_ok:
                err_type = top_error_type or "RuntimeError"
                msg = (
                    f"Falha ao carregar solution.py ({err_type})."
                    if is_hidden
                    else top_error_message
                )
                test_results.append(
                    {
                        "id": test_item["id"],
                        "name": test_item["name"],
                        "is_hidden": is_hidden,
                        "passed": False,
                        "error_type": err_type,
                        "message": msg,
                        "hint_on_fail": test_item.get("hint_on_fail"),
                    }
                )
                continue

            if timed_out:
                test_results.append(
                    {
                        "id": test_item["id"],
                        "name": test_item["name"],
                        "is_hidden": is_hidden,
                        "passed": False,
                        "error_type": "TimeoutError",
                        "message": (
                            _hidden_failure_message("TimeoutError")
                            if is_hidden
                            else top_error_message
                        ),
                        "hint_on_fail": test_item.get("hint_on_fail"),
                    }
                )
                continue

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                timed_out = True
                top_error_type = top_error_type or "TimeoutError"
                top_error_message = (
                    top_error_message
                    or f"Tempo limite de execução ({timeout_seconds:g}s) excedido."
                )
                test_results.append(
                    {
                        "id": test_item["id"],
                        "name": test_item["name"],
                        "is_hidden": is_hidden,
                        "passed": False,
                        "error_type": "TimeoutError",
                        "message": (
                            _hidden_failure_message("TimeoutError")
                            if is_hidden
                            else top_error_message
                        ),
                        "hint_on_fail": test_item.get("hint_on_fail"),
                    }
                )
                continue

            signal.setitimer(signal.ITIMER_REAL, remaining)
            if mode == "script":
                test_ns: dict[str, Any] = {
                    "__name__": "__pra_test__",
                    "SOLUTION_SOURCE": solution_source or "",
                    "run_script": _make_run_script(
                        compiled_sol=compiled_sol,
                        solution_file=solution_file,
                        is_hidden=is_hidden,
                        mirror_state=mirror_state,
                        outer_stdout=stdout_buf,
                        outer_stderr=stderr_buf,
                    ),
                }
            else:
                test_ns = dict(solution_mod.__dict__)
                test_ns["solution"] = solution_mod
                test_ns["__name__"] = "__pra_test__"

            try:
                compiled_test = compile(
                    test_item["test_code"], f"<test:{test_item['id']}>", "exec"
                )
                exec(compiled_test, test_ns)
            except _SandboxTimeoutError:
                timed_out = True
                top_error_type = "TimeoutError"
                top_error_message = (
                    f"Tempo limite de execução ({timeout_seconds:g}s) excedido."
                )
                test_results.append(
                    {
                        "id": test_item["id"],
                        "name": test_item["name"],
                        "is_hidden": is_hidden,
                        "passed": False,
                        "error_type": "TimeoutError",
                        "message": (
                            _hidden_failure_message("TimeoutError")
                            if is_hidden
                            else top_error_message
                        ),
                        "hint_on_fail": test_item.get("hint_on_fail"),
                    }
                )
            except BaseException as exc:
                err_type = type(exc).__name__
                msg = (
                    _hidden_failure_message(err_type)
                    if is_hidden
                    else _format_sanitized_traceback(exc, harness_file)
                )
                if top_error_type is None:
                    top_error_type = err_type
                    top_error_message = msg
                test_results.append(
                    {
                        "id": test_item["id"],
                        "name": test_item["name"],
                        "is_hidden": is_hidden,
                        "passed": False,
                        "error_type": err_type,
                        "message": msg,
                        "hint_on_fail": test_item.get("hint_on_fail"),
                    }
                )
            else:
                if is_hidden:
                    hidden_passed += 1
                else:
                    public_passed += 1
                test_results.append(
                    {
                        "id": test_item["id"],
                        "name": test_item["name"],
                        "is_hidden": is_hidden,
                        "passed": True,
                        "error_type": None,
                        "message": None,
                        "hint_on_fail": None,
                    }
                )
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old_handler)

    elapsed_ms = round((time.monotonic() - started) * 1000.0, 3)
    passed = bool(
        load_ok
        and not timed_out
        and public_passed == public_total
        and hidden_passed == hidden_total
    )
    score = (public_passed + hidden_passed) / max(1, public_total + hidden_total)

    return {
        "passed": passed,
        "score": score,
        "public_passed": public_passed,
        "public_total": public_total,
        "hidden_passed": hidden_passed,
        "hidden_total": hidden_total,
        "error_type": top_error_type,
        "error_message": top_error_message,
        "timed_out": timed_out,
        "load_ok": load_ok,
        "execution_time_ms": elapsed_ms,
        "test_results": test_results,
    }


def _build_synthesized_failure(
    *,
    tests: list[dict[str, Any]],
    error_type: str,
    error_message: str,
    timed_out: bool,
    elapsed_ms: float,
    stdout_text: str,
    stderr_text: str,
) -> dict[str, Any]:
    """Synthesize a safe failure payload when the untrusted worker crashes or times out."""
    public_total = sum(1 for item in tests if not bool(item["is_hidden"]))
    hidden_total = sum(1 for item in tests if bool(item["is_hidden"]))
    hidden_msg = _hidden_failure_message(error_type)
    test_results = [
        {
            "id": item["id"],
            "name": item["name"],
            "is_hidden": bool(item["is_hidden"]),
            "passed": False,
            "error_type": error_type,
            "message": hidden_msg if bool(item["is_hidden"]) else error_message,
            "hint_on_fail": item.get("hint_on_fail"),
        }
        for item in tests
    ]
    return {
        "passed": False,
        "score": 0.0,
        "public_passed": 0,
        "public_total": public_total,
        "hidden_passed": 0,
        "hidden_total": hidden_total,
        "error_type": error_type,
        "error_message": error_message,
        "timed_out": timed_out,
        "load_ok": False,
        "execution_time_ms": elapsed_ms,
        "test_results": test_results,
        "stdout": stdout_text,
        "stderr": stderr_text,
    }


def _validate_worker_result(
    raw_obj: Any,
    expected_tests: list[dict[str, Any]],
    elapsed_ms: float,
    worker_stderr_text: str,
) -> dict[str, Any] | None:
    """Validate and normalize untrusted worker JSON in the trusted parent process."""
    if not isinstance(raw_obj, dict):
        return None
    raw_results = raw_obj.get("test_results")
    if not isinstance(raw_results, list) or len(raw_results) != len(expected_tests):
        return None

    load_ok = bool(raw_obj.get("load_ok", False))
    timed_out = bool(raw_obj.get("timed_out", False))

    sanitized_results: list[dict[str, Any]] = []
    public_passed = 0
    public_total = 0
    hidden_passed = 0
    hidden_total = 0

    for item, expected in zip(raw_results, expected_tests):
        if not isinstance(item, dict):
            return None
        if str(item.get("id") or "") != expected["id"]:
            return None
        is_hidden = bool(expected["is_hidden"])
        if bool(item.get("is_hidden", is_hidden)) != is_hidden:
            return None

        item_passed = bool(item.get("passed", False))
        err_type = item.get("error_type")
        err_type_str = str(err_type) if err_type is not None else None
        msg = item.get("message")
        msg_str = _safe_utf8(str(msg))[:MAX_TRACEBACK_CHARS] if msg is not None else None

        if is_hidden:
            hidden_total += 1
            if item_passed:
                hidden_passed += 1
                msg_str = None
            elif not load_ok:
                msg_str = f"Falha ao carregar solution.py ({err_type_str or 'RuntimeError'})."
            else:
                msg_str = _hidden_failure_message(err_type_str or "RuntimeError")
        else:
            public_total += 1
            if item_passed:
                public_passed += 1
                msg_str = None

        sanitized_results.append(
            {
                "id": expected["id"],
                "name": expected["name"],
                "is_hidden": is_hidden,
                "passed": item_passed,
                "error_type": None if item_passed else err_type_str,
                "message": msg_str,
                "hint_on_fail": None if item_passed else expected.get("hint_on_fail"),
            }
        )

    passed = bool(
        load_ok
        and not timed_out
        and public_passed == public_total
        and hidden_passed == hidden_total
    )
    score = (public_passed + hidden_passed) / max(1, public_total + hidden_total)

    worker_stdout = _truncate_utf8_text(str(raw_obj.get("stdout") or ""), MAX_OUTPUT_BYTES)
    harness_stderr = str(raw_obj.get("stderr") or "")
    if worker_stderr_text and worker_stderr_text not in harness_stderr:
        combined_stderr = (
            f"{harness_stderr}\n{worker_stderr_text}".strip()
            if harness_stderr
            else worker_stderr_text
        )
    else:
        combined_stderr = harness_stderr
    combined_stderr = _truncate_utf8_text(combined_stderr, MAX_OUTPUT_BYTES)

    raw_exec_ms = raw_obj.get("execution_time_ms")
    try:
        exec_ms = float(raw_exec_ms) if raw_exec_ms is not None else elapsed_ms
    except (TypeError, ValueError):
        exec_ms = elapsed_ms

    raw_err_type = raw_obj.get("error_type")
    raw_err_msg = raw_obj.get("error_message")
    return {
        "passed": passed,
        "score": score,
        "public_passed": public_passed,
        "public_total": public_total,
        "hidden_passed": hidden_passed,
        "hidden_total": hidden_total,
        "error_type": str(raw_err_type) if raw_err_type is not None else None,
        "error_message": (
            _safe_utf8(str(raw_err_msg))[:MAX_TRACEBACK_CHARS]
            if raw_err_msg is not None
            else None
        ),
        "timed_out": timed_out,
        "load_ok": load_ok,
        "execution_time_ms": round(exec_ms, 3),
        "test_results": sanitized_results,
        "stdout": worker_stdout,
        "stderr": combined_stderr,
    }


def _communicate_with_worker(
    proc: subprocess.Popen[bytes],
    read_fd: int,
    worker_payload_bytes: bytes,
    timeout_seconds: float,
) -> tuple[bytes, bytes, bytes, int, bool]:
    """Stream worker stdin and drain result/stdout/stderr pipes with strict bounds."""
    assert proc.stdin is not None
    assert proc.stdout is not None
    assert proc.stderr is not None

    stdin_fd = proc.stdin.fileno()
    stdout_fd = proc.stdout.fileno()
    stderr_fd = proc.stderr.fileno()

    for fd in (stdin_fd, read_fd, stdout_fd, stderr_fd):
        os.set_blocking(fd, False)

    sel = selectors.DefaultSelector()
    stdin_view = memoryview(worker_payload_bytes)
    stdin_offset = 0
    stdin_open = bool(worker_payload_bytes)
    stdin_closed = False

    if stdin_open:
        sel.register(stdin_fd, selectors.EVENT_WRITE, data="stdin")
    else:
        proc.stdin.close()
        stdin_closed = True

    open_readers: dict[int, str] = {
        read_fd: "result",
        stdout_fd: "stdout",
        stderr_fd: "stderr",
    }
    for fd, kind in open_readers.items():
        sel.register(fd, selectors.EVENT_READ, data=kind)

    result_chunks: list[bytes] = []
    result_bytes = 0
    result_overflow = False
    stdout_chunks: list[bytes] = []
    stdout_bytes = 0
    stderr_chunks: list[bytes] = []
    stderr_bytes = 0

    watchdog_deadline = time.monotonic() + max(0.1, timeout_seconds) + 2.0
    worker_timed_out = False
    rc: int | None = None

    def _close_stdin() -> None:
        nonlocal stdin_open, stdin_closed
        if stdin_open:
            try:
                sel.unregister(stdin_fd)
            except Exception:
                pass
            stdin_open = False
        if not stdin_closed:
            try:
                proc.stdin.close()
            except Exception:
                pass
            stdin_closed = True

    def _drain_fd(fd: int, kind: str) -> bool:
        nonlocal result_bytes, result_overflow, stdout_bytes, stderr_bytes
        while True:
            try:
                chunk = os.read(fd, 65536)
            except BlockingIOError:
                return True
            except OSError:
                return False
            if not chunk:
                return False
            if kind == "result":
                if result_bytes < MAX_RESULT_BYTES:
                    take = chunk[: MAX_RESULT_BYTES - result_bytes]
                    result_chunks.append(take)
                    result_bytes += len(take)
                    if len(take) < len(chunk):
                        result_overflow = True
                else:
                    result_overflow = True
            elif kind == "stdout":
                if stdout_bytes < MAX_OUTPUT_BYTES:
                    take = chunk[: MAX_OUTPUT_BYTES - stdout_bytes]
                    stdout_chunks.append(take)
                    stdout_bytes += len(take)
            elif kind == "stderr":
                if stderr_bytes < MAX_OUTPUT_BYTES:
                    take = chunk[: MAX_OUTPUT_BYTES - stderr_bytes]
                    stderr_chunks.append(take)
                    stderr_bytes += len(take)

    try:
        while open_readers or stdin_open:
            now = time.monotonic()
            if now >= watchdog_deadline:
                worker_timed_out = True
                if proc.poll() is None:
                    try:
                        proc.kill()
                    except OSError:
                        pass
                break

            wait_timeout = min(0.05, max(0.005, watchdog_deadline - now))
            events = sel.select(timeout=wait_timeout)
            for key, _mask in events:
                kind = key.data
                if kind == "stdin":
                    try:
                        written = os.write(stdin_fd, stdin_view[stdin_offset:])
                        if written > 0:
                            stdin_offset += written
                        if stdin_offset >= len(stdin_view):
                            _close_stdin()
                    except (BrokenPipeError, BlockingIOError, OSError) as exc:
                        if isinstance(exc, BlockingIOError):
                            continue
                        _close_stdin()
                else:
                    if not _drain_fd(key.fd, kind):
                        try:
                            sel.unregister(key.fd)
                        except Exception:
                            pass
                        open_readers.pop(key.fd, None)

            rc = proc.poll()
            if rc is not None:
                # Worker exited; drain all buffered bytes without hanging on forked children.
                _close_stdin()
                for fd, kind in list(open_readers.items()):
                    if not _drain_fd(fd, kind):
                        try:
                            sel.unregister(fd)
                        except Exception:
                            pass
                        open_readers.pop(fd, None)
                break

        if rc is None:
            remaining_wait = max(0.5, watchdog_deadline - time.monotonic())
            try:
                rc = proc.wait(timeout=remaining_wait)
            except subprocess.TimeoutExpired:
                worker_timed_out = True
                try:
                    proc.kill()
                except OSError:
                    pass
                rc = proc.wait(timeout=2.0)

        for fd, kind in list(open_readers.items()):
            _drain_fd(fd, kind)
    finally:
        _close_stdin()
        try:
            sel.close()
        except Exception:
            pass
        for stream in (proc.stdout, proc.stderr):
            try:
                stream.close()
            except Exception:
                pass
        try:
            os.close(read_fd)
        except OSError:
            pass

    return (
        b"" if result_overflow else b"".join(result_chunks),
        b"".join(stdout_chunks),
        b"".join(stderr_chunks),
        int(rc if rc is not None else -1),
        worker_timed_out,
    )


def _worker_main(write_fd: int) -> int:
    """Untrusted worker entrypoint: never receives or holds the cryptographic nonce."""
    sys.argv = [sys.argv[0]]
    real_stdout = sys.stdout
    real_stderr = sys.stderr

    raw_stdin = sys.stdin.read()
    sys.stdin = io.StringIO("")

    payload = json.loads(raw_stdin)
    del raw_stdin

    timeout_seconds = float(payload.get("timeout_seconds") or 5.0)
    execution_mode = str(payload.get("execution_mode") or "module").strip().lower()
    if execution_mode not in ("module", "script"):
        execution_mode = "module"
    tests = _normalize_tests(payload)
    inline_code = payload.get("code")
    del payload

    solution_source: str | None = None
    solution_error: tuple[str, str] | None = None
    if os.path.isfile(SOLUTION_PATH):
        try:
            with open(SOLUTION_PATH, "r", encoding="utf-8", errors="replace") as fh:
                solution_source = fh.read()
        except OSError as exc:
            solution_error = (type(exc).__name__, _safe_utf8(str(exc)))
    elif inline_code is not None:
        solution_source = str(inline_code)
    else:
        solution_error = (
            "FileNotFoundError",
            f"Arquivo de solução não encontrado em {SOLUTION_PATH}.",
        )
    del inline_code

    json_dumps_fn = json.dumps
    os_fdopen_fn = os.fdopen
    stdout_buf = _BoundedTextBuffer(MAX_OUTPUT_BYTES)
    stderr_buf = _BoundedTextBuffer(MAX_OUTPUT_BYTES)

    sys.stdout = stdout_buf
    sys.stderr = stderr_buf
    try:
        result = _execute_isolated(
            solution_source=solution_source,
            solution_error=solution_error,
            solution_file=SOLUTION_PATH,
            tests=tests,
            timeout_seconds=timeout_seconds,
            harness_file=__file__,
            execution_mode=execution_mode,
            stdout_buf=stdout_buf,
            stderr_buf=stderr_buf,
        )
    finally:
        sys.stdout = real_stdout
        sys.stderr = real_stderr

    result["stdout"] = _safe_utf8(stdout_buf.getvalue())
    result["stderr"] = _safe_utf8(stderr_buf.getvalue())

    serialized = json_dumps_fn(result, ensure_ascii=False)
    with os_fdopen_fn(write_fd, "w", encoding="utf-8") as pipe_out:
        pipe_out.write(serialized + "\n")
        pipe_out.flush()
    return 0


def main() -> int:
    """Trusted supervisor entrypoint: holds nonce exclusively and runs code in a child."""
    if len(sys.argv) >= 3 and sys.argv[1] == "--worker":
        return _worker_main(int(sys.argv[2]))

    _harden_parent_process()
    real_stdout = sys.stdout

    raw_stdin = sys.stdin.read()
    sys.stdin = io.StringIO("")

    payload = json.loads(raw_stdin)
    del raw_stdin

    nonce = str(payload.pop("nonce"))
    timeout_seconds = float(payload.get("timeout_seconds") or 5.0)
    execution_mode = str(payload.get("execution_mode") or "module").strip().lower()
    if execution_mode not in ("module", "script"):
        execution_mode = "module"
    tests = _normalize_tests(payload)
    inline_code = payload.get("code")
    del payload

    worker_payload_bytes = json.dumps(
        {
            "tests": tests,
            "timeout_seconds": timeout_seconds,
            "execution_mode": execution_mode,
            "code": inline_code,
        },
        ensure_ascii=False,
    ).encode("utf-8")
    del inline_code

    started = time.monotonic()
    read_fd, write_fd = os.pipe()
    write_fd_open = True
    read_fd_owned_by_comm = False
    proc: subprocess.Popen[bytes] | None = None

    result_bytes = b""
    worker_stdout_bytes = b""
    worker_stderr_bytes = b""
    returncode: int | None = None
    worker_timed_out = False

    try:
        proc = subprocess.Popen(
            [sys.executable, "-B", __file__, "--worker", str(write_fd)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            pass_fds=(write_fd,),
        )
        os.close(write_fd)
        write_fd_open = False
        read_fd_owned_by_comm = True
        (
            result_bytes,
            worker_stdout_bytes,
            worker_stderr_bytes,
            returncode,
            worker_timed_out,
        ) = _communicate_with_worker(
            proc,
            read_fd,
            worker_payload_bytes,
            timeout_seconds,
        )
    finally:
        if write_fd_open:
            try:
                os.close(write_fd)
            except OSError:
                pass
        if not read_fd_owned_by_comm:
            try:
                os.close(read_fd)
            except OSError:
                pass
        if proc is not None and proc.poll() is None:
            try:
                proc.kill()
                proc.wait(timeout=2.0)
            except Exception:
                pass

    elapsed_ms = round((time.monotonic() - started) * 1000.0, 3)
    worker_stdout_text = _decode_bounded_bytes(worker_stdout_bytes, MAX_OUTPUT_BYTES)
    worker_stderr_text = _decode_bounded_bytes(worker_stderr_bytes, MAX_OUTPUT_BYTES)

    final_result: dict[str, Any] | None = None
    if not worker_timed_out and returncode == 0 and result_bytes:
        try:
            parsed = json.loads(result_bytes.decode("utf-8", errors="replace"))
        except json.JSONDecodeError:
            parsed = None
        final_result = _validate_worker_result(
            parsed, tests, elapsed_ms, worker_stderr_text
        )

    if final_result is None:
        sig_num = -returncode if (returncode is not None and returncode < 0) else None
        if worker_timed_out or sig_num in (signal.SIGALRM, signal.SIGXCPU) or returncode in (142, 152):
            err_type = "TimeoutError"
            err_msg = f"Tempo limite de execução ({timeout_seconds:g}s) excedido."
            is_timeout = True
        elif (sig_num in (9,) or returncode == 137) or "MemoryError" in worker_stderr_text:
            err_type = "MemoryError"
            err_msg = "Limite de memória excedido durante a execução (OOM / SIGKILL)."
            is_timeout = False
        else:
            err_type = "RuntimeError"
            if sig_num is not None:
                err_msg = f"Execução do worker encerrada pelo sinal {sig_num}."
            elif returncode not in (0, None):
                err_msg = f"Execução do worker falhou inesperadamente (código {returncode})."
            else:
                err_msg = "Saída JSON do worker ausente ou inválida."
            is_timeout = False

        final_result = _build_synthesized_failure(
            tests=tests,
            error_type=err_type,
            error_message=err_msg,
            timed_out=is_timeout,
            elapsed_ms=elapsed_ms,
            stdout_text="",
            stderr_text=worker_stderr_text,
        )

    serialized = json.dumps(final_result, ensure_ascii=False)
    if worker_stdout_text:
        real_stdout.write(worker_stdout_text)
    real_stdout.write(f"\n__PRA_RESULT_{nonce}__\n{serialized}\n__PRA_END_{nonce}__\n")
    real_stdout.flush()
    return 0


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--worker":
        raise SystemExit(_worker_main(int(sys.argv[2])))
    raise SystemExit(main())
