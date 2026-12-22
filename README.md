# pushward

[![PyPI](https://img.shields.io/pypi/v/pushward.svg)](https://pypi.org/project/pushward/)
[![CI](https://github.com/jl-segurayuste/pushward/actions/workflows/ci.yml/badge.svg)](https://github.com/jl-segurayuste/pushward/actions/workflows/ci.yml)
[![Python 3.11–3.15](https://img.shields.io/badge/python-3.11%20%E2%80%93%203.15-blue.svg)](https://github.com/jl-segurayuste/pushward/blob/main/pyproject.toml)
[![Licencia MIT](https://img.shields.io/badge/licencia-MIT-green.svg)](https://github.com/jl-segurayuste/pushward/blob/main/LICENSE)

Escáner de secretos y datos reales antes de que lleguen a un repositorio —
pensado para engancharse como hook `pre-push`, no solo como auditoría puntual.

```
$ pushward scan .

pushward — /ruta/al/repo

── secrets ──────────────────────────────
  40 fichero(s) analizados, 1 hallazgo(s).
  [HIGH  ] Posible secreto: Clave privada (PEM) (deploy/id_rsa:1)
           Revisar y revocar si es real antes de publicar.

── watchlist ────────────────────────────
  3 entrada(s) en la watchlist, 40 fichero(s) analizados, 1 hallazgo(s).
  [HIGH  ] Entrada de watchlist encontrada: 'AcmeCorp' (docs/notas.md:12)

Total: 2 hallazgo(s) — 2 high
```

## Así se ve

![Salida de pushward sobre un proyecto de ejemplo](https://raw.githubusercontent.com/jl-segurayuste/pushward/main/docs/img/demo.svg)

<sub>Ejecución real sobre un repo de ejemplo con un DNI, una clave de AWS, una IP interna, un nombre de la watchlist y un PDF de nóminas (todos los datos son ficticios).</sub>

## Por qué existe

Los escáneres de secretos habituales (git-secrets, gitleaks...) casan patrones:
claves con forma de clave, tokens con forma de token. Pero la fuga más
frecuente en la práctica no tiene "forma" reconocible por regex — es una IP
interna real, el nombre de un cliente, el de un empleado, o un DNI de verdad
colado como "ejemplo". Ningún escáner por patrones puede distinguir eso de un
valor inventado, porque no sabe qué es real. `pushward` sí puede, porque tú se
lo dices una vez (la `watchlist`) y lo comprueba en todos tus repos, para
siempre.

## Instalación

Todavía no está en PyPI:

```bash
pipx install pushward    # recomendado para herramientas de línea de comandos
# o bien
pip install pushward
```

## Uso

```bash
pushward scan .                         # informe en consola
pushward scan . --staged                # solo lo que hay en stage (usado por el hook)
pushward scan . --json
pushward scan . --fail-on high          # código de salida 1 si hay algo "high"
                                        # código 2 si algún check no se pudo ejecutar (análisis incompleto)
                                        # o si la ruta no existe o no es un directorio
pushward list-checks

pushward install-hook .                 # instala un hook pre-push en este repo
pushward uninstall-hook .

pushward watchlist add "Nombre Real"    # nunca se commitea: vive en ~/.config/pushward/
pushward watchlist list
pushward watchlist remove "Nombre Real"
```

El hook `pre-push` revisa **el contenido de cada commit que se sube**, no el árbol de trabajo:
un secreto añadido en un commit y quitado en el siguiente también se ve (viaja en el historial).
Bloquea el push si hay algo `high`, si un check falla al ejecutarse o si no puede saber qué se va
a subir (por ejemplo, un `push --force` sobre un remoto con commits que no tienes: entonces revisa
todo lo que no esté ya en ese remoto). También revisa el mensaje de cada commit.

Si instalaste el hook con la 0.2.7 o anterior, vuelve a ejecutar `pushward install-hook .`: el nuevo
sabe a qué remoto subes, y lo que solo está en otro (uno privado, por ejemplo) también se revisa.

## Checks incluidos

| Check | Qué detecta |
|---|---|
| `secrets` | Claves privadas (también cifradas y PGP), tokens AWS/GitHub/GitLab/Google/Slack/Stripe/npm/PyPI/Hugging Face/Telegram/OpenAI/Anthropic, JWT, contraseñas en una URL, asignaciones de credenciales en claro (Python, YAML, `.env`, `export`, JS, PowerShell, JSON, Dockerfile) |
| `private_ips` | IPs de rangos privados (10.x, 172.16-31.x, 192.168.x) |
| `watchlist` | Nombres/empresas/dominios reales que tú has marcado como "nunca en un repo" |
| `dni_pattern` | DNI/NIE español con dígito de control válido (no marca placeholders tipo `12345678A`) |
| `sensitive_filenames` | Nombres de fichero (PDF/DOCX/XLSX) que sugieren contenido personal, sin abrir el contenido |

Ninguno ejecuta el código del repo analizado. Cada check es un plugin
independiente (`importlib.metadata.entry_points`, grupo `pushward.checks`) —
añadir uno nuevo no toca el núcleo.

## La watchlist

Vive fuera de cualquier repo, en `~/.config/pushward/watchlist.txt` —
justo porque el propio fichero contendría los nombres que quieres proteger,
así que no tiene sentido que viva dentro de un repo que podrías publicar.
Casa variantes de mayúsculas y separador (`Ruben.Blanco` == `ruben_blanco` ==
`RubenBlanco`) y sin tener en cuenta las tildes (`Laura Gómez` == `laura.gomez`),
con límites de palabra para no marcar falsos positivos como "AcmeCorp" dentro
de "consumo".

## Excluir ficheros del escaneo (.pushwardignore)

Una herramienta de seguridad necesariamente tiene, en sus propios tests,
fixtures que *parecen* secretos/DNI reales a propósito (para poder probar
que los detecta). Un `.pushwardignore` en la raíz del repo (una ruta o
patrón por línea, comentarios con `#`) excluye esos ficheros del escaneo
por completo:

```
tests/test_secrets.py
tests/test_dni_pattern.py
```

Úsalo para excepciones concretas y documentadas, no como atajo para ignorar
avisos reales.

## Desarrollo

```bash
pip install -e ".[dev]"
ruff check .
pytest
```

Ver [CONTRIBUTING.md](https://github.com/jl-segurayuste/pushward/blob/main/CONTRIBUTING.md) para añadir un check nuevo.
