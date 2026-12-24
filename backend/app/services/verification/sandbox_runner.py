import re
import subprocess
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from app.core.config import Settings, get_settings

SandboxStatus = Literal["passed", "failed", "timeout", "error"]
_MAX_OUTPUT_CHARS = 48_000
_UNSAFE_ARG_RE = re.compile(r"[;&|`$<>]")


def _truncate_output(text: str) -> str:
    if len(text) <= _MAX_OUTPUT_CHARS:
        return text
    return text[:_MAX_OUTPUT_CHARS] + "\n...[truncated by StackMind sandbox]..."


@dataclass(frozen=True)
class SandboxExecutionResult:
    status: SandboxStatus
    exit_code: int | None
    stdout: str
    stderr: str
    duration_ms: int
    command: list[str]


class BaseSandboxRunner(ABC):
    """Interface for isolated test/patch verification runners."""

    @abstractmethod
    def run_pytest(
        self,
        workspace_dir: Path,
        pytest_targets: list[str],
        timeout_seconds: int | None = None,
    ) -> SandboxExecutionResult:
        """Execute pytest targets inside an isolated sandbox and return captured output."""


class DockerSandboxRunner(BaseSandboxRunner):
    """Executes repository tests inside an ephemeral, network-disabled Docker container."""

    def __init__(self, settings: Settings | None = None) -> None:
        cfg = settings or get_settings()
        self.enabled = cfg.SANDBOX_ENABLED
        self.image = cfg.SANDBOX_DOCKER_IMAGE
        self.default_timeout = cfg.SANDBOX_TIMEOUT_SECONDS
        self.memory_limit = cfg.SANDBOX_MEMORY_LIMIT
        self.cpu_limit = cfg.SANDBOX_CPU_LIMIT

    def build_docker_command(self, workspace_dir: Path, pytest_targets: list[str]) -> list[str]:
        """Construct hardened `docker run` argument vector without invoking a shell."""
        safe_targets: list[str] = []
        for target in pytest_targets:
            cleaned = target.strip()
            if not cleaned or _UNSAFE_ARG_RE.search(cleaned) or ".." in cleaned.split("/"):
                raise ValueError(f"Unsafe pytest target argument rejected: {target}")
            safe_targets.append(cleaned)

        return [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "--read-only",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=64m",
            "--cpus",
            str(self.cpu_limit),
            "--memory",
            self.memory_limit,
            "--pids-limit",
            "64",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--user",
            "1000:1000",
            "-v",
            f"{workspace_dir.resolve()}:/workspace:ro",
            "-w",
            "/workspace",
            "-e",
            "PYTHONDONTWRITEBYTECODE=1",
            "-e",
            "HOME=/tmp",
            "-e",
            "PYTHONPATH=/workspace:/workspace/src",
            self.image,
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            *safe_targets,
        ]

    def run_pytest(
        self,
        workspace_dir: Path,
        pytest_targets: list[str],
        timeout_seconds: int | None = None,
    ) -> SandboxExecutionResult:
        if not self.enabled:
            return SandboxExecutionResult(
                status="error",
                exit_code=None,
                stdout="",
                stderr="Docker sandbox execution is disabled (SANDBOX_ENABLED=False).",
                duration_ms=0,
                command=[],
            )

        effective_timeout = timeout_seconds or self.default_timeout
        cmd = self.build_docker_command(workspace_dir, pytest_targets)
        start = time.perf_counter()

        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=effective_timeout,
                check=False,
            )
            duration_ms = int((time.perf_counter() - start) * 1000)
            stdout = _truncate_output(proc.stdout or "")
            stderr = _truncate_output(proc.stderr or "")
            # pytest exit codes: 0=all passed, 1=tests failed, 2+=collection/usage error
            # exit code 5 (no tests collected) is treated as failed rather than silent pass.
            if proc.returncode == 0:
                status: SandboxStatus = "passed"
            elif proc.returncode == 125 or proc.returncode == 127:
                status = "error"
            else:
                status = "failed"
            return SandboxExecutionResult(
                status=status,
                exit_code=proc.returncode,
                stdout=stdout,
                stderr=stderr,
                duration_ms=duration_ms,
                command=cmd,
            )
        except subprocess.TimeoutExpired as exc:
            duration_ms = int((time.perf_counter() - start) * 1000)
            raw_out = (
                exc.stdout.decode("utf-8", errors="replace")
                if isinstance(exc.stdout, bytes)
                else (exc.stdout or "")
            )
            raw_err = (
                exc.stderr.decode("utf-8", errors="replace")
                if isinstance(exc.stderr, bytes)
                else (exc.stderr or "")
            )
            return SandboxExecutionResult(
                status="timeout",
                exit_code=None,
                stdout=_truncate_output(raw_out),
                stderr=_truncate_output(
                    f"Sandbox execution exceeded {effective_timeout}s timeout.\n{raw_err}"
                ),
                duration_ms=duration_ms,
                command=cmd,
            )
        except FileNotFoundError as exc:
            return SandboxExecutionResult(
                status="error",
                exit_code=None,
                stdout="",
                stderr=f"Docker CLI not found on host: {exc}",
                duration_ms=0,
                command=cmd,
            )
