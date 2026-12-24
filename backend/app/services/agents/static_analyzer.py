import ast
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class StaticFinding:
    title: str
    severity: str  # critical | high | medium | low
    confidence: str  # confirmed | suspected
    category: str  # security | logic_error | maintainability
    file_path: str
    start_line: int
    end_line: int
    code_snippet: str
    root_cause: str
    verification_evidence: str
    suggested_fix: str


def extract_lines(content: str, start_line: int, end_line: int) -> str:
    """Extract verbatim 1-indexed line slice from source text."""
    lines = content.splitlines()
    if not lines:
        return ""
    s = max(1, start_line)
    e = min(len(lines), max(s, end_line))
    return "\n".join(lines[s - 1 : e])


def _call_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = _call_name(node.value)
        return f"{parent}.{node.attr}" if parent else node.attr
    return ""


def _has_keyword(call: ast.Call, key: str, expected_bool: bool | None = None) -> bool:
    for kw in call.keywords:
        if kw.arg == key:
            if expected_bool is None:
                return True
            if isinstance(kw.value, ast.Constant) and kw.value.value is expected_bool:
                return True
    return False


_SECRET_VAR_RE = re.compile(r"(password|passwd|secret|api_key|access_token|private_key)", re.I)


def analyze_python_file(file_path: str, content: str) -> list[StaticFinding]:
    """Run deterministic Python AST checks for security and reliability defects."""
    try:
        tree = ast.parse(content, filename=file_path)
    except SyntaxError as exc:
        line_no = exc.lineno or 1
        return [
            StaticFinding(
                title="Python syntax error prevents AST compilation",
                severity="high",
                confidence="confirmed",
                category="logic_error",
                file_path=file_path,
                start_line=line_no,
                end_line=line_no,
                code_snippet=extract_lines(content, line_no, line_no),
                root_cause=f"SyntaxError: {exc.msg}",
                verification_evidence=f"Python ast.parse raised SyntaxError at line {line_no}",
                suggested_fix="Fix the invalid Python syntax near the reported line.",
            )
        ]

    findings: list[StaticFinding] = []

    for node in ast.walk(tree):
        # 1. Mutable default arguments in function definitions
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for default in [*node.args.defaults, *node.args.kw_defaults]:
                if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                    ln = default.lineno
                    findings.append(
                        StaticFinding(
                            title=f"Mutable default argument in '{node.name}'",
                            severity="medium",
                            confidence="confirmed",
                            category="logic_error",
                            file_path=file_path,
                            start_line=node.lineno,
                            end_line=ln,
                            code_snippet=extract_lines(content, node.lineno, ln),
                            root_cause=(
                                "Mutable default values (list/dict/set) are shared across calls "
                                "to the function, causing subtle state leakage bugs."
                            ),
                            verification_evidence=(
                                f"AST FunctionDef '{node.name}' uses "
                                f"{type(default).__name__} default"
                            ),
                            suggested_fix=(
                                "Default parameter to None and initialize inside function body."
                            ),
                        )
                    )

        # 2. Bare except or silent exception swallowing
        if isinstance(node, ast.ExceptHandler):
            if node.type is None:
                findings.append(
                    StaticFinding(
                        title="Bare 'except:' catches BaseException/SystemExit",
                        severity="medium",
                        confidence="confirmed",
                        category="logic_error",
                        file_path=file_path,
                        start_line=node.lineno,
                        end_line=node.end_lineno or node.lineno,
                        code_snippet=extract_lines(content, node.lineno, node.lineno + 1),
                        root_cause=(
                            "A bare except clause catches KeyboardInterrupt and SystemExit "
                            "and hides unexpected bugs."
                        ),
                        verification_evidence="AST ExceptHandler with type=None",
                        suggested_fix="Catch a specific exception class (e.g., ValueError).",
                    )
                )
            elif len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                findings.append(
                    StaticFinding(
                        title="Silent exception swallowing ('except ...: pass')",
                        severity="low",
                        confidence="confirmed",
                        category="maintainability",
                        file_path=file_path,
                        start_line=node.lineno,
                        end_line=node.end_lineno or node.lineno,
                        code_snippet=extract_lines(
                            content, node.lineno, node.end_lineno or node.lineno
                        ),
                        root_cause=(
                            "Silently ignoring exceptions can mask failures during execution."
                        ),
                        verification_evidence="AST ExceptHandler body contains only Pass",
                        suggested_fix="Log the exception or handle the failure explicitly.",
                    )
                )

        # 3. Dangerous calls (security)
        if isinstance(node, ast.Call):
            cname = _call_name(node.func)
            end_ln = node.end_lineno or node.lineno
            snippet = extract_lines(content, node.lineno, end_ln)

            if cname in {"eval", "exec"}:
                findings.append(
                    StaticFinding(
                        title=f"Dynamic code execution via '{cname}()'",
                        severity="high",
                        confidence="confirmed",
                        category="security",
                        file_path=file_path,
                        start_line=node.lineno,
                        end_line=end_ln,
                        code_snippet=snippet,
                        root_cause=(
                            f"Calling {cname}() on untrusted input enables "
                            "arbitrary code execution."
                        ),
                        verification_evidence=f"AST Call to builtin '{cname}'",
                        suggested_fix="Replace with ast.literal_eval or explicit parsing.",
                    )
                )
            elif cname in {"os.system", "os.popen"} or (
                cname.startswith("subprocess.") and _has_keyword(node, "shell", True)
            ):
                findings.append(
                    StaticFinding(
                        title=f"Potential command injection via '{cname}'",
                        severity="high",
                        confidence="confirmed",
                        category="security",
                        file_path=file_path,
                        start_line=node.lineno,
                        end_line=end_ln,
                        code_snippet=snippet,
                        root_cause=(
                            "Invoking a shell sub-process allows command injection "
                            "if arguments are tainted."
                        ),
                        verification_evidence=f"AST Call to '{cname}' with shell execution",
                        suggested_fix=(
                            "Use subprocess.run([...], shell=False) with an argument list."
                        ),
                    )
                )
            elif cname in {"pickle.loads", "pickle.load", "marshal.loads"}:
                findings.append(
                    StaticFinding(
                        title=f"Unsafe deserialization via '{cname}'",
                        severity="high",
                        confidence="confirmed",
                        category="security",
                        file_path=file_path,
                        start_line=node.lineno,
                        end_line=end_ln,
                        code_snippet=snippet,
                        root_cause=(
                            "Deserializing untrusted pickle/marshal payloads "
                            "can execute arbitrary code."
                        ),
                        verification_evidence=f"AST Call to '{cname}'",
                        suggested_fix="Use JSON or a schema-validated serialization format.",
                    )
                )
            elif cname == "yaml.load" and not _has_keyword(node, "Loader"):
                findings.append(
                    StaticFinding(
                        title="Unsafe yaml.load() without SafeLoader",
                        severity="high",
                        confidence="confirmed",
                        category="security",
                        file_path=file_path,
                        start_line=node.lineno,
                        end_line=end_ln,
                        code_snippet=snippet,
                        root_cause=(
                            "yaml.load() without SafeLoader can instantiate "
                            "arbitrary Python objects."
                        ),
                        verification_evidence="AST Call to 'yaml.load' missing Loader keyword",
                        suggested_fix="Use yaml.safe_load() instead.",
                    )
                )
            elif cname.startswith("requests.") and _has_keyword(node, "verify", False):
                findings.append(
                    StaticFinding(
                        title="TLS certificate verification disabled (verify=False)",
                        severity="high",
                        confidence="confirmed",
                        category="security",
                        file_path=file_path,
                        start_line=node.lineno,
                        end_line=end_ln,
                        code_snippet=snippet,
                        root_cause=(
                            "Disabling TLS verification exposes HTTPS traffic to MITM attacks."
                        ),
                        verification_evidence=f"AST Call '{cname}' sets verify=False",
                        suggested_fix="Remove verify=False or configure a trusted CA bundle.",
                    )
                )
            elif cname in {"hashlib.md5", "hashlib.sha1"}:
                findings.append(
                    StaticFinding(
                        title=f"Weak hash algorithm '{cname}'",
                        severity="medium",
                        confidence="suspected",
                        category="security",
                        file_path=file_path,
                        start_line=node.lineno,
                        end_line=end_ln,
                        code_snippet=snippet,
                        root_cause=(
                            "MD5/SHA-1 are collision-prone and unsuitable for "
                            "security-sensitive hashing."
                        ),
                        verification_evidence=f"AST Call to '{cname}'",
                        suggested_fix="Use SHA-256+ or Argon2/bcrypt for passwords.",
                    )
                )
            elif cname.endswith(".execute") and node.args:
                first_arg = node.args[0]
                if isinstance(first_arg, (ast.JoinedStr, ast.BinOp)):
                    findings.append(
                        StaticFinding(
                            title="Potential SQL injection via formatted query string",
                            severity="critical",
                            confidence="suspected",
                            category="security",
                            file_path=file_path,
                            start_line=node.lineno,
                            end_line=end_ln,
                            code_snippet=snippet,
                            root_cause=(
                                "Building SQL passed to .execute() with f-strings "
                                "or +/% risks injection."
                            ),
                            verification_evidence=(
                                "AST Call '.execute()' with JoinedStr/BinOp"
                            ),
                            suggested_fix="Use parameterized queries / bound placeholders.",
                        )
                    )

        # 4. Hardcoded secret string literals
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant):
            if isinstance(node.value.value, str) and len(node.value.value) >= 8:
                for target in node.targets:
                    if isinstance(target, ast.Name) and _SECRET_VAR_RE.search(target.id):
                        val_lower = node.value.value.lower()
                        if not any(
                            ph in val_lower for ph in ("changeme", "example", "placeholder", "test")
                        ):
                            findings.append(
                                StaticFinding(
                                    title=f"Possible hardcoded secret in '{target.id}'",
                                    severity="high",
                                    confidence="suspected",
                                    category="security",
                                    file_path=file_path,
                                    start_line=node.lineno,
                                    end_line=node.lineno,
                                    code_snippet=extract_lines(content, node.lineno, node.lineno),
                                    root_cause=(
                                        "Secrets committed in source code can leak "
                                        "via repository history."
                                    ),
                                    verification_evidence=(
                                        f"AST Assign to sensitive name '{target.id}'"
                                    ),
                                    suggested_fix=(
                                        "Load credential from env vars or a secret manager."
                                    ),
                                )
                            )

    return findings


_JS_SECURITY_PATTERNS: list[tuple[re.Pattern[str], str, str, str]] = [
    (
        re.compile(r"\beval\s*\("),
        "Dynamic code execution via eval()",
        "high",
        "Avoid eval(); parse structured data with JSON.parse().",
    ),
    (
        re.compile(r"\.innerHTML\s*=|dangerouslySetInnerHTML"),
        "Potential DOM XSS sink",
        "medium",
        "Sanitize untrusted HTML or render text nodes safely.",
    ),
    (
        re.compile(r"child_process\.exec\s*\("),
        "Shell execution via child_process.exec()",
        "high",
        "Use execFile() or spawn() with explicit argument arrays.",
    ),
]


def analyze_js_ts_file(file_path: str, content: str) -> list[StaticFinding]:
    """Run deterministic regex security checks on JavaScript/TypeScript files."""
    findings: list[StaticFinding] = []
    for line_no, line in enumerate(content.splitlines(), start=1):
        for pattern, title, severity, fix in _JS_SECURITY_PATTERNS:
            if pattern.search(line):
                findings.append(
                    StaticFinding(
                        title=title,
                        severity=severity,
                        confidence="suspected",
                        category="security",
                        file_path=file_path,
                        start_line=line_no,
                        end_line=line_no,
                        code_snippet=line.strip()[:300],
                        root_cause=f"Static pattern matched '{pattern.pattern}' on line {line_no}.",
                        verification_evidence=f"Regex match in {file_path}:{line_no}",
                        suggested_fix=fix,
                    )
                )
    return findings


def run_static_analysis(files: list[tuple[str, str, str]]) -> list[StaticFinding]:
    """Run deterministic static checks across a list of (file_path, language, content)."""
    all_findings: list[StaticFinding] = []
    for file_path, language, content in files:
        if language == "Python":
            all_findings.extend(analyze_python_file(file_path, content))
        elif language in {"JavaScript", "TypeScript"}:
            all_findings.extend(analyze_js_ts_file(file_path, content))
    return all_findings
