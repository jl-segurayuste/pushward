from __future__ import annotations

import re
from pathlib import Path

from pushward.plugin import CheckResult, Finding
from pushward.scanner import read_text

_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    ("Clave privada (PEM)",
     re.compile(r"-----BEGIN (?:(?:RSA|EC|OPENSSH|DSA|ENCRYPTED|PGP) )?PRIVATE KEY(?: BLOCK)?-----"), "high"),
    ("AWS Access Key ID", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), "high"),
    ("Token de GitHub", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{60,})\b"), "high"),
    ("Token de Slack", re.compile(r"\bxox[baprse]-[A-Za-z0-9-]{10,}\b"), "high"),
    # Las claves actuales llevan prefijo con guiones (sk-proj-…, sk-ant-api03-…): el patrón antiguo
    # solo veía las sk-<alfanumérico> de antes.
    ("Clave de API de OpenAI/Anthropic",
     re.compile(r"\bsk-(?:(?:proj|svcacct|admin|ant-api\d+|ant-admin\d+)-)?[A-Za-z0-9_-]{20,}"), "high"),
    ("Token de GitLab", re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}"), "high"),
    ("Clave de API de Google", re.compile(r"\bAIza[A-Za-z0-9_-]{35}\b"), "high"),
    ("Clave de Stripe", re.compile(r"\b(?:sk|rk)_live_[A-Za-z0-9]{20,}\b"), "high"),
    ("Token de npm", re.compile(r"\bnpm_[A-Za-z0-9]{36}\b"), "high"),
    ("Token de PyPI", re.compile(r"\bpypi-AgEIcHlwaS5vcmc[A-Za-z0-9_-]{50,}"), "high"),
    ("Token de Hugging Face", re.compile(r"\bhf_[A-Za-z0-9]{34,}\b"), "high"),
    ("Token de bot de Telegram", re.compile(r"(?<!\d)\d{8,10}:AA[A-Za-z0-9_-]{33}(?![A-Za-z0-9_-])"), "high"),
    # postgres://usuario:clave@servidor. Sin variables (${X}, {x}, <clave>) ni clave igual al usuario.
    ("Contraseña en una URL",
     re.compile(r"\b[a-z][a-z0-9+]{1,20}://([^\s:/@'\"]{1,64}):(?!\1@)([^\s:/@'\"${}<>*%]{4,128})@[\w.-]"), "medium"),
    ("JWT", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"), "medium"),
]

_ASSIGNMENT = re.compile(
    r"""(?imx)
    ^\s*+(?:[{\[,]|-\s)?\s*+
    # export X=… (shell), const/let/var (JS), $x = … (PowerShell/PHP/Perl), "x": … (JSON)
    (?:(?:export|const|let|var|readonly|declare|local|my|ENV|ARG|set)\s+)?
    [$@]?["']?
    (?:
        [\w.-]*(?P<keyword>password|passwd|secret|api[_-]key|apikey|access[_-]key|private[_-]key|token)["']?
        |
        # dict["password"] = ..., os.environ['API_TOKEN'] = ... -- la clave va
        # entre corchetes y comillas, no como identificador suelto.
        [\w.]*\[\s*['"]\w*(?P<keyword_bracket>password|passwd|secret|api_key|apikey|token)\w*['"]\s*\]
    )
    \s*
    (?:
        # anotación de tipo de Python ("nombre: Tipo = valor") -- sin esto, el
        # separador esperado justo después de la palabra clave sería "str", no
        # "=", y la asignación entera pasaba desapercibida.
        :\s*[A-Za-z_][\w\[\], .]*\s*=
        |
        [:=]                      # asignación normal (YAML "clave: valor" / Python "clave = valor")
    )
    \s*
    (?:
        ['"](?P<quoted>[^'"]{6,})['"]   # valor entre comillas: literal, se acepta tal cual
        |
        (?P<unquoted>[^\s'"]{6,})       # sin comillas: se filtra abajo si tiene pinta de código
    )
    """
)
# Un valor sin comillas que contenga estos caracteres es casi siempre una
# referencia a otra variable/atributo o una llamada a función
# (`cfg.smtp_password`, `getpass.getpass(...)`), no un secreto literal.
_CODE_LIKE = re.compile(r"[.()\[\]{},;]")
_PLACEHOLDER_VALUES = {
    "changeme", "change_me", "your_password", "your-password", "xxxxx",
    "placeholder", "example", "todo", "fixme", "<password>", "<secret>",
    "your_token_here", "insert_here",
}


class SecretsCheck:
    """Claves privadas, tokens de alta confianza (AWS/GitHub/Slack/OpenAI/JWT) y asignaciones de credenciales en claro."""

    name = "secrets"

    def run(self, files: list[Path], repo_path: Path) -> CheckResult:
        findings: list[Finding] = []
        scanned = 0
        for path in files:
            text = read_text(path)
            if text is None:
                continue
            scanned += 1
            rel = str(path.relative_to(repo_path))

            for line_no, line in enumerate(text.splitlines(), start=1):
                for title, pattern, severity in _PATTERNS:
                    if pattern.search(line):
                        findings.append(
                            Finding(
                                severity=severity,
                                title=f"Posible secreto: {title}",
                                detail="Revisar y revocar si es real antes de publicar.",
                                path=rel,
                                line=line_no,
                            )
                        )

                m = _ASSIGNMENT.search(line)
                if m:
                    keyword = m.group("keyword") or m.group("keyword_bracket")
                    quoted, unquoted = m.group("quoted"), m.group("unquoted")
                    # En un .env no hay código: ahí `CLAVE=abc.def(1)` es el valor tal cual
                    if quoted is None and not path.name.startswith(".env") and _CODE_LIKE.search(unquoted):
                        value = None
                    else:
                        value = quoted if quoted is not None else unquoted
                    if value and value.lower() not in _PLACEHOLDER_VALUES and not value.startswith("{{"):
                        findings.append(
                            Finding(
                                severity="medium",
                                title=f"Asignación de credencial en claro ({keyword})",
                                detail="Heurística -- puede ser un valor de ejemplo/placeholder real.",
                                path=rel,
                                line=line_no,
                            )
                        )

        return CheckResult(
            check_name=self.name,
            summary=f"{scanned} fichero(s) analizados, {len(findings)} hallazgo(s).",
            findings=findings,
        )
