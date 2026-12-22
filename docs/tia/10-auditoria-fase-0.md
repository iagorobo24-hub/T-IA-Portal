# 10 — Auditoría Fase 0: baseline, matriz y defectos medidos

> Fecha: 2026-11-04 · Rama `feat/cli-anything` · HEAD `4c80cf0` · Host: **EQUIPO_LOCAL_ANONIMIZADO**
> Reproducible con: `tests/audit_roster.py` + `pytest tests -q` (ver §4).

## 1. Estado Git (verificado, no supuesto)

| Dato | Valor |
|---|---|
| Rama | `feat/cli-anything` |
| HEAD | `4c80cf0 feat(cli): plano de control por dominios con registro y evidencia` |
| Commit base | `74ac3a0` (v0.1) y `3cd2bd6` en `master` |
| Worktrees | `TIA-Claude` (`master`, 3cd2bd6) y `TIA-Claude-cli-anything` (esta rama) |
| Remoto | `origin` = `github.com/iagorobo24-hub/T-IA-Portal-ARCHIVE-REDACTED.git` |
| Modificados / sin seguimiento | **ninguno** antes de esta auditoría |
| Stash | vacío |
| Ignorados | `.venv/`, `__pycache__/`, `*.egg-info`, `.pytest_cache`, `70-runs/`, `30-tools/mcp/*/bin/` |

`master` no se tocó. No hay procesos de TIA Portal ni de otros agentes interrumpidos.

## 2. Entorno real del host

| Comprobación | Resultado |
|---|---|
| `hostname` | `EQUIPO_LOCAL_ANONIMIZADO` → **es la máquina de referencia**, no un portátil sin TIA |
| TIA Portal instalado | `Portal V19`, `Portal V20` (+ `PLCSIM_V19`, `PLCSIM_V20`, Project Server, Unified Station Configurator) |
| Binarios MCP en este worktree | **ausentes**: `30-tools/mcp/*/bin/` está gitignored |
| Binarios MCP en `master` | presentes: `tia-inspect` (398 KB, 28-sep) y `tia-create` (1,9 MB, 25-sep) |
| Python | 3.12.10 en `.venv` local; `pip check` → sin conflictos |
| Versión del paquete | `0.1.0` en `pyproject.toml` y `CLIENT_INFO` (**obsoleta**: el código ya es v0.2) |

Consecuencia: **la Fase 4 es viable en esta máquina**, pero antes hay que resolver de dónde toma el CLI
los ejecutables (copiar, enlazar o parametrizar `servers.json`), sin modificar la instalación de TIA.

## 3. Matriz de capacidades (medida, no estimada)

Cruce del registro con los rosters y esquemas reales (`tests/audit_roster.py`):

| Métrica | Valor |
|---|---|
| Verbos declarados | 79 |
| Con herramienta existente en el roster real | **79 / 79** (nada inventado) |
| Con argumentos conformes al esquema real | **46** |
| Sin esquema en el volcado (no comprobable offline) | 17 |
| **Con argumentos discrepantes** | **16** |
| Roster `tia-inspect` (write) | 84 herramientas |
| Roster `tia-create full` | 223 herramientas |
| Solape entre ambos servidores | 28 herramientas |
| Esquemas de entrada disponibles | 222 |

### Defectos de argumentos (bloqueantes para uso real)

| Verbo | Declarado | Esquema real exige |
|---|---|---|
| `device tree` | `devicePath` | `deviceItemPath` |
| `device io` | `devicePath` | `deviceItemPath` |
| `device network` | `devicePath` | `deviceItemPath` |
| `device add` | `catalogPath` | `deviceName`, `preferredMlfb`, `preferredVersion` |
| `device plug` | `devicePath`, `slot` | `deviceItemPath`, `orderNumber` |
| `device subnet` | `name` | `anchorDeviceItemPath`, `subnetName`, `subnetType` |
| `software build-import` | `importPath` | `json`, `kind` |
| `block import` | — | `groupPath` (requerido) |
| `tag import` | — | `folderPath` (requerido) |
| `type import` | — | `groupPath` (requerido) |
| `hmi import-screen` | — | `folderPath` (requerido) |
| `watch modify` | `watchTableName` | `tableName`, `address`, `modifyValue` |
| `xref trace-tag` | `tagName` | `tag` |
| `library probe-global` | — | `libraryPath` |
| `library import-mastercopy` | `softwarePath`, `name` | `libraryPath`, `masterCopyName`, `hmiSoftwarePath`, `screenName` |
| `tech export` | `name` | `toName` |

Los 17 sin esquema son herramientas de `tia-inspect` que no estaban en el volcado (`GetBlockSource`,
`GetTags`, `CreateTag`, `WhereUsed`…). No son defectos: son **deuda de verificación**.

## 4. Baseline reproducible

```bash
cd 30-tools/cli/agent-harness
./.venv/Scripts/python.exe -m pytest tests -q        # 44 passed
cd ../..
./30-tools/cli/agent-harness/.venv/Scripts/python.exe 30-tools/cli/agent-harness/tests/audit_roster.py
```

Resultado de tests: **44 passed** (contrato, compuertas, binding, apply/verify, export/deriva, daemon).
Ningún test toca TIA Portal: todos usan el motor sintético o un servidor MCP de prueba.

## 5. Inventario de defectos y riesgos (priorizado)

| # | Severidad | Defecto | Evidencia |
|---|---|---|---|
| D1 | **Crítica** | `--server inspect\|create` no resuelve: `servers.json` usa `tia-inspect`/`tia-create`. El transporte real muere en `doctor` con "no está en servers.json". | `tia --transport stdio --server inspect doctor` → `ok:false` |
| D2 | **Crítica** | 16 verbos con argumentos incorrectos (§3): fallarían contra el servidor real. | `audit_roster.py` |
| D3 | **Crítica** | Binarios MCP ausentes en el worktree (gitignored); el CLI no avisa de forma accionable ni busca alternativas. | `ls 30-tools/mcp/*/bin` |
| D4 | Alta | `tia call` clasifica mutaciones por subcadena del nombre: `GoOnline`/`StartCpu`-like no se detectan, y `--apply` salta backup y compuerta online por completo. | `MUTATING_TOOL_MARKERS` + `call_tool` |
| D5 | Alta | `verified:true` significa "nombre presente", no "firma conforme"; la doc lo presentaba como firma. | doc 09 §3 (corregido) |
| D6 | Media | Versión `0.1.0` en `pyproject`/`CLIENT_INFO`, aunque el código es v0.2. | `grep 0.1.0` |
| D7 | Media | `default_transport()` muerta y contradice el default `auto` del CLI. | sin usos |
| D8 | Baja | Docstring de `MockTiaBackend` dice "en memoria" pero persiste en disco. | `tia_backend.py` |
| D9 | Baja | Cita errónea del roster en ADR-021 (ruta inexistente). | corregida en esta fase |

## 6. Contradicciones arquitectónicas detectadas

1. **Dos fuentes de verdad de seguridad**: los verbos tienen `level` en el registro, pero `call` no lo
   usa; usa nombres. La misma operación tiene protección distinta según la puerta de entrada.
2. **`verified` sin definición operativa** hasta hoy (nombre ≠ firma). Ya acotado en doc 09.
3. **`servers.json` es la fuente de verdad del repo, pero el CLI tiene su propio enum** `inspect|create`
   (D1). Debe leer el manifiesto y validar contra él.

## 7. Criterio de cierre de Fase 0

- [x] Estado Git verificado y registrado.
- [x] Matriz de capacidades medida contra rosters/esquemas reales.
- [x] Tests offline ejecutados y verdes (44).
- [x] Defectos priorizados con evidencia reproducible.
- [x] Baseline documentado.
- [x] Nada modificado fuera de `feat/cli-anything`; `master` intacto.

## 8. Fase 1 preparada (no ejecutada)

Orden propuesto, todo offline hasta la Fase 4:

1. **D1**: `--server` acepta los nombres del manifiesto (`tia-inspect`, `tia-create`) y los alias
   cortos, resolviendo siempre por `servers.json`; error accionable si falta el binario (D3).
2. **D2**: corregir los 16 verbos con los esquemas reales; ampliar `audit_roster.py` a test que falle
   si un verbo no cumple su esquema (guardarraíl permanente).
3. **D2b**: para argumentos requeridos que no son flags naturales (`groupPath`, `folderPath`,
   `subnetType`…), añadir referencia al JSON crudo (`{@groupPath}`) en vez de inventar flags.
4. **D4 (preparación)**: extraer del roster la clasificación por efectos y sembrar
   `tool-effects.json`; la política completa se cierra en Fase 2.
5. **D6–D8**: versión 0.2.0 coherente, eliminar `default_transport`, docstrings ciertos.
6. Tests negativos: servidor inexistente, binario ausente, herramienta no clasificada, esquema
   incumplido.
