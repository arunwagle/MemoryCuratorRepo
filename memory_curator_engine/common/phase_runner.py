"""Generic phase runner helpers."""

from __future__ import annotations

from pathlib import Path

from memory_curator_engine.common.config import Config, config_value
from memory_curator_engine.common.paths import resolve_project_path
from memory_curator_engine.common.phases import PhaseDefinition


def module_enabled(config: Config, phase: PhaseDefinition) -> bool:
    from ..inventory.report import parse_enabled

    key = f"modules.{phase.config_key}.enabled"
    return parse_enabled(config_value(config, key, False), key)


def ensure_workflow_dir(
    config: Config, project_root: Path, phase: PhaseDefinition
) -> Path:
    workflow_root = config_value(config, "project.workflow_root", "MemoryCurator")
    relative_dir = Path(phase.workflow_dir)
    if relative_dir.parts and relative_dir.parts[0] == "MemoryCurator":
        relative_dir = Path(*relative_dir.parts[1:])
    output_dir = resolve_project_path(project_root, Path(workflow_root) / relative_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir


def run_memory_phase(
    config: Config,
    project_root: Path,
    phase: PhaseDefinition,
    include_disabled: bool = False,
) -> tuple[bool, str]:
    if not module_enabled(config, phase) and not include_disabled:
        return (
            False,
            f"[{phase.command}] Skipped because modules.{phase.config_key}.enabled is no.",
        )

    output_dir = ensure_workflow_dir(
        config=config, project_root=project_root, phase=phase
    )
    from ..automatic import create
    from ..inventory.report import inventory_jobs_from_config

    scope = {"media-intelligence": "intelligence", "time-capsule": "capsule"}[
        phase.command
    ]
    count = 0
    for job in inventory_jobs_from_config(config, project_root):
        if not (job.enabled or include_disabled):
            continue
        create(job.input_dir, output_dir, stage="plan", only=scope)
        if scope == "capsule":
            create(job.input_dir, output_dir, stage="review", only=scope)
        count += 1
    return (
        bool(count),
        f"[{phase.command}] Prepared {count} private workspaces under {output_dir / '.hikes'}",
    )
