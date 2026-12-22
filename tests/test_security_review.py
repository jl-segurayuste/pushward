import os
import subprocess
import time

import pytest

from pushward import hook
from pushward.checks.secrets import SecretsCheck
from pushward.checks.sensitive_filenames import SensitiveFilenamesCheck
from pushward.cli import main
from pushward.scanner import read_text

KEY = "AKIA" + "ABCDEFGHIJKLMNOP"


def git(cwd, *args, **kw):
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, check=kw.pop("check", True),
        capture_output=True, text=True, **kw,
    )


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "repo"
    path.mkdir()
    git(path, "init", "-q")
    return path


def scan(path, *args):
    return main(["scan", str(path), "--fail-on", "high", *args])


def test_carpeta_que_no_es_repo_no_sale_como_limpia(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    (tmp_path / "x").write_text(KEY)
    assert scan(tmp_path) == 2


def test_check_desconocido(repo):
    assert scan(repo, "--only", "secretos") == 2


def test_staged_revisa_lo_que_se_va_a_commitear(repo):
    f = repo / "s.txt"
    f.write_text(KEY)
    git(repo, "add", "-A")
    f.write_text("limpio")
    assert scan(repo, "--staged") == 1
    git(repo, "add", "-A")
    f.write_text(KEY)
    assert scan(repo, "--staged") == 0


def test_staged_renombrado_y_modificado(repo):
    text = "\n".join(map(str, range(100)))
    (repo / "viejo").write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "a")
    git(repo, "mv", "viejo", "nuevo")
    (repo / "nuevo").write_text(f"{text}\n{KEY}")
    git(repo, "add", "-A")
    assert scan(repo, "--staged") == 1


@pytest.mark.parametrize("name", [b"a\tb", b'a"b', b"a\nb", b"*", b"\xff\xfe"])
def test_nombres_raros(repo, name, capsys):
    with open(os.fsencode(repo) + b"/" + name, "w") as f:
        f.write(KEY)
    git(repo, "add", "-A")
    assert scan(repo) == 1
    assert scan(repo, "--staged") == 1


def test_no_sigue_enlaces(repo):
    (repo / "z").symlink_to("/dev/zero")
    git(repo, "add", "-A")
    assert scan(repo) == 0


def test_no_ejecuta_el_fsmonitor_del_repo_analizado(repo, tmp_path):
    (repo / "x").write_text("x")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "x")
    git(repo, "config", "core.fsmonitor", f"touch {tmp_path}/ejecutado; false")
    scan(repo)
    scan(repo, "--staged")
    hook.install(repo)
    assert not (tmp_path / "ejecutado").exists()


def _push(repo, remote, head):
    import io
    import sys

    line = f"refs/heads/m {head} refs/heads/m {'0' * 40}\n"
    old, sys.stdin = sys.stdin, io.StringIO(line)
    try:
        return main(["pre-push-hook", remote, "url"])
    finally:
        sys.stdin = old


def test_lo_ya_subido_a_otro_remoto_tambien_se_revisa(repo, tmp_path, monkeypatch):
    (repo / "s").write_text(KEY)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "s")
    for name in ("privado", "publico"):
        git(tmp_path, "init", "-q", "--bare", name)
        git(repo, "remote", "add", name, str(tmp_path / name))
    git(repo, "push", "-q", "privado", "HEAD:refs/heads/m")
    head = git(repo, "rev-parse", "HEAD").stdout.strip()
    monkeypatch.chdir(repo)
    assert _push(repo, "publico", head) == 1
    assert _push(repo, "privado", head) == 0


def test_mensaje_del_commit(repo, monkeypatch, capsys):
    (repo / "s").write_text("x")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", f"clave {KEY}")
    monkeypatch.chdir(repo)
    assert _push(repo, "publico", git(repo, "rev-parse", "HEAD").stdout.strip()) == 1
    assert "mensaje del commit" in capsys.readouterr().out


def test_hook_donde_git_lo_busca(repo, tmp_path):
    git(repo, "commit", "--allow-empty", "-qm", "x")
    git(repo, "worktree", "add", "-q", str(tmp_path / "wt"))
    assert hook.install(tmp_path / "wt") == repo / ".git/hooks/pre-push"
    git(repo, "config", "core.hooksPath", "mis-hooks")
    assert hook.install(repo) == repo / "mis-hooks/pre-push"
    assert '"$@"' in (repo / "mis-hooks/pre-push").read_text()


def test_hook_fuera_de_un_repo(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    assert main(["install-hook", str(tmp_path)]) == 1
    assert main(["uninstall-hook", str(tmp_path)]) == 1


def test_utf16(tmp_path):
    p = tmp_path / "ps.txt"
    p.write_text(KEY, encoding="utf-16")
    assert read_text(p) == KEY


def _secrets(tmp_path, text, name="f.txt"):
    p = tmp_path / name
    p.write_text(text)
    return SecretsCheck().run([p], tmp_path).findings


@pytest.mark.parametrize("text", [
    "glpat-" + "a" * 20, "AIza" + "b" * 35, "sk_" + "live_" + "c" * 24, "npm_" + "d" * 36, "hf_" + "e" * 34,
    "12345678:AA" + "f" * 33, "postgres://app:" + "s3cretisimo@db.local/x",
    "client-secret: abcdef12", "- password: abcdef12", "ENV DB_PASSWORD=abcdef12",
])
def test_mas_tipos_de_secreto(tmp_path, text):
    assert _secrets(tmp_path, text)


@pytest.mark.parametrize("text", [
    "postgres://app:${CLAVE}@db/x", "postgres://postgres:postgres@db/x", "https://example.com:8080/a@b",
    "password = cfg.smtp_password",
])
def test_no_son_secretos(tmp_path, text):
    assert not _secrets(tmp_path, text)


def test_valor_con_puntos_en_un_env(tmp_path):
    assert _secrets(tmp_path, "API_TOKEN=abc.def.ghi", ".env")


@pytest.mark.parametrize("text", [" " * 200_000, "-eyJaaaaaaaaaaa" * 8000, "a" * 300_000, "a://" * 50_000])
def test_lineas_largas_no_lo_cuelgan(tmp_path, text):
    start = time.monotonic()
    _secrets(tmp_path, text)
    assert time.monotonic() - start < 15


def test_nombres_sensibles_como_palabra(tmp_path):
    names = ["ingenieria.pdf", "midnight.pdf", "mi_dni.pdf", "cv.pdf", "CV-2026.docx"]
    found = SensitiveFilenamesCheck().run([tmp_path / n for n in names], tmp_path).findings
    assert [f.path for f in found] == names[2:]
