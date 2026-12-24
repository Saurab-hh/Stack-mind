import base64
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path


class GitCloneError(RuntimeError):
    """Raised when cloning or inspecting a git repository fails."""


@dataclass(frozen=True)
class ClonedRepoInfo:
    commit_sha: str
    branch: str


def _sanitize_git_error(message: str) -> str:
    """Strip any potential credentials or sensitive headers from git stderr."""
    lines = []
    for line in message.splitlines():
        if "Authorization:" in line or "x-access-token" in line:
            continue
        lines.append(line)
    return "\n".join(lines).strip() or "Git operation failed."


def shallow_clone_repository(
    clone_url: str,
    dest_dir: Path,
    branch: str | None = None,
    access_token: str | None = None,
    timeout_seconds: int = 120,
) -> ClonedRepoInfo:
    """Safely shallow-clone a GitHub repository into dest_dir without executing repo code."""
    cmd = [
        "git",
        "-c",
        "core.symlinks=false",
        "-c",
        "credential.helper=",
        "clone",
        "--depth",
        "1",
        "--no-tags",
    ]
    if branch:
        cmd.extend(["--branch", branch])
    cmd.extend([clone_url, str(dest_dir)])

    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_CONFIG_GLOBAL"] = "/dev/null"
    env["GIT_CONFIG_SYSTEM"] = "/dev/null"

    if access_token:
        basic_creds = base64.b64encode(f"x-access-token:{access_token}".encode()).decode(
            "ascii"
        )
        env["GIT_CONFIG_COUNT"] = "1"
        env["GIT_CONFIG_KEY_0"] = "http.https://github.com/.extraheader"
        env["GIT_CONFIG_VALUE_0"] = f"AUTHORIZATION: basic {basic_creds}"

    try:
        proc = subprocess.run(
            cmd,
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            shell=False,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise GitCloneError(
            f"Repository clone timed out after {timeout_seconds} seconds."
        ) from exc
    except OSError as exc:
        raise GitCloneError(f"Failed to invoke git: {exc}") from exc

    if proc.returncode != 0:
        raise GitCloneError(_sanitize_git_error(proc.stderr))

    sha_proc = subprocess.run(
        ["git", "-C", str(dest_dir), "rev-parse", "HEAD"],
        env=env,
        capture_output=True,
        text=True,
        timeout=15,
        shell=False,
        check=False,
    )
    if sha_proc.returncode != 0:
        raise GitCloneError("Failed to read commit SHA from cloned repository.")
    commit_sha = sha_proc.stdout.strip()

    branch_proc = subprocess.run(
        ["git", "-C", str(dest_dir), "rev-parse", "--abbrev-ref", "HEAD"],
        env=env,
        capture_output=True,
        text=True,
        timeout=15,
        shell=False,
        check=False,
    )
    resolved_branch = branch_proc.stdout.strip() if branch_proc.returncode == 0 else (
        branch or "main"
    )
    return ClonedRepoInfo(commit_sha=commit_sha, branch=resolved_branch)
