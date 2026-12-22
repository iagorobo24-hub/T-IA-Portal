<div align="center">

<img src="docs/img/banner.svg" alt="TIA-Claude: agentes de IA con freno para Siemens TIA Portal" width="100%">

<br>

![TIA Portal](https://img.shields.io/badge/TIA%20Portal-V20%20experimental-009999)
![Openness](https://img.shields.io/badge/API-Openness-0A9EDC)
![MCP](https://img.shields.io/badge/MCP-tia--inspect%20%2B%20tia--create-F5A623)
![PowerShell](https://img.shields.io/badge/scripts-PowerShell-5391FE?logo=powershell&logoColor=white)
![Licencia](https://img.shields.io/badge/licencia-MIT-green)
![Estado](https://img.shields.io/badge/estado-en%20construcci%C3%B3n-F5A623)
[![CI](https://github.com/iagorobo24-hub/T-IA-Portal/actions/workflows/ci.yml/badge.svg)](https://github.com/iagorobo24-hub/T-IA-Portal/actions/workflows/ci.yml)

**Un espacio de trabajo para que un agente de IA (Claude Code, Codex, OpenCode, Cursor...) opere Siemens TIA Portal**
con conocimiento del dominio, estándares de ingeniería y reglas duras de seguridad, a través de servidores MCP y la API Openness.
Es un proyecto personal de investigación sobre automatización industrial, **no un producto validado**.

[Qué hace](#qué-hace) ·
[Cómo funciona](#cómo-funciona) ·
[Estado](#estado-del-proyecto) ·
[Inicio rápido](#inicio-rápido) ·
[Límites](#límites-conocidos) ·
[Estructura](#estructura-del-proyecto) ·
[Guía de navegación por perfil](docs/README.md)

</div>

---

## Prueba rápida sin Siemens (modo MOCK)

**No necesitas TIA Portal, Openness, licencia Siemens ni un PLC** para probar el recorrido sintético. Se instala solo la CLI Python e inspecciona el proyecto ficticio. Una propuesta JSON se previsualiza sin ejecutarse y se comprueba que las variables permanecen intactas.

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install .\30-tools\cli\agent-harness
.\.venv\Scripts\python.exe .\50-examples\portfolio-mock\demo.py
~~~

El ejemplo informa explícitamente MOCK, tres bloques sintéticos y una propuesta sin aplicar (exit 3 esperado para la compuerta de preview). No se inicia un servidor Siemens, no se conecta a hardware ni se modifica un proyecto. Véase [recorrido reproducible](50-examples/portfolio-mock/README.md). Para pruebas de usuario y compatibilidad real, consulta los límites de la [guía de inicio](docs/guia-inicio.md).

## Qué hace

| | |
|---|---|
| 🧭 **Contrato para el agente** | [`AGENTS.md`](AGENTS.md) fija el orden de arranque, las reglas duras y cómo informar de lo verificado y lo no verificado. |
| 📚 **Base de conocimiento** | [`10-kb/`](10-kb/): cómo funciona Openness (rutas, límites, sesiones) y 31 recetas ([R01 a R31](10-kb/20-recetas/README.md)) con secuencia, verificación y modos de fallo. |
| 📏 **Estándares** | [`20-standards/`](20-standards/): nomenclatura, estilo SCL, estructura de proyecto y definición de «terminado». |
| 🧩 **Bloques SCL propios** | [`60-library/blocks/`](60-library/blocks/): motor, válvula, plantilla de secuencia, modos y alarma. |
| 🔌 **Dos servidores MCP** | `tia-inspect` (leer y exportar) y `tia-create` (crear), con perfiles `read`, `write`, `create` y `full`. Se compilan desde sus fuentes con `build.ps1` y parches propios. |
| **CLI experimental (MOCK)** | [CLI versionada](30-tools/cli/agent-harness/README.md), con registro de verbos, inspección y propuestas. El flujo mock puede usarse sin Siemens. La operación live sigue sin aceptación general de la CLI. |
| 🧪 **Pruebas y checks** | pruebas PowerShell en [`30-tools/tests/`](30-tools/tests/) y un runner, [`Run-WorkspaceChecks.ps1`](30-tools/scripts/Run-WorkspaceChecks.ps1). |
| 🎓 **Ejemplos** | [`50-examples/`](50-examples/): material propio y fichas de terceros; no se redistribuye código externo sin licencia acreditada. |

**Para quién es:** quien quiera experimentar con agentes de IA sobre TIA Portal y necesite una base prudente: lectura por defecto, escritura solo en copias desechables y cada resultado clasificado como verificado, supuesto, no verificado o bloqueado.

**Elige tu recorrido:** [ingeniería, usuario de agente, mantenimiento o auditoría](docs/README.md). Cada perfil dispone de enlaces a seguridad, primer uso, arquitectura y capacidades. El [índice de decisiones](00-meta/decisiones/README.md) permite consultar los ADR sin confundir sus fotografías históricas con el estado presente.

## Cómo funciona

**Arquitectura contrastada (DOC-V2 D4):** [capas, contratos efectivos, seguridad, límites y mapa de impacto](docs/arquitectura-contratos.md). Los gráficos siguientes son **conceptuales e históricos**, no un roster vivo ni una aceptación de la CLI, PLCSIM o HMI.

<img src="docs/img/arquitectura.svg" alt="El agente lee el contrato y la base de conocimiento, usa tia-inspect o tia-create, que llaman a Openness y a TIA Portal V20 sobre un proyecto desechable" width="100%">

### El ciclo de cambio

<img src="docs/img/compuertas.svg" alt="Leer, proponer, backup, preview, escribir, compilar, guardar y exportar; si no compila se revierte" width="100%">

Las reglas más importantes, tal como las recoge [`AGENTS.md`](AGENTS.md):

- **PLCSIM solo con destino virtual inequívoco y todas las compuertas de seguridad superadas; hardware físico, nunca sin confirmación explícita en ese momento.** Si no se distingue un destino simulado de uno real, se asume real.
- **No se inventa ninguna ruta de Openness:** sale de `GetProjectTree` o no existe.
- **El agente no escribe LAD a mano.** SCL para la lógica; LAD solo desde recetas o bloques probados.
- **Escritura solo en un fixture desechable** con manifiesto y copia de seguridad coincidentes (`--isolated --fixture-root --allow-write`).
- **Bloques con protección de know-how o de seguridad (F/Safety) no se tocan.**
- Los resultados de `dryRun` nunca se presentan como cambios aplicados.

> Los gráficos de esta página son esquemas propios, no capturas de la interfaz de TIA Portal.

## Estado del proyecto

Resumen de informes fechados, no una prueba live repetida en DOC-V2 D1. La fuente de restricciones para agentes es [`AGENTS.md`](AGENTS.md) y los informes de `70-runs/` (que no se versionan: se generan en local).

| Pieza | Estado | Nota |
|---|:---:|---|
| `tia-inspect` V20: `Doctor`, perfil `read` y sesión aislada de lectura | ✅ | Verificado en la máquina del autor; 53 herramientas en la captura del 2026-09-24. |
| `tia-create` V20 (perfil `lite`) | ✅ | Compilado y con prueba de humo MCP: 55 herramientas. |
| Ciclos offline en fixture aislado (tablas Watch, Instance DB, tablas de tags, grupos de bloques, importar tabla de tags) | ✅ | Recetas [R22 a R26](10-kb/20-recetas/README.md). Solo ingeniería offline, sin CPU. |
| Bloques SCL de `60-library/` | ✅ | Compilaron con 0 errores y 0 advertencias en TIA V20 (2026-09-14). `FC_Escalado` además se ha ejecutado en CPU virtual (2026-10-21). |
| Los 7 ejemplos migrados a V20, inventariados y exportados a texto | ✅ | 5 de 7 exportados; hay hallazgos documentados. |
| Propuestas y escritura SCL | 🟡 | La ruta `tia-inspect --isolated` presentaba bloqueo por importador. Un informe P2-C de 2026-11-10 documenta una escritura SCL puntual por `tia-create/full` en fixture, con exportación, persistencia y restauración; **no acredita la aceptación general de los runners ni de la CLI**. |
| Aceptación en PLCSIM Advanced | ✅ | **Verificada en ejecución** (2026-10-21): `FB_AlarmLatch` (65/65 pasos, 9 casos) y `FC_Escalado` (33/33, 9 casos), solo contra CPU virtual. Recetas [R28](10-kb/20-recetas/R28-aceptacion-plcsim.md) y [ADR-015](00-meta/decisiones/ADR-015-estado-real-2026-10-21.md). |
| HMI (WinCC Unified/Comfort): recetas y aceptación | 🟡 | Unified PC Runtime V20 figura instalado (registro Windows, 2026-11-12), pero no se ha acreditado aceptación funcional de la HMI en runtime. |
| Aceptación global (`accepted`) | 🚧 | Sigue en `false`: **PA-1 está cumplido** (proyecto `DEMO-Cinta01` creado desde un spec, 0/0, `Check-TiaStandards` con código 0, y la pregunta de trazabilidad respondida con referencias reales — ADR-016), pero **no consta aceptación documentada de la simulación HMI** y la simulación HMI sigue siendo el hueco de R13, R14 y R20. Para el alcance **offline de release**, `accepted` sigue en `false` por [R21](10-kb/20-recetas/R21-preflight-offline-release.md): falta el paquete de fixtures golden de la release del servidor, que no se puede generar aquí sin fabricarlo (ver la receta). |
| Compatibilidad con TIA Portal V21 | 🚧 | Receta de compilación escrita, sin verificar (ADR-014). |
| CI en GitHub Actions | ✅ | La CI programada de `main` está en verde. Última ejecución comprobada: [run 50832246103](https://github.com/iagorobo24-hub/T-IA-Portal/actions/runs/50832246103) (2026-12-21, commit `f93b3c6`). Las ejecuciones diarias del 10 al 21 de diciembre de 2026 también terminaron en `success`. Esto acredita los checks de workspace en GitHub Actions, no TIA live ni aceptación industrial. |

✅ probado · 🟡 implementado, pendiente de validar · 🚧 en construcción.

## Inicio rápido

**Antes de instalar:** consulta la [guía de primer uso reproducible](docs/guia-inicio.md), que separa clon navegable, CLI en `mock`, MCP con Siemens y paquete portátil. Un clon limpio no incluye los binarios MCP, y la API nativa requiere preparación; la CLI de este checkout sí está versionada y dispone de un recorrido mock. Los comandos siguientes preparan/ejecutan herramientas del entorno: no son una prueba automática sin TIA.

Requisitos (los que no puede aportar este repositorio): **Windows**, **TIA Portal V20 con licencia Siemens**, pertenecer al grupo de Windows `Siemens TIA Openness` y **.NET SDK** para compilar los servidores. Los binarios de los servidores no se versionan.

```powershell
# 1. Compilar los servidores MCP (ver el README de cada carpeta)
30-tools\mcp\tia-inspect\build.ps1
30-tools\mcp\tia-create\build.ps1

# 2. Diagnóstico del entorno (no abre ningún proyecto)
30-tools\scripts\Invoke-TiaMcp.ps1 -Calls @(@{name='Doctor'})

# 3. Comprobaciones del espacio de trabajo
30-tools\scripts\Run-WorkspaceChecks.ps1
```

Después, lee [`AGENTS.md`](AGENTS.md): es el contrato que debe cargar cualquier agente. La configuración para Claude Code, Codex u OpenCode se exporta con [`Export-HarnessAdapter.ps1`](30-tools/scripts/Export-HarnessAdapter.ps1) y [`Sync-HarnessConfigs.ps1`](30-tools/scripts/Sync-HarnessConfigs.ps1) (guías en [`30-tools/harnesses/`](30-tools/harnesses/)).

<details>
<summary><b>Inventariar un proyecto desechable (solo lectura)</b></summary>

```powershell
$fixtureRoot = '90-tmp\runs\<fixture>'
$fixture = Get-Content (Join-Path $fixtureRoot '.tia-agent-fixture.json') -Raw | ConvertFrom-Json
30-tools\scripts\Invoke-TiaMcp.ps1 -Isolated -FixtureRoot $fixtureRoot -Calls @(
    @{ name='Connect' },
    @{ name='OpenProject'; args=@{ path=$fixture.projectPath } },
    @{ name='GetProjectTree' },
    @{ name='Disconnect' }
)
```

No lo uses con proyectos originales ni de cliente. Si TIA ya tiene un proyecto abierto, no lo cierres ni lances otra instancia: sigue [`AGENTS.md`](AGENTS.md).

</details>

<details>
<summary><b>Análisis semántico de un snapshot</b></summary>

Con un inventario MCP y sus fuentes exportadas se genera un dossier JSON y Markdown sin volver a abrir TIA:

```powershell
30-tools\scripts\Invoke-TiaProjectAnalysis.ps1 `
  -InventoryPath "...\inventory.json" `
  -SourceRoot "...\export" `
  -Objective "Entender el proyecto antes de proponer cambios"
```

Enlaza bloques con sus fuentes, cuenta lenguajes y tipos, detecta llamadas y separa hallazgos bloqueantes de avisos. Las propuestas SCL se generan como copias trazables; aplicarlas exige proyecto exacto, backup, preview, compilación limpia, guardado, exportación y lectura posterior.

</details>

<details>
<summary><b>Perfiles MCP</b></summary>

| Perfil | Servidor | Para qué |
|---|---|---|
| `read` | `tia-inspect` | Inspeccionar y exportar. Es el perfil por defecto. |
| `write` | `tia-inspect --isolated --fixture-root <dir> --allow-write` | Editar bloques estándar solo en un fixture con manifiesto. |
| `create` | `tia-create` | Proyectos nuevos, hardware, red y HMI. |
| `full` | ambos | Solo si la tarea necesita los dos; requiere reconocimiento explícito. |

Detalle en [`capacidades-y-alcance-por-conexion.md`](10-kb/10-openness/capacidades-y-alcance-por-conexion.md).

</details>

## Límites conocidos

- **No es una solución industrial validada.** Existen ensayos históricos aceptados en CPU **virtual** para dos bloques (R28/ADR-015, 2026-10-21) y un E2E SCL puntual reportado en P2-C (2026-11-10), cuyas cuatro exportaciones se han contrastado por hash. **Eso no acredita** aceptación global, simulación HMI, descarga a hardware físico ni seguridad de una planta. Compilar no equivale a probar el funcionamiento.
- La documentación histórica mantiene aceptación global `accepted=false`; D1 **no ha ejecutado el flujo que recalcula ese estado**. La aceptación offline de release depende de evidencias/fixtures adicionales descritas en R21.
- El workspace opera principalmente sobre **TIA Portal V20**; el registro Windows muestra **V20 Update 7** y V19 instalado (2026-11-12). La compatibilidad del workspace con V19 no ha sido aceptada; V21 no figura instalado ni está verificado.
- Los datos de rendimiento (tiempos de conexión, recuentos de herramientas) son capturas históricas de una máquina concreta, no garantías.
- Una etiqueta de riesgo o un nombre de herramienta no sustituyen la lectura de lo que hace: el catálogo completo de herramientas no está verificado una a una.
- El paquete portátil ([`TIA-Claude_Portable/`](TIA-Claude_Portable/README-INSTALL.md)) está pensado para uso privado entre equipos del autor.
- La simulación con PLCSIM Advanced depende de versiones concretas (TIA V20 con Advanced V7.0 o posterior) y de preflights de seguridad; sin ellos el flujo se detiene.

## Estructura del proyecto

```
AGENTS.md          contrato del agente (fuente de verdad); CLAUDE.md solo apunta a él
00-meta/           análisis, propuesta histórica de arquitectura, ADR y evaluación del conocimiento
10-kb/             base de conocimiento: Openness, recetas R01-R31, lenguajes, HMI, errores
20-standards/      nomenclatura, estilo y estructura de ingeniería
30-tools/          servidores MCP (build + parches), scripts PowerShell, PLCSIM, pruebas
40-projects/       proyectos locales/privados; no publicarlos automáticamente
50-examples/       ejemplos de terceros con ficha (ver licencias más abajo)
60-library/        bloques SCL propios
TIA-Claude_Portable/  paquete portátil: instalación, integridad y pruebas
docs/              índice de navegación, auditorías, planes y gráficos del README
```

## Documentación

- [`AGENTS.md`](AGENTS.md): contrato y reglas duras.
- [Índice de documentación por perfil](docs/README.md): rutas de seguridad, inicio, arquitectura, capacidades y evidencia.
- [Arquitectura y contratos contrastados](docs/arquitectura-contratos.md): código, MCP, CLI, compuertas, diagramas y limitaciones; ver [acta D4](docs/auditoria-documental/D4.md).
- [Evidencias e histórico D5](docs/evidencias-historico.md): catálogo con procedencia, fechas, ADR, informes P0/P1/P2-C, referencias locales ausentes y restricciones de privacidad/publicación.
- [Glosario operativo](docs/glosario-operativo.md): diferencia `mock`, perfiles MCP, `verified`, `accepted`, fixtures, sesiones adjuntas y hardware.
- [Validación documental D7](docs/validacion-documental.md): comprobaciones offline, tests negativos, baseline y CI documental independiente.
- [Lectura guiada D8](docs/auditoria-documental/D8.md): cuatro perfiles, ocho casos de parada, rúbrica y contraste antes/después sin TIA.
- [Auditoría final DOC-V2 D9](docs/auditoria-documental/D9.md): verificaciones, **G9 BLOQUEADO por identidad del PLC**, matriz de aceptación y [deuda residual](docs/auditoria-documental/D9-backlog.csv).
- [Mantenimiento documental](docs/mantenimiento-documental.md): responsabilidades, revisión por cambios, política de evidencias y condiciones de publicación.
- [Plan de desbloqueo y cierre DOC-V2 C0–C6](docs/auditoria-documental/D9-plan-cierre.md): 35 tareas, 12 riesgos y condiciones de aceptación para llegar a G9.
- [Índice de ADR](00-meta/decisiones/README.md): decisiones y snapshots históricos (incluye ADR-015 y ADR-016); algunos ADR posteriores siguen sin integrarse en Git.
- [playbook GUI de TIA](10-kb/00-fundamentos/playbook-gui-tia.md): cómo el agente maneja la interfaz gráfica en esta máquina — jerarquía de herramientas, candado de clic con hit-test del PID y evidencia por paso.
- [Recetas R01–R31](10-kb/20-recetas/README.md): procedimientos con estado y evidencia fechada.
- [`SECURITY.md`](SECURITY.md): frontera pública; los proyectos de cliente, `.ap20`, contraseñas y material de seguridad funcional no van en este repositorio.
- [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Licencia y créditos

El código propio (Markdown, PowerShell, SCL) se distribuye bajo [MIT](LICENSE). Los servidores MCP se construyen a partir de proyectos de terceros ([`heilingbrunner/tiaportal-mcp`](https://github.com/heilingbrunner/tiaportal-mcp) y [`bulaofen0036-coder/TIA_Portal_Openness_MCP`](https://github.com/bulaofen0036-coder/TIA_Portal_Openness_MCP), ambos con licencia MIT según [`NOTICE-THIRD-PARTY.md`](TIA-Claude_Portable/docs/NOTICE-THIRD-PARTY.md)); sus binarios no se distribuyen. De `50-examples/` solo se versiona lo propio (`demo-cinta01`, `agent-demo`) y las fichas de ejemplos de terceros; los repositorios de origen de `npatel-*` y `orsin-*` **no declaran licencia**, así que su código no se republica. La revisión, con fecha y pendientes, está en [`50-examples/LICENCIAS.md`](50-examples/LICENCIAS.md). La revisión del historial alcanzable de las ramas y etiquetas públicas localizadas no encontró rutas de esos ejemplos aparte de las fichas; el historial no alcanzable, copias ajenas y otros contenidos requieren revisión independiente.

---

<div align="center">

<sub>Proyecto personal, no afiliado a Siemens. «TIA Portal», «SIMATIC», «WinCC» y «PLCSIM» son marcas de sus propietarios.
Trabajar con PLC reales puede mover maquinaria y causar daños: no uses este material en producción sin una validación propia y cualificada.</sub>

</div>
