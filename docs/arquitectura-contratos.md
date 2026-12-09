# Arquitectura contrastada y contratos — TIA Portal Agéntico

> **DOC-V2 D4 · 2026-11-12.** Referencia documental vigente **para comprender y mantener** la arquitectura observada en los dos worktrees de EQUIPO_LOCAL_ANONIMIZADO. Contrastada con código/manifiestos, **sin ejecutar TIA, MCP, HMI ni PLC durante D4**. No equivale a aceptación funcional. [Acta D4](auditoria-documental/D4.md) · [Índice general](README.md).

## 1. Mapa de capas y autoridad

~~~text
Usuario / agente (Claude Code · Codex · OpenCode)
   |--- AGENTS.md + SECURITY.md: política y límites
   |--- 10-kb/ y 20-standards/: conocimiento y convenciones
   |
   +--> CLI Python "tia" (en integración, NO publicado en este worktree)
   |        |--- tia_cli.py: comandos y JSON
   |        |--- capabilities.json + registry.py: verbos y roster
   |        |--- binding.py + session.py: destino y estado
   |        |--- gates.py: controles de seguridad
   |        +--- backend: MOCK | stdio | daemon local --+
   |                                                 |
   +--> scripts PowerShell y adaptadores --------------+--> MCP stdio
                                                      |
                               +----------------------+---------------------+
                               |                                            |
                        tia-inspect V20                              tia-create V20
                        lectura por defecto                         lite/full según uso
                               |                                            |
                               +---------------- Openness .NET ------------+
                                                      |
                                           TIA Portal Windows
                                                      |
                               proyecto autorizado / PLCSIM / HMI según caso
~~~

Este dibujo es **conceptual, no una prueba de ejecución**. No implica que cada comando pase por ambas rutas ni que un servidor exponga todas las herramientas. Los ejecutables V20 locales de los MCP son ignorados por Git y faltan en clones limpios ([D3](auditoria-documental/D3.md)).

| Componente | Papel y fuente de autoridad | Limitación |
|---|---|---|
| [AGENTS](../AGENTS.md), [SECURITY](../SECURITY.md) | Política del operador y límite público; no autoriza una mutación por leer una receta | Archivos protegidos con cambios ajenos; no editados en D4 |
| [README](../README.md), [índice](README.md), [CONTRIBUTING](../CONTRIBUTING.md) | Entrada, rutas de aprendizaje y mantenimiento | Documentación, no ejecutable |
| [Base de conocimiento](../10-kb/README.md), [estándares](../20-standards/README.md) | Procedimientos y convenciones | Cada afirmación de aceptación requiere evidencia y fecha |
| [`servers.json`](../30-tools/mcp/servers.json) | Configuración declarativa de nombres de servidor, versiones y perfiles | No es `tools/list` real |
| [`Sync-HarnessConfigs.ps1`](../30-tools/scripts/Sync-HarnessConfigs.ps1), [`Export-HarnessAdapter.ps1`](../30-tools/scripts/Export-HarnessAdapter.ps1) | Genera configuraciones por harness y máquina | Puede escribir archivos de configuración; no ejecutar sin verificar destino y concurrencia |
| `30-tools/cli/agent-harness/README.md` | Comandos, selección de tool, binding, compuertas, evidencia y backend mock/stdio/daemon | **Sin seguimiento Git en integración**; sí versionado en la rama CLI, que tiene modificaciones ajenas |
| [`tia-inspect`](../30-tools/mcp/tia-inspect/README.md), [`tia-create`](../30-tools/mcp/tia-create/README.md) | Servidores MCP que usan TIA Openness; allí se determina el roster realmente expuesto | Sus binarios compilados no están versionados |
| [`Invoke-McpToolSequence.ps1`](../30-tools/scripts/Invoke-McpToolSequence.ps1), [`Invoke-TiaWorkflow.ps1`](../30-tools/scripts/Invoke-TiaWorkflow.ps1) | Ruta PowerShell alternativa que comparte Openness/MCP | Sus compuertas son propias; no asumir que las del CLI cubren todas las rutas |
| [Núcleo portátil](../TIA-Claude_Portable/README-INSTALL.md) | Distribuye ejecutables y guías previamente empaquetados | D3 verificó integridad 345/345, no nueva instalación Siemens |

## 2. Contratos efectivos por capa

### Configuración y perfiles MCP

El manifiesto [`servers.json`](../30-tools/mcp/servers.json) declara **`read`: solo `tia-inspect`**, **`write`: `tia-inspect --isolated --fixture-root ... --allow-write`**, **`create`: `tia-create`** y **`full`: ambos servidores**. `write`, `create` y `full` requieren reconocimiento; `write`/`full` requieren fixture. El **perfil de configuración no certifica** ni sesión live ni permiso sobre PLC.

[`Sync-HarnessConfigs.ps1`](../30-tools/scripts/Sync-HarnessConfigs.ps1) usa `read` por defecto y genera `.mcp.json` + `servers.local.json` con rutas **absolutas**. [`Export-HarnessAdapter.ps1`](../30-tools/scripts/Export-HarnessAdapter.ps1) produce formatos para Claude Code, Codex y OpenCode; no inventar rutas de configuración de las aplicaciones. V20 está descrito en el manifiesto; V21 tiene `verified:false`. Consultar [guía D3](guia-inicio.md) antes de instalar.

### CLI, binding, transporte y evidencia

| Contrato | Fuente principal | Lo que se comprobó en código |
|---|---|---|
| Publicación/versión | `30-tools/cli/agent-harness/pyproject.toml` | `cli-anything-tia` 0.2.0, Python >=3.10, Click >=8; **no aparece en clon limpio de integración** |
| Verbos y dominios | `30-tools/cli/agent-harness/cli_anything/tia/capabilities.json` | **87 verbos / 14 dominios**, 22 `verified:true` y 65 false; niveles: 51 read, 27 write, 7 online, 2 danger |
| Descubrimiento/argumentos | `30-tools/cli/agent-harness/cli_anything/tia/core/registry.py` | Traduce a herramientas del **roster vivo** al conectar; resuelve placeholders y puede detectar deriva. 83 nombres distintos referenciados ≠ 83 disponibles |
| Identidad `softwarePath` | CLI local separado: `utils/binding.py`, `tia_cli.py` y `core/engine.py` | **Actualizado por C1 (13/11):** `--software` y bindings de sesión se revalidan; backend mock exige ruta tipada exacta; backend MCP real con `GetDevices.items` obliga a seleccionar proyecto y prueba `Doctor` + `GetProjectTree` + `GetSoftwareInfo`. Casos negativos y 184 tests mock PASS; **sin aceptación live**. [Acta C1](auditoria-documental/C1.md). |
| Persistencia de sesión | `30-tools/cli/agent-harness/cli_anything/tia/core/session.py` | `TIA_CLI_HOME` o `LOCALAPPDATA`; estado de proyecto, binding, backup, compilación y evidencia; no preserva el objeto Openness entre ejecuciones |
| Backend y daemon | `30-tools/cli/agent-harness/cli_anything/tia/utils/tia_backend.py`, `30-tools/cli/agent-harness/cli_anything/tia/utils/daemon.py` | MCP stdio hace `initialize`, `tools/list` y `tools/call`; daemon mantiene una sesión en `127.0.0.1` con lock/token; mock es sintético |
| Salida y códigos | `30-tools/cli/agent-harness/cli_anything/tia/tia_cli.py`, `30-tools/cli/agent-harness/cli_anything/tia/core/errors.py` | `--json`: sobre con `ok`/`data|error`/`meta`. Exit 0 éxito; 1 fallo, 2 uso, 3 gate, 4 transporte |
| Contrato de propuestas SCL | `30-tools/cli/agent-harness/cli_anything/tia/core/engine.py` | Compara proyecto, snapshot, bloque y hash; requiere fuente **SCL editable** y estado online conocido para escribir |

**Atención:** transporte por defecto CLI `auto`, **no** `mock`. Indicar `--transport mock` para tests aislados. El 13/11 C2 reprodujo `tia capabilities --help` con salida 1 (ayuda visible); `tia --help` salió 0 y `capabilities --check` en mock 0. El bug de salida pertenece al CLI, no a Siemens. [Matriz C2](auditoria-documental/C2-matriz-contratos.csv).

### Seguridad: ni un flag ni un roster son autorización

El `30-tools/cli/agent-harness/cli_anything/tia/core/gates.py` aplica una clasificación de herramientas procedente del registro; **herramientas desconocidas = danger**, bloqueadas. Sus niveles son:

| Nivel | Requisitos del CLI | Advertencia |
|---|---|---|
| `read` | Sin `--apply` | Verificar semántica real del tool del servidor |
| `write` | `--apply`, backup de ese proyecto y **offline verificado** | Además aplican las barreras del servidor/runner |
| `online` | `--apply` y `--confirm-online` | No autoriza operar sobre CPU física |
| `danger` | **Bloqueado por defecto** | `--confirm-hardware` no lo desbloquea |

**Prohibidas en este CLI:** `DownloadToPlc`, `GoOnline`, `GoOfflineAll` y `SetWatchTableModifyValue`, sin excepción por banderas de confirmación. No extrapolar estas prohibiciones a rutas MCP/PowerShell que no empleen ese código: sus propias protecciones también deben auditarse.

Los scripts tienen controles independientes: [`Invoke-McpToolSequence.ps1`](../30-tools/scripts/Invoke-McpToolSequence.ps1) sostiene una sesión MCP y lease; [`Assert-TiaFixtureManifest.ps1`](../30-tools/scripts/Assert-TiaFixtureManifest.ps1) exige fixture/backup separados, origen fuera del directorio y snapshots coherentes. [`Invoke-TiaWorkflow.ps1`](../30-tools/scripts/Invoke-TiaWorkflow.ps1) separa análisis, propuesta y aplicación. [Aplicación SCL](../30-tools/scripts/Invoke-TiaSclProposalApply.ps1) y [tags](../30-tools/scripts/Invoke-TiaTagProposalApply.ps1) hacen **preview por defecto**; `-Apply` exige perfil autorizado, fixture y verificaciones específicas.


**Actualización C2 (13/11/2026):** este documento conserva el contexto observado en D4. Los archivos C1 corregidos se encuentran **solo en el worktree `T-IA-Portal-cli-anything`**, rama `feat/cli-anything` (HEAD `d1db3c6` + cambios sin commit). La integración documental `T-IA-Portal` (HEAD `17e45c5`) **no lleva el fix en su commit**: no operar con ese clon suponiendo que dispone de la validación nueva. [Informe C2](auditoria-documental/C2.md).

**Versiones y pruebas:** V16 fuera de matriz y no verificada; V19 registrada sin aceptación global; V20 Update 7 constatada por D1 el 12/11 pero sin nueva sesión Siemens en C2; V21 no acreditada. WinCC Unified V20 instalado ≠ HMI verificada; PLCSIM Advanced V7 instalado ≠ permiso general para descarga. La frase histórica `PLCSIM: libre` en AGENTS no suprime autorizaciones de destino y compuertas.

## 3. Versiones y límites de uso

| Superficie | Observado | Lo que **no** demuestra |
|---|---|---|
| TIA/Openness | V20 Update 7 constatado en registro D1; manifest MCP V20 | Sesión nueva en D4; compatibilidad global de versiones/targets |
| V19 / V21 | V19 registrado; V21 no localizado en D1 y `verified:false` en manifest | Que V21 esté operativo o la rama soporte cualquier proyecto V19 |
| PLCSIM Advanced | V7 instalado en D1; [guía](../30-tools/plcsim/README.md) | Descarga y comportamiento de CPU/firmware concreto |
| WinCC Unified | Runtime **V20 instalado** en D1 | HMI compilada/ejecutada/aceptada: notas antiguas hablan de V19 |
| SCL/LAD/FBD | CLI `engine.py` solo aplica **SCL editable**; [recetas](../10-kb/20-recetas/README.md) describen otros lenguajes | Que poder leer/ver LAD/FBD sea poder editarlo por CLI |
| F/Safety, Know-how, hardware | AGENTS, SECURITY, CLI gates y scripts | Permiso para saltarse preflights o trabajar con CPU física |
| Aceptaciones históricas | [D1](auditoria-documental/D1-estado-contrastado.md): R28 dos bloques virtuales y P2-C escritura puntual | Aceptación general actual, HMI ni operación industrial |

**Niveles de evidencia:** `IMPLEMENTED_STATIC` demuestra estructura/código, `MOCK_VERIFIED` demuestra interfaz sintética, `REPORTED_LIVE` refiere informes anteriores con fecha y entorno, y `FUNCTIONAL_ACCEPTED` exige evidencia exacta de target/estímulos/resultado. **No promover** ninguna categoría automáticamente.

## 4. Diagramas, propuestas antiguas y estado de system-map

| Fuente | Estado editorial D4 |
|---|---|
| [`docs/img/arquitectura.svg`](img/arquitectura.svg) | **CONCEPTUAL**: muestra agentes → MCP → Openness, pero omite CLI/daemon y gates propios |
| [`docs/img/compuertas.svg`](img/compuertas.svg) | **CONCEPTUAL**: ciclo de ocho pasos; «exportar/commit» es meta, **no** operación automática ni aceptación |
| `docs/img/diagrama-sistema.svg` y `.html` del otro worktree CLI | **HISTÓRICO/LOCAL**, no versionados allí ni presentes en integración; muestran WinCC V19 y cifras/topología de un escenario fechado |
| [`00-meta/01-arquitectura.md`](../00-meta/01-arquitectura.md) | **PROPUESTA HISTÓRICA**: rutas antiguas y nombres de scripts planeados no deben tratarse como API actual |
| `INFORME_ARQUITECTURA_UNIFICADA.md` del otro worktree | **INFORME HISTÓRICO (2026-11-10)**, sin seguimiento Git y ausente de integración; orientativo, no fuente canónica de código |
| [`docs/system-map/README.md`](system-map/README.md) y [`manifest.yaml`](system-map/manifest.yaml) | **DRAFT**, no `active`: el README habla de exploración GitHub/cobertura desconocida, el manifest local dice working-tree/cobertura parcial/claims VERIFIED, y el manifest del otro worktree difiere. Gates: `MECHANICAL_GATE=UNAVAILABLE`, `SEMANTIC_AGENT_REVIEW=PENDING`, `RUNTIME=NOT RUN` |

**Decisión D4.01/D4.06:** esta página es la **referencia editorial para arquitectura observada**, con código y fuentes enlazados. No sobrescribir los documentos históricos/ajenos ni promocionar system-map a activo; la reconciliación de estados y evidencias por fecha pertenece también a D5.

## 5. Mapa de impacto y reproducción sin acceso live

El [mapa de impacto D4](auditoria-documental/D4-impacto.csv) indica dónde actualizar contrato, documentación, pruebas, adapters y diagramas si cambia una capa. La [matriz de contratos](auditoria-documental/D4-matriz-contratos.csv) contiene rutas y líneas de implementación para auditar cada afirmación. Los cambios de roster requieren `tools/list` del servidor exacto **cuando la conexión esté autorizada**; una cifra copiada a mano nunca es verdad independiente.

Ejemplo de **lectura offline** en PowerShell, desde un checkout que contenga CLI:

~~~powershell
$reg = Get-Content .\30-tools\cli\agent-harness\cli_anything\tia\capabilities.json -Raw | ConvertFrom-Json
$dominios = @($reg.domains.PSObject.Properties)
$verbos = @($dominios | ForEach-Object { $_.Value.verbs.PSObject.Properties })
$dominios.Count
$verbos.Count
@($verbos | Where-Object { $_.Value.verified -eq $true }).Count
~~~

**Esperado (catálogo local 2026-11-12): 14, 87, 22**. Esta consulta no ejecuta el CLI ni TIA, y esos flags **no significan** que 22 funcionalidades estén aceptadas live. Si el código o manifiesto cambia, regenerar el recuento y revisar rutas de impacto antes de actualizar la documentación.

**Criterio práctico de mantenimiento:** primero contrato propietario y pruebas, después esta referencia, índices, guías, ADR sucesor cuando proceda y diagramas con fecha. Nunca editar por rutina archivos protegidos de otros agentes ni rebajar barreras para que un test pase.
