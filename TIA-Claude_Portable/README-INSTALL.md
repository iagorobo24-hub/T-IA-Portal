# TIA-Claude Portable

Paquete portable para preparar un ordenador con TIA Portal V20 para trabajar desde Claude Code u otro harness de IA mediante MCP.

## Qué contiene

La distribución actual se genera como dos paquetes independientes:

- `dist/TIA-Claude_Core/`: contrato del agente, base de conocimiento, estándares, scripts,
  librería, servidores MCP y utilidades de instalación/verificación.
- `dist/TIA-Claude_Examples/`: ejemplos y proyectos opcionales, con manifiesto propio.
- `TIA-Claude_Portable/manifests/`: plantilla de metadatos y procedencia; el build calcula los
  conteos, tamaños, hashes y fecha de cada salida a partir de sus manifiestos reales.
- `TIA-Claude_Portable/tests/`: comprobaciones de contenido, integridad, instalación y layout.

Para saber exactamente qué puede hacer cada forma de conectar un agente a TIA Portal (perfiles
`read`/`write`/`create`/`full`, y el destino PLCSIM/hardware físico), consulta
`10-kb/10-openness/capacidades-y-alcance-por-conexion.md` una vez instalado — viaja dentro del
paquete porque `10-kb/` se copia entero.

## Prerrequisitos que no puede transportar este paquete

1. TIA Portal V20 instalado y licenciado por Siemens.
2. WinCC/PLCSIM instalados si se van a simular HMI o PLC.
3. Permisos de administrador para pertenecer al grupo `Siemens TIA Openness`.
4. Windows con una sesión nueva después de modificar el grupo.
5. Para el probe nativo de PLCSIM: LLVM `clang-cl`, Visual Studio C++ Build Tools con Windows
   SDK y una edición de PLCSIM Advanced compatible con la versión del proyecto (V7.0 para TIA V20; instalada en este host según registro 2026-11-12); este probe es opcional para instalar el core y no se distribuyen DLL de Siemens.

## Instalación en otro ordenador

El paquete recomendado y actual se genera en `dist\TIA-Claude_Core` y `dist\TIA-Claude_Examples`.
El núcleo es autónomo y no contiene proyectos TIA; los ejemplos son opcionales y están separados.

Desde la carpeta `dist\TIA-Claude_Core`:

```powershell
.\install\Verify-CorePackage.ps1
.\install\Install-CorePackage.ps1 -DestinationRoot 'C:\TIA-Claude'
```

El instalador deja también `C:\TIA-Claude\install\Verify-CorePackage.ps1` en el destino. Después
de copiar el núcleo a otro ordenador se puede repetir la comprobación desde allí:

```powershell
.\install\Verify-CorePackage.ps1 -PackageRoot 'C:\TIA-Claude'
```

El instalador genera el perfil MCP de lectura con rutas relativas al ordenador destino. Para usar
los ejemplos, copia `dist\TIA-Claude_Examples\50-examples` aparte; no se mezclan automáticamente
con proyectos de trabajo.

La salida actual no contiene el layout legado `workspace/` ni los instaladores monolíticos. Usa
los instaladores incluidos en `dist\TIA-Claude_Core\install`; los ejemplos se instalan o copian
por separado y solo cuando se necesitan.

Para una modificación SCL, el flujo recomendado es generar primero el dossier y la propuesta,
revisar el diff y ejecutar el preview local. La aplicación posterior debe pasar por
`Invoke-TiaWorkflow.ps1 -Workflow apply` con `-Profile write -Apply -AcknowledgeWriteProfile
-FixtureRoot <run-dir>` y un fixture desechable con manifiesto válido. El runner debe bloquearse antes de mutar si carece del importador acotado, preflight de fixture y F/Safety, destino exacto o backup. No eludas ese veto con importaciones genéricas. El ensayo manual P2-C con `tia-create/full` (2026-11-10) no constituye aceptación de esta vía de aplicación de propuestas del paquete.

## Comprobación del paquete instalado

En el flujo **Core** actual, el builder **no distribuye** el verificador legado `Verify-TIA-Claude.ps1`. Comprueba la integridad con el verificador que sí viaja bajo `install/`:

```powershell
& 'C:\TIA-Claude\install\Verify-CorePackage.ps1' -PackageRoot 'C:\TIA-Claude'
```

Ese script comprueba el manifiesto y los hashes, **no** ejecuta TIA/Doctor. Para diagnosticar Openness/TIA V20, una vez instalada la licencia, comprobados los permisos `Siemens TIA Openness` y autorizado el acceso al entorno, se puede invocar por separado el Doctor del servidor:

```powershell
& 'C:\TIA-Claude\30-tools\mcp\tia-inspect\bin\v20\TiaMcpServer.exe' --tia-major-version 20 --doctor
```

La prueba de integridad del núcleo existente pasó 345/345 archivos en Portatiltek (2026-11-12). **La instalación en otro ordenador y el diagnóstico live no se ejecutaron en DOC-V2 D3.** Si el grupo o la instalación Siemens no coinciden, detente; no ignores permisos ni cierres sesiones ajenas. Más detalles de onboarding en `docs/guia-inicio.md` del **repositorio de desarrollo**. La guía nueva no forma parte de los núcleos portátiles ya construidos; este README también se distribuye en la raíz del paquete, por lo que no depende de un enlace relativo externo al paquete.

## Seguridad

- Nunca se descarga a hardware físico sin confirmación explícita en ese momento.
- No se incluyen proyectos de cliente.
- `_ref/` contiene material de terceros para uso privado y no debe publicarse automáticamente.
- Compilar no equivale a validar el comportamiento en runtime.
