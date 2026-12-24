import subprocess
from pathlib import Path

import pytest

from app.core.config import Settings
from app.services.verification.diff_applier import (
    DiffApplicationError,
    apply_unified_diff,
    stage_repository_snapshot,
    validate_relative_path,
    validate_unified_diff_headers,
)
from app.services.verification.sandbox_runner import DockerSandboxRunner


def test_validate_relative_path_rejects_traversal_and_git_dir(tmp_path: Path) -> None:
    safe = validate_relative_path("src/app.py", tmp_path)
    assert safe == (tmp_path / "src" / "app.py").resolve()

    for bad in ("../../etc/passwd", "/etc/passwd", ".git/config", ""):
        with pytest.raises(DiffApplicationError):
            validate_relative_path(bad, tmp_path)


def test_stage_and_apply_unified_diff_updates_file_in_temp_workspace(tmp_path: Path) -> None:
    stage_repository_snapshot(
        tmp_path,
        [("pkg/math_utils.py", "def add(a, b):\n    return a - b\n")],
    )
    diff = (
        "--- a/pkg/math_utils.py\n"
        "+++ b/pkg/math_utils.py\n"
        "@@ -1,2 +1,2 @@\n"
        " def add(a, b):\n"
        "-    return a - b\n"
        "+    return a + b\n"
    )
    touched = apply_unified_diff(tmp_path, diff)
    assert touched == ["pkg/math_utils.py"]
    assert "return a + b" in (tmp_path / "pkg" / "math_utils.py").read_text(encoding="utf-8")


def test_validate_unified_diff_headers_rejects_unsafe_paths() -> None:
    with pytest.raises(DiffApplicationError):
        validate_unified_diff_headers("--- a/../secret.py\n+++ b/../secret.py\n@@ -1 +1 @@\n")
    with pytest.raises(DiffApplicationError):
        validate_unified_diff_headers("--- /etc/passwd\n+++ /etc/passwd\n@@ -1 +1 @@\n")


def test_docker_sandbox_command_uses_strict_isolation_flags(tmp_path: Path) -> None:
    runner = DockerSandboxRunner(Settings(APP_ENV="test"))
    cmd = runner.build_docker_command(tmp_path, ["tests/test_sample.py"])

    assert cmd[:3] == ["docker", "run", "--rm"]
    assert "--network" in cmd and cmd[cmd.index("--network") + 1] == "none"
    assert "--read-only" in cmd
    assert "--cap-drop" in cmd and cmd[cmd.index("--cap-drop") + 1] == "ALL"
    assert "--user" in cmd and cmd[cmd.index("--user") + 1] == "1000:1000"
    assert "--pids-limit" in cmd
    assert not any("docker.sock" in part for part in cmd)

    with pytest.raises(ValueError, match="Unsafe pytest target"):
        runner.build_docker_command(tmp_path, ["tests/test.py;rm -rf /"])


def test_docker_sandbox_handles_timeout_cleanly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner = DockerSandboxRunner(Settings(APP_ENV="test", SANDBOX_TIMEOUT_SECONDS=2))

    def _raise_timeout(*_args, **_kwargs):
        raise subprocess.TimeoutExpired(cmd=["docker", "run"], timeout=2, output=b"partial")

    monkeypatch.setattr("app.services.verification.sandbox_runner.subprocess.run", _raise_timeout)
    res = runner.run_pytest(tmp_path, ["tests/test_hang.py"])
    assert res.status == "timeout"
    assert res.exit_code is None
    assert "exceeded 2s timeout" in res.stderr
