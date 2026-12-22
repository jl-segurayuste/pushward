# Cambios

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/); versiones según
[SemVer](https://semver.org/lang/es/). Cada versión publicada tiene su etiqueta `vX.Y.Z` y su
release en GitHub; desde la 0.2.6, también su paquete en PyPI. Las versiones anteriores a la
0.2.4 no tienen etiqueta: se publicaron solo en la rama principal.

## [0.3.0] — 2026-12-22

### Seguridad
- Analizar un repo ajeno podía ejecutar un programa elegido en su `.git/config`
  (`core.fsmonitor`). Ahora se anula en todas las llamadas a git.
- El hook daba por revisados los commits que ya estaban en **cualquier** remoto: algo subido antes a
  uno privado se publicaba después en uno público sin mirarlo. Ahora solo descuenta los del remoto
  al que se sube. **Hay que volver a ejecutar `pushward install-hook`** en los repos donde ya estaba.
- `scan` salía con código 0 y «0 hallazgos» si la carpeta no era un repo de git o git fallaba, y
  con `--only`/`--skip` mal escritos. Ahora sale con 2.
- `scan --staged` leía el fichero del árbol de trabajo en vez de lo que hay en stage, y se saltaba
  los ficheros renombrados y modificados a la vez.
- Se saltaban los ficheros con tabuladores, comillas o saltos de línea en el nombre, los que están
  en UTF-16 (los que crea `>` en PowerShell) y, en el hook, los nombres sensibles cuyo contenido ya
  se había visto con otro nombre.
- El hook se instalaba en `.git/hooks` aunque git use otra carpeta (`core.hooksPath`, worktrees,
  submódulos): no llegaba a ejecutarse.
- Una línea muy larga de espacios o un enlace a `/dev/zero` dejaban el análisis colgado.
- Los nombres y textos de ficheros ajenos se escapan al mostrarlos: podían llevar secuencias que
  borran líneas de la terminal y esconder un hallazgo.

### Añadido
- El hook revisa también el mensaje de cada commit.
- Tokens de GitLab, Google, Stripe, npm, PyPI, Hugging Face y bots de Telegram, contraseñas dentro
  de una URL (`postgres://usuario:clave@…`) y asignaciones con guiones (`client-secret:`), en listas
  YAML y en `ENV`/`ARG` de un Dockerfile.

### Corregido
- `sensitive_filenames` ya no marca «ingenieria.pdf» por contener «nie».

## [0.2.7] — 2026-12-10

### Corregido
- `scan`, `install-hook` y `uninstall-hook` salen con código 2 y un mensaje claro por stderr
  si la ruta no existe o no es un directorio. Antes terminaban con una traza de Python.

### Interno
- CI: comprobación de tipos con mypy y cobertura mínima en todos los jobs de tests.

## [0.2.6] — 2026-12-02

### Añadido
- Publicado en PyPI: `pipx install pushward` o `pip install pushward`.
- Política de seguridad (`SECURITY.md`) con aviso privado de vulnerabilidades.

### Interno
- Licencia declarada en formato SPDX y CI con Python 3.15.
- El CI mide la cobertura de tests (ramas incluidas) y exige un mínimo; permisos mínimos del token.

## [0.2.5] — 2026-11-30

### Añadido
- Opción `--version`.

## [0.2.4] — 2026-11-30

### Añadido
- Captura de la salida en el README.

### Corregido
- La watchlist ignora las tildes: «Laura Gómez» también encuentra `laura.gomez`.
- Los nombres de fichero sensibles ya no muestran la ruta repetida.

### Interno
- Los valores de prueba de claves de los tests se montan por partes, para que el escaneo de
  secretos de GitHub no los tome por reales.

## 0.2.3 — 2026-11-04

### Cambiado
- Si un check no se puede ejecutar, la salida es 2 (análisis incompleto) en vez de pasar por verde.

## 0.2.2 — 2026-11-04

### Corregido
- Watchlist: al añadir o quitar entradas ya no se pegan líneas ni se borran comentarios; el
  fichero se guarda con permisos 0600 y se admiten entradas con símbolos en los bordes.
- `dni_pattern` detecta también los DNI escritos con puntos o pegados a un `_`.

## 0.2.1 — 2026-11-04

### Corregido
- Los ficheros con nombres no ASCII (tildes, eñes) se saltaban en silencio: git escapaba la ruta.
  Ahora se usa `core.quotePath=false`.

## 0.2.0 — 2026-11-04

### Añadido
- Mecanismo `.pushwardignore` para excluir rutas (por ejemplo, fixtures de test con valores que
  parecen secretos a propósito).
- `secrets`: claves `sk-proj-`/`sk-ant-`, `github_pat_`, `ASIA` de AWS, `xoxe-` de Slack y claves
  privadas cifradas y PGP; asignaciones con `export`, `const`/`let`/`var`, `$variable` y claves JSON.

### Cambiado
- El hook pre-push revisa el contenido de los commits que se suben, no el árbol de trabajo: un
  secreto subido en un commit y quitado en el siguiente ya no pasa.
- Si git no puede calcular el rango del push (por ejemplo, un `push --force`), revisa lo que no
  está en ningún remoto y, si eso también falla, bloquea en vez de dejar pasar. También bloquea si
  un check falla al ejecutarse.

### Corregido
- El hook pre-push original (`scan --staged`) no veía nada: en ese momento el índice ya está vacío.
  Ahora hay un subcomando `pre-push-hook` que lee de stdin el rango que git va a subir.
- `secrets`: falsos positivos con `kwarg=atributo` y llamadas a funciones; no detectaba
  anotaciones de tipo ni asignaciones por subíndice.
- `dni_pattern`: falso positivo con las fracciones de segundo de las marcas de tiempo ISO 8601.
- Los ficheros que no son UTF-8 (un `.env` en Latin-1) ya no se saltan.

## 0.1.0 — 2026-07-25

### Añadido
- Primera versión: escáner pre-commit/pre-push de secretos y datos reales (IPs privadas, DNI/NIE,
  nombres y entidades de una watchlist propia y nombres de fichero sensibles), con arquitectura
  de plugins (entry points).

[0.3.0]: https://github.com/jl-segurayuste/pushward/releases/tag/v0.3.0
[0.2.7]: https://github.com/jl-segurayuste/pushward/releases/tag/v0.2.7
[0.2.6]: https://github.com/jl-segurayuste/pushward/releases/tag/v0.2.6
[0.2.5]: https://github.com/jl-segurayuste/pushward/releases/tag/v0.2.5
[0.2.4]: https://github.com/jl-segurayuste/pushward/releases/tag/v0.2.4
