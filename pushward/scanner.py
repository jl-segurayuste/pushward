from __future__ import annotations

import os
import subprocess
from pathlib import Path

from pushward.ignorefile import is_ignored, load_patterns

# Árbol vacío de git -- objeto especial ya presente en cualquier repo, útil
# para diffear "todo lo que hay en <commit>" cuando no existe un punto de
# partida real (primer push de una rama nueva).
EMPTY_TREE_SHA = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
ZERO_OID = "0" * 40
# core.fsmonitor es un programa que git ejecuta al leer el índice, y lo elige el .git/config del
# repo analizado: sin anularlo, escanear un repo ajeno descargado ejecutaba su código.
GIT = ["git", "-c", "core.fsmonitor=false", "-c", "core.quotePath=false"]


class ScanError(RuntimeError):
    """No se pudo saber qué hay que revisar: no se debe dar por limpio."""

# Nombre con el que sale en el informe el mensaje de un commit
COMMIT_MESSAGE = "(mensaje del commit)"


def _git_name_only(repo_path: Path, cmd: list[str]) -> list[Path]:
    # -z: sin él, git entrecomilla los nombres con tabuladores o comillas y el fichero no se encontraba
    result = subprocess.run([*GIT, *cmd, "-z"], cwd=repo_path, capture_output=True, check=False)
    if result.returncode != 0:
        raise ScanError(f"git {cmd[0]} falló: {result.stderr.decode(errors='replace').strip()}")
    patterns = load_patterns(repo_path)
    names = os.fsdecode(result.stdout).split("\0")
    return [repo_path / name for name in names if name and not is_ignored(name, patterns)]


def list_files(repo_path: Path, *, staged: bool = False) -> list[Path]:
    """Ficheros a escanear: `git ls-files` (todo el árbol) o el diff en stage."""
    if staged:
        # --no-renames: un fichero renombrado y modificado contaba como «renombrado» y se saltaba
        cmd = ["diff", "--cached", "--no-renames", "--name-only", "--diff-filter=ACMT"]
    else:
        cmd = ["ls-files"]
    return _git_name_only(repo_path, cmd)


def materialize_staged(repo_path: Path, dest: Path) -> list[Path]:
    """Copia en `dest` lo que hay en stage, que es lo que se va a commitear: el fichero del árbol
    de trabajo puede ser ya otro (el secreto borrado después del `git add`)."""
    names = [str(p.relative_to(repo_path)) for p in list_files(repo_path, staged=True)]
    wanted = []
    for name in names:
        out = _git(repo_path, "ls-files", "--stage", "-z", "--", f":(literal){name}").stdout
        for entry in filter(None, out.split("\0")):
            mode, oid, _rest = entry.split(None, 2)
            if not mode.startswith("160000"):
                wanted.append((dest, name, oid))
    return _write_blobs(repo_path, wanted)


def diff_files(repo_path: Path, range_arg: str) -> list[Path]:
    """Ficheros tocados en un rango de commits, p.ej. "<remote_oid>..<local_oid>"
    -- lo que de verdad se necesita en un hook pre-push, donde el stage ya
    está vacío (el commit ya se hizo) y `list_files(staged=True)` no vería nada.
    """
    cmd = ["diff", "--no-renames", "--name-only", "--diff-filter=ACMT", range_arg]
    return _git_name_only(repo_path, cmd)


def _git(repo_path: Path, *args: str) -> subprocess.CompletedProcess[str]:
    # surrogateescape: un nombre de fichero que no sea UTF-8 no debe tumbar la revisión
    return subprocess.run([*GIT, *args], cwd=repo_path, capture_output=True, text=True,
                          encoding="utf-8", errors="surrogateescape", check=False)


def _object_exists(repo_path: Path, oid: str) -> bool:
    return _git(repo_path, "cat-file", "-e", f"{oid}^{{commit}}").returncode == 0


def commits_to_push(repo_path: Path, local_oid: str, remote_oid: str, remote: str | None = None) -> list[str]:
    """Commits que el push va a subir.

    Con el remoto conocido, `remote..local`. En una rama nueva, o si el remoto tiene un commit que
    aquí no está (otro empujó y ahora se hace `push --force`), los que no están ya en `remote`.
    Antes se descontaban los de cualquier remoto: un commit ya subido a uno privado se publicaba
    después en uno público sin revisar.
    """
    if remote_oid != ZERO_OID and _object_exists(repo_path, remote_oid):
        args = ["rev-list", f"{remote_oid}..{local_oid}"]
    else:
        args = ["rev-list", local_oid, "--not", f"--remotes={remote}" if remote else "--remotes"]
    result = _git(repo_path, *args)
    if result.returncode != 0:
        raise ScanError(f"git {' '.join(args)} falló: {result.stderr.strip()}")
    return result.stdout.split()


def _cat_blobs(repo_path: Path, oids: list[str]) -> dict[str, bytes]:
    if not oids:
        return {}
    proc = subprocess.run(
        [*GIT, "cat-file", "--batch"], cwd=repo_path, input="\n".join(oids).encode() + b"\n",
        capture_output=True, check=False,
    )
    if proc.returncode != 0:
        raise ScanError(f"git cat-file falló: {proc.stderr.decode(errors='replace').strip()}")
    out, pos, blobs = proc.stdout, 0, {}
    for oid in oids:
        nl = out.index(b"\n", pos)
        header = out[pos:nl].split()
        if len(header) != 3:
            raise ScanError(f"Objeto {oid} ilegible: {out[pos:nl].decode(errors='replace')}")
        size = int(header[2])
        blobs[oid] = out[nl + 1:nl + 1 + size]
        pos = nl + 1 + size + 1
    return blobs


def materialize_commits(repo_path: Path, commits: list[str], dest: Path) -> list[Path]:
    """Copia en `dest/<commit>/<ruta>` cada versión de fichero añadida o modificada en `commits`.

    El hook leía los ficheros del árbol de trabajo: un secreto subido en un commit y borrado en el
    siguiente, o ya quitado del árbol sin commitear, pasaba sin verse aunque sí viajaba en el push.
    """
    patterns = load_patterns(repo_path)
    wanted: list[tuple[Path, str, str]] = []
    seen: set[tuple[str, str]] = set()
    files = []
    for commit in commits:
        result = _git(repo_path, "diff-tree", "-r", "-m", "--root", "--no-commit-id",
                      "--no-renames", "--diff-filter=AMT", "-z", commit)
        if result.returncode != 0:
            raise ScanError(f"git diff-tree {commit} falló: {result.stderr.strip()}")
        parts = result.stdout.split("\0")
        for meta, path in zip(parts[0::2], parts[1::2], strict=False):
            fields = meta.split()
            if len(fields) < 5 or fields[1].startswith("160000"):  # submódulo: no es un fichero
                continue
            oid = fields[3]
            # También por ruta: con el mismo contenido en otro sitio, el nombre puede ser el problema
            if (oid, path) in seen or is_ignored(path, patterns):
                continue
            seen.add((oid, path))
            wanted.append((dest / commit[:12], path, oid))

        # El mensaje del commit también se publica
        message = _git(repo_path, "log", "-1", "--format=%B", commit).stdout
        target = dest / commit[:12] / COMMIT_MESSAGE
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(message, encoding="utf-8", errors="replace")
        files.append(target)

    return _write_blobs(repo_path, wanted) + files


def _write_blobs(repo_path: Path, wanted: list[tuple[Path, str, str]]) -> list[Path]:
    blobs = _cat_blobs(repo_path, list({oid for _, _, oid in wanted}))
    files = []
    for base, path, oid in wanted:
        target = base / path
        # Un árbol de git manipulado puede llevar rutas con `..`
        if ".." in Path(path).parts or Path(path).is_absolute():
            raise ScanError(f"ruta no válida en el repo: {path!r}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(blobs[oid])
        files.append(target)
    return files


def read_text(path: Path) -> str | None:
    """Lee un fichero como texto; None si no existe o es binario.

    Un fichero que no es UTF-8 (un .env guardado en Latin-1) se leía como binario y se saltaba
    entero; ahora solo se descartan los que tienen bytes nulos.
    """
    try:
        if path.is_symlink():
            return str(path.readlink())  # git guarda el destino; seguirlo podía acabar en /dev/zero
        if not path.is_file():
            return None
        raw = path.read_bytes()
    except OSError:
        return None
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):  # UTF-16: lo que escribe `>` en PowerShell 5
        return raw.decode("utf-16", errors="replace")
    if b"\0" in raw[:8192]:
        return None
    return raw.decode("utf-8", errors="replace")
