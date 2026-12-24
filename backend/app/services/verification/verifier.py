import tempfile
import time
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.analysis import (
    AgentExecutionLog,
    AnalysisSession,
    GeneratedTest,
    ProposedPatch,
    TestExecution,
)
from app.models.repository import Repository, RepositoryFile, RepositoryVersion
from app.models.user import User
from app.services.verification.diff_applier import (
    DiffApplicationError,
    apply_unified_diff,
    stage_repository_snapshot,
)
from app.services.verification.sandbox_runner import (
    BaseSandboxRunner,
    DockerSandboxRunner,
    SandboxExecutionResult,
)


def _load_snapshot_files(db: Session, version_id) -> list[tuple[str, str]]:
    rows = list(
        db.scalars(
            select(RepositoryFile).where(RepositoryFile.repository_version_id == version_id)
        ).all()
    )
    return [(r.file_path, r.content or "") for r in rows]


def _discover_test_targets(
    snapshot_files: list[tuple[str, str]],
    linked_tests: list[GeneratedTest],
) -> list[str]:
    targets: list[str] = []
    for fp, _ in snapshot_files:
        name = Path(fp).name
        if fp.endswith(".py") and (
            fp.startswith("tests/") or name.startswith("test_") or name.endswith("_test.py")
        ):
            targets.append(fp)
    for t in linked_tests:
        if t.test_file_path not in targets:
            targets.append(t.test_file_path)
    return targets


def execute_generated_test(
    db: Session,
    user: User,
    generated_test: GeneratedTest,
    version: RepositoryVersion,
    runner: BaseSandboxRunner | None = None,
) -> TestExecution:
    """Execute a GeneratedTest inside an ephemeral Docker sandbox and persist TestExecution."""
    active_runner = runner or DockerSandboxRunner()
    snapshot_files = _load_snapshot_files(db, version.id)
    if not snapshot_files:
        raise ValueError("Repository version has no stored source files to execute against.")

    with tempfile.TemporaryDirectory(prefix="stackmind_test_") as tmp_dir:
        workspace = Path(tmp_dir)
        stage_repository_snapshot(
            workspace,
            snapshot_files,
            extra_files=[(generated_test.test_file_path, generated_test.test_code)],
        )
        res = active_runner.run_pytest(workspace, [generated_test.test_file_path])

    execution = TestExecution(
        repository_version_id=version.id,
        generated_test_id=generated_test.id,
        proposed_patch_id=None,
        is_baseline=False,
        status=res.status,
        exit_code=res.exit_code,
        stdout=res.stdout,
        stderr=res.stderr,
        duration_ms=res.duration_ms,
        regression_detected=False,
    )
    db.add(execution)
    db.commit()
    db.refresh(execution)
    return execution


def verify_approved_patch(
    db: Session,
    user: User,
    repo: Repository,
    version: RepositoryVersion,
    patch: ProposedPatch,
    runner: BaseSandboxRunner | None = None,
) -> tuple[ProposedPatch, TestExecution, TestExecution | None, str]:
    """Run baseline + patched sandbox tests for an approved ProposedPatch and detect regressions."""
    if patch.approval_status != "approved":
        raise ValueError(
            "Human approval is required before verifying a patch "
            f"(current approval_status='{patch.approval_status}')."
        )

    active_runner = runner or DockerSandboxRunner()
    snapshot_files = _load_snapshot_files(db, version.id)
    if not snapshot_files:
        raise ValueError("Repository version has no stored source files to verify against.")

    linked_tests = list(
        db.scalars(
            select(GeneratedTest).where(
                (GeneratedTest.bug_finding_id == patch.bug_finding_id)
                | (GeneratedTest.session_id == patch.session_id)
            )
        ).all()
    )
    targets = _discover_test_targets(snapshot_files, linked_tests)
    if not targets:
        raise ValueError(
            "No pytest test files found in repository or linked generated tests to verify patch."
        )

    extra_tests = [(t.test_file_path, t.test_code) for t in linked_tests]
    settings = get_settings()
    overall_start = time.perf_counter()

    # 1. Baseline execution on unpatched code
    with tempfile.TemporaryDirectory(prefix="stackmind_base_") as base_tmp:
        base_ws = Path(base_tmp)
        stage_repository_snapshot(base_ws, snapshot_files, extra_files=extra_tests)
        base_res = active_runner.run_pytest(base_ws, targets)

    baseline_exec = TestExecution(
        repository_version_id=version.id,
        generated_test_id=linked_tests[0].id if linked_tests else None,
        proposed_patch_id=patch.id,
        is_baseline=True,
        status=base_res.status,
        exit_code=base_res.exit_code,
        stdout=base_res.stdout,
        stderr=base_res.stderr,
        duration_ms=base_res.duration_ms,
        regression_detected=False,
    )
    db.add(baseline_exec)

    # 2. Patched execution in fresh isolated workspace
    patch_apply_error: str | None = None
    patched_res: SandboxExecutionResult
    with tempfile.TemporaryDirectory(prefix="stackmind_patch_") as patch_tmp:
        patch_ws = Path(patch_tmp)
        stage_repository_snapshot(patch_ws, snapshot_files, extra_files=extra_tests)
        try:
            apply_unified_diff(patch_ws, patch.unified_diff)
            patched_res = active_runner.run_pytest(patch_ws, targets)
        except DiffApplicationError as exc:
            patch_apply_error = str(exc)
            patched_res = SandboxExecutionResult(
                status="error",
                exit_code=None,
                stdout="",
                stderr=patch_apply_error,
                duration_ms=0,
                command=[],
            )

    # 3. Deterministic regression comparison (VerificationAgent)
    baseline_passed = base_res.status == "passed"
    patched_passed = patched_res.status == "passed"
    regression_detected = baseline_passed and not patched_passed

    if patched_passed:
        patch.verification_status = "passed"
        summary = (
            f"Patch verified cleanly in isolated Docker sandbox across {len(targets)} test file(s) "
            f"(baseline={base_res.status}, patched=passed)."
        )
    else:
        patch.verification_status = "failed"
        if regression_detected:
            summary = (
                "Regression detected: baseline tests passed before the patch, "
                f"but patched execution exited with status='{patched_res.status}'."
            )
        elif patch_apply_error:
            summary = f"Patch could not be applied cleanly: {patch_apply_error}"
        else:
            summary = (
                f"Patch verification failed (baseline={base_res.status}, "
                f"patched={patched_res.status})."
            )

    patched_exec = TestExecution(
        repository_version_id=version.id,
        generated_test_id=linked_tests[0].id if linked_tests else None,
        proposed_patch_id=patch.id,
        is_baseline=False,
        status=patched_res.status,
        exit_code=patched_res.exit_code,
        stdout=patched_res.stdout,
        stderr=patched_res.stderr,
        duration_ms=patched_res.duration_ms,
        regression_detected=regression_detected,
    )
    db.add(patched_exec)

    total_ms = int((time.perf_counter() - overall_start) * 1000)
    session = AnalysisSession(
        repository_version_id=version.id,
        triggered_by=user.id,
        analysis_type="verification",
        commit_sha=version.commit_sha,
        model_provider="deterministic",
        model_name=settings.SANDBOX_DOCKER_IMAGE,
        retrieval_config={},
        experiment_metadata={
            "sandbox_image": settings.SANDBOX_DOCKER_IMAGE,
            "baseline_status": base_res.status,
            "patched_status": patched_res.status,
            "regression_detected": regression_detected,
            "targets": targets,
        },
        target_scope={"patch_id": str(patch.id), "files": patch.affected_files},
        status="completed",
        total_tokens=0,
        estimated_cost_usd=0.0,
        total_latency_ms=total_ms,
        summary=summary,
    )
    db.add(session)
    db.flush()

    db.add(
        AgentExecutionLog(
            session_id=session.id,
            agent_name="DockerSandboxRunner",
            step_order=1,
            model_name=settings.SANDBOX_DOCKER_IMAGE,
            input_summary={"targets": targets, "patch_id": str(patch.id)},
            output_summary={
                "baseline_status": base_res.status,
                "patched_status": patched_res.status,
            },
            prompt_tokens=0,
            completion_tokens=0,
            retrieval_latency_ms=0,
            latency_ms=base_res.duration_ms + patched_res.duration_ms,
            estimated_cost_usd=0.0,
            status="success" if patched_res.status != "error" else "error",
            error_detail=patch_apply_error,
        )
    )
    db.add(
        AgentExecutionLog(
            session_id=session.id,
            agent_name="VerificationAgent",
            step_order=2,
            model_name="deterministic-regression-check",
            input_summary={
                "baseline_exit_code": base_res.exit_code,
                "patched_exit_code": patched_res.exit_code,
            },
            output_summary={
                "verification_status": patch.verification_status,
                "regression_detected": regression_detected,
            },
            prompt_tokens=0,
            completion_tokens=0,
            retrieval_latency_ms=0,
            latency_ms=max(1, total_ms - base_res.duration_ms - patched_res.duration_ms),
            estimated_cost_usd=0.0,
            status="success",
            error_detail=None,
        )
    )

    db.commit()
    db.refresh(patch)
    db.refresh(baseline_exec)
    db.refresh(patched_exec)
    return patch, patched_exec, baseline_exec, summary
