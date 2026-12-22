# Primer uso reproducible — TIA Portal Agéntico

> DOC-V2 D3 · 12/11/2026 · Alcance: guía comprobada parcialmente en **checkouts Git limpios**. No implica instalación TIA ni aceptación funcional. Leer antes [SECURITY](../SECURITY.md) y [AGENTS](../AGENTS.md). Esta página no autoriza tocar proyectos industriales.

[Índice por perfiles](README.md) · [README principal](../README.md) · [Acta D3](auditoria-documental/D3.md)

> **Actualización de alcance:** la CLI está incluida en el checkout actual, no solo en la rama examinada en D3. Empieza por el [ejemplo MOCK aislado](../50-examples/portfolio-mock/README.md); su previsualización no ejecuta cambios. Las observaciones D3/C2 siguientes son históricas, no certifican el estado actual. No pasar a auto/stdio/daemon ni a TIA real para este recorrido.

## 1. Escoge tu objetivo

| Recorrido | Requisitos externos | Resultado verificable | Límite |
|---|---|---|---|
| **A. Clonar y estudiar** | Git, lector Markdown; PowerShell para ejemplos | Contrato, documentación y manifiestos JSON | No conecta con Siemens |
| **B. MCP de lectura** | Windows, TIA/Openness V20, licencia, permisos, binario MCP | Diagnóstico y perfil read si se prepara el entorno | No probado en D3; nunca abre proyectos ajenos automáticamente |
| **C. CLI sintética** | Python >=3.10, Click>=8 y rama que incluya CLI | Ayuda principal y bloques sintéticos en mock | No valida TIA ni PLC |
| **D. Paquete portátil compilado** | Windows/PowerShell, paquete autorizado | Hash del núcleo y scripts de instalación | Integridad no prueba funcionamiento |

**Estado de ramas verificado en D3 (12/11/2026):** el checkout Git limpio de la rama de integración, commit b36a8c5, **no contiene** el CLI ni el plan DOC-V2. El checkout limpio de feat/cli-anything, commit d1db3c6, **sí contiene** los archivos del CLI, pero no incluye los binarios MCP. Esta fotografía no demuestra lo que exista en ramas remotas futuras. Los cambios locales no viajan al clonar hasta consolidarse/autorizarlos.

**Estado adicional C2 (13/11/2026):** el worktree principal ahora se llama `T-IA-Portal` (rama `integration/cli-anything-consolidation`, HEAD `17e45c5`) y el CLI `T-IA-Portal-cli-anything` (rama `feat/cli-anything`, HEAD `d1db3c6` con fix C1 local sin commit). D3 sigue siendo una fotografía del 12/11; **no** demuestra qué hay dentro del checkout Git del 13/11 ni qué publica GitHub. Para pruebas sin Siemens, usar solo mock y `TIA_CLI_HOME` temporal. [C2](auditoria-documental/C2.md).

## 2. Requisitos separados por escenario

| Requisito | A: lectura | B: MCP read | C: mock | D: portátil |
|---|---|---|---|---|
| Windows + PowerShell 5.1 o 7 | Opcional para Markdown | **Sí** | Ejemplos Windows | **Sí** |
| Python >=3.10; Click >=8 | No | No para MCP | **Sí** | No |
| pytest >=7 | No | No | Solo tests opcionales | No |
| .NET SDK y Developer Pack compatible con servidores net48 | No | Para **compilar**, comprobar build.ps1 | No | No si ya incluye binarios |
| TIA Portal V20 + licencia Siemens | No | **Sí** | No | Solo para usar MCP/Doctor |
| Openness V20 instalado y misma versión que STEP 7/WinCC | No | **Sí** | No | Solo para usar MCP |
| Usuario del grupo Siemens TIA Openness | No | **Sí** | No | Solo para usar MCP |
| PLCSIM Advanced V7 para TIA V20 | No | No para lectura normal | No | Opcional para pruebas de simulación |
| WinCC Runtime / PLC físico | No | No para inspección documental | No | No son parte del paquete |
| clang-cl, C++ Build Tools, Windows SDK | No | No para lectura MCP normal | No | Opcional para probe nativo PLCSIM |

**Fuente de requisitos Siemens:** [instalación Openness V20](https://docs.tia.siemens.cloud/r/es-es/v20/tia-portal-openness-api-para-la-automatizacion-de-flujos-de-trabajo-de-ingenieria/principios-basicos/instalacion/instalacion-de-tia-portal-openness). La pertenencia al grupo de Windows es necesaria y la versión Openness debe coincidir con STEP 7/WinCC. Para simular, revisar también [Advanced V7 frente a PLCSIM V20](https://cache.industry.siemens.com/dl/files/660/109739660/att_1343090/v2/109739660_PLCSIM_ADV_GettingStarted_v1.0.2.pdf) y el modelo/firmware de CPU; instalación no equivale a compatibilidad real.

## 3. Recorrido A: solo lectura, sin software Siemens

Abre PowerShell en la raíz de un clon autorizado; sustituye el placeholder con tu ruta **real**:

~~~powershell
Set-Location '<RAIZ-DEL-CLON>'
Get-Content .\README.md -TotalCount 30
Get-Content .\AGENTS.md -TotalCount 30
Get-Content .\SECURITY.md -TotalCount 30
Get-Content .\30-tools\mcp\servers.json -Raw | ConvertFrom-Json | Select-Object -ExpandProperty profiles
~~~

**Se espera:** documentos y listado de perfiles sin iniciar servidores, instalaciones ni TIA. Si falta cualquiera de las cuatro rutas, detenerse y revisar el checkout. En un checkout antiguo no se encontrarán los índices DOC-V2 todavía no versionados.

## 4. Recorrido C: CLI mock, sin TIA

Se necesita un checkout **que realmente incluya** 30-tools/cli/agent-harness/pyproject.toml (la rama CLI probada en D3 sí lo incluía). En la raíz de ese checkout:

~~~powershell
Set-Location '<RAIZ-DEL-CLON-CLI>\30-tools\cli\agent-harness'
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
$env:TIA_CLI_HOME = Join-Path $env:TEMP 'tia-cli-demo-aislado'
.\.venv\Scripts\python.exe -m cli_anything.tia.tia_cli --help
.\.venv\Scripts\python.exe -m cli_anything.tia.tia_cli --transport mock --json block list
~~~

**Se espera:** ayuda global y respuesta JSON con ok=true y bloques sintéticos de ejemplo. En D3 el checkout limpio pasó ambas pruebas con Python 3.12 y Click ya disponible en el host; **no se ejecutó pip install** ni se creó un venv nuevo en el repositorio. Instalar dependencias requiere un índice autorizado y se deja al entorno de instalación.

**Defecto confirmado otra vez en C2 (13/11/2026):** en el worktree CLI actual, `tia capabilities --help` imprime ayuda pero termina con **exit 1**. La ayuda global retorna 0 y `capabilities --check` en mock retorna 0 (87 declarados/87 disponibles **sintéticos**). No tratar este comando como prueba positiva de instalación ni atribuirlo a Siemens; el propietario CLI debe corregirlo con tests.

**Límite de seguridad:** no sustituir mock por auto, stdio o daemon en este recorrido. El backend sintético guarda su estado en TIA_CLI_HOME; no toca TIA. El CLI no permite DownloadToPlc en sus gates actuales aunque se proporcione una bandera de confirmación; los verbos declarados no equivalen a capacidades live aceptadas.

## 5. Recorrido B: MCP de solo lectura, con Siemens (NO ejecutado en D3)

Para un equipo Windows autorizado y licenciado, desde la raíz de su clon:

~~~powershell
Set-Location '<RAIZ-DEL-CLON>'
Get-Command git, powershell, dotnet -ErrorAction SilentlyContinue
Get-LocalGroupMember -Group 'Siemens TIA Openness' -ErrorAction SilentlyContinue
Test-Path .\30-tools\mcp\tia-inspect\bin\v20\TiaMcpServer.exe
~~~

El binario no se versiona. **Solo tras comprobar la instalación Siemens, permisos y ausencia de procesos ajenos**, un mantenedor autorizado puede compilar y configurar:

~~~powershell
# Build: descarga/actualiza upstream fijado y escribe en directorios locales.
.\30-tools\mcp\tia-inspect\build.ps1 -TiaMajor 20

# Solo después de confirmar el binario; produce archivos de configuración locales.
.\30-tools\scripts\Sync-HarnessConfigs.ps1 -WorkspaceRoot (Get-Location).Path -Profile read
~~~

**No ejecutados en D3.** El build puede escribir en upstream y bin, instalar dependencias y ejecutar Doctor. El sincronizador **sobrescribe** .mcp.json y 30-tools/mcp/servers.local.json con rutas absolutas del equipo actual; comprobar previamente si son configuraciones usadas por otros agentes. Nunca copiar los archivos generados de un portátil a otro.

Un diagnóstico sin abrir proyectos se documenta en [tia-inspect](../30-tools/mcp/tia-inspect/README.md):

~~~powershell
# Solo con servidor preparado y permisos confirmados:
.\30-tools\mcp\tia-inspect\bin\v20\TiaMcpServer.exe --tia-major-version 20 --doctor
~~~

**No ejecutado en D3.** Una salida Doctor correcta no demuestra carga ni comportamiento PLC. No abrir proyectos de cliente ni cerrar sesiones TIA ajenas.

### Adaptadores Claude Code, Codex y OpenCode

El generador requiere binario existente y escribe exclusivamente en la ruta de salida elegida. Revisar esa ruta **antes** de ejecutarlo y no suponer ubicación universal de configuración:

~~~powershell
$salida = Join-Path $env:TEMP 'tia-read-opencode.json'
.\30-tools\scripts\Export-HarnessAdapter.ps1 -Harness opencode -Profile read -OutputPath $salida
# Equivalentes: -Harness codex con archivo .toml o -Harness claude-code con .json
~~~

**Sin ejecutar en D3**; la estructura de los argumentos se verificó por análisis estático. Leer [Claude Code](../30-tools/harnesses/claude-code.md), [Codex](../30-tools/harnesses/codex.md) y [OpenCode](../30-tools/harnesses/opencode.md). Importar la configuración a cada cliente es una acción independiente. No habilitar perfiles write, create o full en el primer uso.

## 6. Recorrido D: núcleo portátil, no checkout Git

El builder TIA-Claude_Portable/build/Build-PortablePackage.ps1 **copia binarios locales ya compilados**; por ello un clon limpio, sin ejecutables MCP, no puede construir directamente ese mismo núcleo. El builder distribuye dos salidas independientes: TIA-Claude_Core y TIA-Claude_Examples. **Los ejemplos pueden contener archivos de proyectos locales y no se deben distribuir sin auditoría de privacidad/licencias.**

Desde un paquete CORE preexistente, autorizado y aún no instalado, con una carpeta de destino vacía:

~~~powershell
Set-Location '<CARPETA-PAQUETE>\TIA-Claude_Core'
.\install\Verify-CorePackage.ps1
$destino = '<CARPETA-DESTINO-VACIA>'
.\install\Install-CorePackage.ps1 -DestinationRoot $destino
& (Join-Path $destino 'install\Verify-CorePackage.ps1') -PackageRoot $destino
~~~

**Verificado en D3:** la copia portátil preexistente en EQUIPO_LOCAL_ANONIMIZADO pasa la verificación de **345/345 hashes**. El instalador **no** se ejecutó ni se probó en otro equipo; esos dos pasos siguen NOT VERIFIED.

**Importante:** el builder actual solo incluye Install-CorePackage.ps1 y Verify-CorePackage.ps1 bajo install/. El legado Install-TIA-Claude.ps1 / Verify-TIA-Claude.ps1 existe en fuentes del repositorio, **pero no viaja en el núcleo generado**; tampoco existe el layout antiguo workspace/ dentro del paquete. El verificador Core comprueba integridad, **no invoca** Doctor ni confirma licencias. Ver [manual del paquete](../TIA-Claude_Portable/README-INSTALL.md).

## 7. Diagnóstico de fallos frecuentes

| Síntoma | Inspección segura | Qué hacer sin saltarse límites |
|---|---|---|
| CLI pyproject.toml no existe | Rama y HEAD de Git, existencia de ruta en checkout | Usar la rama que incluya CLI; no copiar manualmente entre worktrees |
| Falta MCP .exe | Test-Path del binario, estado del build y manifiesto servers.json | No configurar harness ni lanzar TIA; preparar build autorizado |
| Openness sin permisos | Grupo local, sesión Windows, instalación V20 y licencia | Seguir procedimiento oficial Siemens; no eludir grupo |
| No aparece dotnet/Python/Click | Get-Command, versiones y entorno de paquetes | Instalar desde fuentes autorizadas según escenario |
| TIA ya abierto u ocupado | Inspección de procesos según AGENTS | No interrumpir otra sesión ni adjuntar sin identificarla |
| Servidor no coincide con versión TIA | Registro, manifiesto, binario, CPU/firmware | Detener y contrastar versiones antes de operar |
| CLI mock devuelve bloques | Opción --transport mock y TIA_CLI_HOME | Marcar MOCK, nunca ejecución live |
| Subcomando capabilities --help devuelve 1 | Commit CLI de referencia | Bug documentado; no degradar tests ni ocultarlo |
| Núcleo portátil sin manifiesto o con hash incorrecto | Verify-CorePackage.ps1 | No instalar ni reparar cambiando hashes manualmente |
| Fichero .mcp.json apunta a otro equipo | Leer JSON y examinar rutas absolutas | Regenerar solo cuando no pise trabajo ajeno |
| Ejemplos contienen material de cliente/terceros | SECURITY.md y LICENCIAS.md | No copiar ni publicar automáticamente |

## 8. CI y reproducibilidad

**Posible en CI pública sin Siemens:** validar Markdown y enlaces internos, parsear scripts, comprobar que rutas Git declaradas existen, verificar JSON, ejecutar CLI mock **solo cuando el código esté versionado en esa rama**, y pruebas offline seguras.

**No reproducible en CI pública estándar:** instalación/licencia real de TIA/Openness, diagnóstico live del servidor, lectura de proyectos Siemens, compatibilidad de CPU, simulación HMI y descarga/validación PLC. Estos ensayos requieren equipo privado autorizado, fixture y evidencia nueva.

**Pruebas observadas en D3:** dos archivos Git limpios, CLI ayuda global y lectura mock, parser PowerShell para siete scripts, hashes del CORE 345/345. **No verificado:** instalar Core en otro equipo, construir MCP desde cero, ejecutar Doctor, conectar un harness ni operar TIA. Consultar [acta D3](auditoria-documental/D3.md).

**Regla final:** ni un hash correcto, ni un test mock, ni la existencia de TIA equivalen a aceptación industrial.
