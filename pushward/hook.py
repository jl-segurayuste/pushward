from __future__ import annotations

import os
import subprocess
from pathlib import Path

from pushward.scanner import GIT

_HOOK_MARKER = "# installed-by: pushward"
_HOOK_TEMPLATE = f"""#!/bin/sh
{_HOOK_MARKER}
pushward pre-push-hook "$@"
exit $?
"""


class NotARepoError(RuntimeError):
    """La carpeta no es un repo de git."""


def hooks_dir(repo_path: Path) -> Path:
    """La carpeta que git usa de verdad: con `core.hooksPath`, o en un worktree o submódulo, no es
    `.git/hooks`, y el hook se instalaba donde nunca se ejecuta."""
    out = subprocess.run([*GIT, "rev-parse", "--git-path", "hooks"], cwd=repo_path, capture_output=True, check=False)
    if out.returncode != 0:
        raise NotARepoError(f"{repo_path} no es un repo de git.")
    return repo_path / os.fsdecode(out.stdout).rstrip("\n")


def install(repo_path: Path) -> Path:
    target = hooks_dir(repo_path) / "pre-push"
    if target.exists() and _HOOK_MARKER not in target.read_text(encoding="utf-8"):
        raise FileExistsError(
            f"{target} ya existe y no fue instalado por pushward -- no lo voy a sobreescribir."
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(_HOOK_TEMPLATE, encoding="utf-8")
    target.chmod(0o755)
    return target


def uninstall(repo_path: Path) -> bool:
    target = hooks_dir(repo_path) / "pre-push"
    if not target.exists() or _HOOK_MARKER not in target.read_text(encoding="utf-8"):
        return False
    target.unlink()
    return True
