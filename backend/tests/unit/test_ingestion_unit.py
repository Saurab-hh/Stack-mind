import subprocess
from pathlib import Path

import pytest

from app.services.ingestion.file_filter import scan_and_filter_repository
from app.services.ingestion.git_runner import GitCloneError, shallow_clone_repository
from app.services.ingestion.language_detector import compute_language_stats, detect_language
from app.services.ingestion.url_validator import InvalidGitHubRepoError, parse_github_repo_input


def test_parse_valid_github_inputs() -> None:
    for raw in (
        "pallets/click",
        "https://github.com/pallets/click",
        "https://github.com/pallets/click.git",
        "https://www.github.com/octocat/Hello-World/",
    ):
        parsed = parse_github_repo_input(raw)
        assert parsed.owner in {"pallets", "octocat"}
        assert parsed.clone_url.startswith("https://github.com/")


@pytest.mark.parametrize(
    "bad_input",
    [
        "",
        "onlyonepart",
        "a/b/c",
        "http://github.com/owner/repo",
        "https://gitlab.com/owner/repo",
        "https://user:pass@github.com/owner/repo",
        "https://github.com/owner/repo?foo=bar",
        "owner/../repo",
        "owner/repo;rm -rf /",
        "owner/repo | cat /etc/passwd",
        "file:///etc/passwd",
    ],
)
def test_reject_invalid_github_inputs(bad_input: str) -> None:
    with pytest.raises(InvalidGitHubRepoError):
        parse_github_repo_input(bad_input)


def test_language_detection_supported_languages() -> None:
    assert detect_language("app/main.py") == "Python"
    assert detect_language("src/index.js") == "JavaScript"
    assert detect_language("src/App.tsx") == "TypeScript"
    assert detect_language("Main.java") == "Java"
    assert detect_language("engine.cpp") == "C++"
    assert detect_language("kernel.c") == "C"
    assert detect_language("server.go") == "Go"
    assert detect_language("lib.rs") == "Rust"
    assert detect_language("index.html") == "HTML"
    assert detect_language("styles.css") == "CSS"
    assert detect_language("hdr.h", "namespace core { class X {}; }") == "C++"

    primary, stats = compute_language_stats(
        [("Python", 400), ("TypeScript", 200), ("Markdown", 600)]
    )
    assert primary == "Python"
    assert stats["Python"]["files"] == 1
    assert stats["Markdown"]["pct"] == 50.0


def test_file_filtering_ignores_dirs_secrets_binaries_oversized_and_gitignore(
    tmp_path: Path,
) -> None:
    # Supported files
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("def hello():\n    return 'world'\n", encoding="utf-8")
    (tmp_path / "src" / "index.ts").write_text("export const x: number = 1;\n", encoding="utf-8")
    (tmp_path / ".env.example").write_text("APP_NAME=StackMind\n", encoding="utf-8")

    # Ignored directories
    for ignored_dir in ("node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".git"):
        d = tmp_path / ignored_dir
        d.mkdir()
        (d / "junk.py").write_text("print('ignore me')\n", encoding="utf-8")

    # Sensitive files
    (tmp_path / ".env").write_text("SECRET=123\n", encoding="utf-8")
    (tmp_path / "private.pem").write_text("-----BEGIN PRIVATE KEY-----\n", encoding="utf-8")
    (tmp_path / "credentials.json").write_text('{"token":"abc"}\n', encoding="utf-8")

    # Unsupported & binary & generated files
    (tmp_path / "image.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00")
    (tmp_path / "binary_masquerade.py").write_bytes(b"print(1)\x00\x01\x02")
    (tmp_path / "package-lock.json").write_text("{}", encoding="utf-8")
    (tmp_path / "notes.xyz").write_text("unknown ext", encoding="utf-8")

    # Oversized file (> 2 KB)
    (tmp_path / "huge.py").write_text("x = 1\n" * 600, encoding="utf-8")

    # .gitignore rule
    (tmp_path / ".gitignore").write_text("ignored_dir/\n*.generated.py\n", encoding="utf-8")
    (tmp_path / "ignored_dir").mkdir()
    (tmp_path / "ignored_dir" / "skip.py").write_text("pass\n", encoding="utf-8")
    (tmp_path / "auto.generated.py").write_text("pass\n", encoding="utf-8")

    result = scan_and_filter_repository(tmp_path, max_file_size_kb=2, max_repo_size_mb=10)
    retained_paths = {f.relative_path for f in result.retained_files}

    assert retained_paths == {"src/app.py", "src/index.ts"}
    assert result.ignored_count > 0


def test_local_git_clone_commit_sha_extraction_and_failure(tmp_path: Path) -> None:
    origin = tmp_path / "origin"
    origin.mkdir()
    subprocess.run(["git", "init", "-b", "main"], cwd=origin, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@stackmind.dev"], cwd=origin, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=origin, check=True)
    (origin / "main.py").write_text("print('hello')\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=origin, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=origin, check=True, capture_output=True)

    clone_dest = tmp_path / "cloned"
    cloned = shallow_clone_repository(clone_url=origin.as_uri(), dest_dir=clone_dest)
    assert len(cloned.commit_sha) == 40
    assert cloned.branch == "main"

    with pytest.raises(GitCloneError):
        shallow_clone_repository(
            clone_url=(tmp_path / "does-not-exist").as_uri(),
            dest_dir=tmp_path / "bad_clone",
        )
