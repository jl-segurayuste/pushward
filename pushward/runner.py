from __future__ import annotations

import tempfile
import traceback
from importlib.metadata import entry_points
from pathlib import Path

from pushward.plugin import Check, CheckResult
from pushward.scanner import list_files, materialize_staged

ENTRY_POINT_GROUP = "pushward.checks"


def discover_checks() -> dict[str, type[Check]]:
    found: dict[str, type[Check]] = {}
    for ep in entry_points(group=ENTRY_POINT_GROUP):
        found[ep.name] = ep.load()
    return found


def run_checks(
    repo_path: Path,
    *,
    staged: bool = False,
    files: list[Path] | None = None,
    only: set[str] | None = None,
    skip: set[str] | None = None,
) -> list[CheckResult]:
    checks = discover_checks()
    names = set(checks) if only is None else (set(checks) & only)
    if skip:
        names -= skip

    if files is None and staged:
        with tempfile.TemporaryDirectory(prefix="pushward-") as tmp:
            root = Path(tmp)
            return _run(checks, names, materialize_staged(repo_path, root), root)
    return _run(checks, names, list_files(repo_path) if files is None else files, repo_path)


def _run(checks: dict[str, type[Check]], names: set[str], files: list[Path], repo_path: Path) -> list[CheckResult]:
    results = []
    for name in sorted(names):
        try:
            result = checks[name]().run(files, repo_path)
        except Exception as exc:  # noqa: BLE001 -- aislar un check roto del resto de la ejecución
            result = CheckResult(
                check_name=name,
                summary=f"El check falló al ejecutarse: {exc}",
                error=traceback.format_exc(),
            )
        results.append(result)
    return results
