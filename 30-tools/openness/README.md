# Diagnóstico directo de TIA Portal Openness V20

Este módulo es una **sonda de solo lectura**, no un controlador de proyectos.

## Contrato de compatibilidad

- TIA Portal **V20**; `Siemens.Engineering.dll` de `PublicAPI/V20`.
- .NET Framework **4.8**, proceso **x64**.
- Paquete `Siemens.Collaboration.Net.TiaPortal.Packages.Openness` **20.0.1744190253**.
- Resolver `Siemens.Collaboration.Net.TiaPortal.Openness.Resolver` **1.1.1725480302**.
- Dependencia `Siemens.Collaboration.Net.OperatingSystem.Windows` **3.0.1725521661**, que cumple el mínimo transitivo de 1.1 y elimina NU1603.
- `SiemensEngineeringCopyLocal=false`: cargar ensamblados Engineering desde la instalación en vez de distribuir copias potencialmente desfasadas.

**No utilizar resolver 2.x con TIA V20.** El paquete V2 requiere TIA Portal V21 o posterior, cuyas APIs y rutas de ensamblados tienen cambios incompatibles.

Fuentes de contraste:

- <https://www.nuget.org/packages/Siemens.Collaboration.Net.TiaPortal.Openness.Resolver/>
- <https://docs.tia.siemens.cloud/r/en-us/v20/tia-portal-openness-api-for-automation-of-engineering-workflows/tia-portal-openness-api/general-functions/connecting-to-the-tia-portal>

## Uso sin tocar TIA Portal

1. Preflight estático y JSON:
   ```powershell
   & '.\30-tools\scripts\Invoke-TiaDirectOpennessProbe.ps1' -PreflightOnly
   ```
2. Pruebas de regresión (incluyen casos negativos V20 + resolver V2 y V20 + paquete V21):
   ```powershell
   & '.\30-tools\tests\Test-TiaDirectOpennessPrerequisites.ps1'
   ```
3. Compilar el programa de diagnóstico, **sin ejecutarlo**:
   ```powershell
   dotnet build '.\30-tools\openness\TiaClaude.DirectOpennessProbe.csproj' -c Release
   ```

El preflight informa `READY` solamente sobre **requisitos locales**. No implica que una instancia TIA esté iniciada o que el acceso Openness haya funcionado.

## Diagnóstico Openness en vivo (solo lectura)

Únicamente cuando el responsable del equipo confirme que no hay otra sesión o agente ocupando TIA Portal:

```powershell
& '.\30-tools\scripts\Invoke-TiaDirectOpennessProbe.ps1'
```

Este runner ejecuta doctor, build y la sonda read-only. La sonda hace `Initialize(20)`, comprueba pertenencia al grupo y llama `TiaPortal.GetProcesses()`. **No hace attach, no crea instancias, no abre proyectos ni compila PLC.**

Los resultados distinguen `resolverInitialized`, `userInOpennessGroup`, `engineeringV20Loaded` y `readOnlyProbeCompleted`. El estado `verified` exige las cuatro condiciones y salida 0. La enumeración vacía no demuestra que haya una sesión adjuntable; solo que la consulta terminó.

Si el programa falla, conservar stdout, stderr, código de salida y versión exacta del paquete. No iniciar reiteradamente TIA, no forzar cierre de PID y no reemplazar el diagnóstico por carga manual improvisada de DLL.

## Límites y evolución

- Esta sonda **no valida** importación SCL, XML, compilación de proyectos, PLCSIM ni CPU.
- Para mutaciones autorizadas usar las superficies con permisos, fixtures, backups y controles de escritura de `tia-create`/`tia-inspect`.
- V21 requiere una ruta de API/resolver y pruebas propias; cambiar únicamente el número de versión no es una migración compatible.
- Si se propone integrar esta corrección en otro worktree con cambios no confirmados, inspeccionar Git primero y aplicar un diff acotado; **no sobreescribir archivos ajenos**.
