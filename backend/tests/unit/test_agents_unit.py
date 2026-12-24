import pytest

from app.services.agents.json_utils import parse_structured_json
from app.services.agents.schemas import LLMBugReport
from app.services.agents.static_analyzer import (
    analyze_js_ts_file,
    analyze_python_file,
    run_static_analysis,
)
from app.services.agents.workflows import _validate_diff_paths


def test_python_static_analyzer_detects_security_and_bug_patterns() -> None:
    sample = """
import subprocess

API_KEY = "sk_live_prod_secret_987654"

def append_item(item, bucket=[]):
    try:
        return eval(item)
    except:
        subprocess.run("echo " + item, shell=True)
    return bucket
"""
    findings = analyze_python_file("app/bad.py", sample)
    titles = {f.title for f in findings}
    assert any("Mutable default argument" in t for t in titles)
    assert any("Bare 'except:'" in t for t in titles)
    assert any("eval()" in t for t in titles)
    assert any("command injection" in t.lower() for t in titles)
    assert any("hardcoded secret" in t.lower() for t in titles)
    for finding in findings:
        assert finding.file_path == "app/bad.py"
        assert finding.start_line >= 1
        assert finding.code_snippet.strip() != ""


def test_js_ts_static_analyzer_detects_eval_and_inner_html() -> None:
    sample = """
export function renderUnsafe(html: string) {
  const el = document.getElementById("root");
  if (el) {
    el.innerHTML = html;
  }
  return eval("1 + 1");
}
"""
    findings = analyze_js_ts_file("src/render.ts", sample)
    titles = " | ".join(f.title for f in findings)
    assert "eval" in titles.lower()
    assert "dom xss" in titles.lower()


def test_run_static_analysis_handles_syntax_errors_safely() -> None:
    findings = run_static_analysis([("broken.py", "Python", "def broken(:\n    pass\n")])
    assert len(findings) == 1
    assert findings[0].confidence == "confirmed"
    assert "syntax error" in findings[0].title.lower()


def test_parse_structured_json_extracts_fenced_and_prose_wrapped_payloads() -> None:
    raw = """Here is the analysis:
```json
{
  "summary": "Found one issue.",
  "findings": [
    {
      "title": "Mutable default",
      "severity": "medium",
      "confidence": "confirmed",
      "category": "logic_error",
      "file_path": "a.py",
      "start_line": 1,
      "end_line": 2,
      "root_cause": "List default shared across calls."
    }
  ]
}
```
"""
    parsed = parse_structured_json(raw, LLMBugReport)
    assert parsed.summary == "Found one issue."
    assert len(parsed.findings) == 1
    assert parsed.findings[0].file_path == "a.py"


def test_validate_diff_paths_rejects_traversal_and_git_paths() -> None:
    valid = {"src/app.py"}
    safe_diff = "--- a/src/app.py\n+++ b/src/app.py\n@@ -1 +1 @@\n-x = 1\n+x = 2\n"
    assert _validate_diff_paths(safe_diff, valid) == ["src/app.py"]

    with pytest.raises(ValueError, match="Unsafe path"):
        _validate_diff_paths("--- a/../../etc/passwd\n+++ b/../../etc/passwd\n", valid)

    with pytest.raises(ValueError, match="Unsafe path"):
        _validate_diff_paths("--- a/.git/config\n+++ b/.git/config\n", valid)
