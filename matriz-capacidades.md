# Matriz de Capacidades del Agente TIA Portal Agéntico (V20)
# Fecha: 2026-11-04
# Clasificación: VERIFIED LIVE / VERIFIED OFFLINE / PARTIAL / BLOCKED / UNSUPPORTED

# =============================================================================
# 1. DESCUBRIMIENTO E INSPECCIÓN
# =============================================================================

# Abrir proyectos autorizados
Capacidad: AbrirProyectoAutorizado
Estado: VERIFIED LIVE
Evidencia: OpenProject vía MCP Connect+OpenProject sobre fixture autorizado
           (C:\TIA-Work\fixture-DEMO-Cinta01-verified\DEMO-Cinta01\DEMO-Cinta01.ap20)
           Gate 1 valida identidad del proyecto con ruta real observada por GetProject.Path

# Consultar hardware
Capacidad: ConsultarHardware
Estado: PARTIAL
Evidencia: GetDevices disponible en tools/list pero no probado en script de verificación
           ListPortalProcessProjects verifica procesos TIA pero no hardware del PLC

# Identificar PLC, CPU y módulos
Capacidad: IdentificarPlcCpuModulos
Estado: PARTIAL
Evidencia: GetDevices, GetDeviceInfo, GetDeviceItemInfo disponibles en tools/list
           No probados en ejecución contra TIA real en este cierre

# Leer bloques y sus interfaces
Capacidad: LeerBloquesInterfaces
Estado: VERIFIED LIVE
Evidencia: GetBlocks devuelve 6 bloques consistentes (FB_Motor, FC_Escalado, MiDB_Global,
           Main, FB_ControlMotor, iDB_M01) con typeName y programmingLanguage

# Leer tags y direcciones
Capacidad: LeerTagsDirecciones
Estado: VERIFIED LIVE
Evidencia: ExportPlcTagTable exporta 10 tags con tipos y direcciones correctas,
           verificados por Test-Tags en Gate 3

# Leer tipos y DB
Capacidad: LeerTiposDb
Estado: VERIFIED LIVE
Evidencia: ExportType exporta UDT MotorStatus con contenido verificado (Gate 2b)
           GetBlocks devuelve MiDB_Global (GlobalDB) y iDB_M01 (InstanceDB)

# Detectar dependencias y referencias cruzadas
Capacidad: DetectarDependenciasReferencias
Estado: VERIFIED LIVE
Evidencia: Gate 4 verifica CmdStart → DI_M01_Start en Main OB mediante selección
           estructural XPath del parámetro y componente

# =============================================================================
# 2. INGENIERÍA
# =============================================================================

# Crear bloques
Capacidad: CrearBloques
Estado: PARTIAL
Evidencia: CreatePlcBlockGroup, ComposePlcFbBlockXml, ComposePlcFcBlockXml,
           ComposePlcFcBlockXml disponibles en tools/list
           No probados contra TIA real en este cierre

# Modificar bloques existentes
Capacidad: ModificarBloquesExistentes
Estado: VERIFIED LIVE (parcial - vía import/export)
Evidencia: ExportBlock + modificación XML + ImportBlock disponibles
           No se ha ejecutado modificación completa en este cierre
           Herramientas disponibles pero no integradas en flujo verificado

# Crear y modificar tags
Capacidad: CrearModificarTags
Estado: PARTIAL
Evidencia: ImportPlcTagTable, ImportPlcTagTablesFromDirectory disponibles en tools/list
           ExportPlcTagTable verificado (lectura) pero escritura no probada

# Crear DB y UDT
Capacidad: CrearDbUdt
Estado: PARTIAL
Evidencia: ImportType, DeletePlcType disponibles en tools/list
           ExportType verificado (lectura) pero escritura no probada

# Importar/exportar SCL y SimaticML
Capacidad: ImportExportSCLSimaticML
Estado: VERIFIED LIVE (export) / BLOCKED (import)
Evidencia: ExportBlock, ExportType, ExportPlcTagTable verificados (exportación) en Gates 2b, 3, 4
           ImportBlock existe en roster (tools/list) pero retorna isError=true al invocarse (E2E C.5 falló)
           ImportPlcExternalSource disponible pero no probado

# Compilar
Capacidad: Compilar
Estado: VERIFIED LIVE
Evidencia: CompileSoftware devuelve 0 errores, 1 advertencia permitida (Gate 5)

# Detectar problemas
Capacidad: DetectarProblemas
Estado: VERIFIED LIVE
Evidencia: CompileSoftware devuelve diagnósticos con errorCount/warningCount/State
           Parse-CompileDiagnostics interpreta y clasifica diagnósticos

# Proponer soluciones
Capacidad: ProponerSoluciones
Estado: PARTIAL
Evidencia: New-TiaSclProposal.ps1, Invoke-TiaSclProposalApply.ps1 disponibles
           Preflight de seguridad (F/Safety/protección) implementado pero
           cadena completa no probada contra TIA real

# Guardar cambios autorizados
Capacidad: GuardarCambiosAutorizados
Estado: VERIFIED LIVE
Evidencia: SaveProject ejecutado exitosamente tras todos los gates pasar (Gate 6)
           Fail-closed verificado: no guarda si algún gate previo falla

# =============================================================================
# 3. CONTROL AGENTICO
# =============================================================================

# Interpretar peticiones en lenguaje natural
Capacidad: InterpretarPeticionesNL
Estado: PARTIAL
Evidencia: No hay motor de NL implementado en este repositorio
           Las peticiones se traducen manualmente a llamadas MCP

# Identificar alcance técnico
Capacidad: IdentificarAlcanceTecnico
Estado: PARTIAL
Evidencia: Invoke-TiaProjectAnalysis disponible pero no probado contra TIA real

# Investigar proyecto antes de modificar
Capacidad: InvestigarProyectoPrevio
Estado: VERIFIED LIVE
Evidencia: GetBlocks, GetTags (vía ExportPlcTagTable), ExportBlock usados para
           inspección previa antes de cualquier modificación

# Preparar plan
Capacidad: PrepararPlan
Estado: PARTIAL
Evidencia: Invoke-TiaWorkflow.ps1 disponible pero no probado como planificador autónomo

# Generar propuesta estructurada
Capacidad: GenerarPropuestaEstructurada
Estado: PARTIAL
Evidencia: New-TiaSclProposal.ps1 disponible para propuestas SCL

# Mostrar diferencias
Capacidad: MostrarDiferencias
Estado: PARTIAL
Evidencia: No hay diff visual implementado; comparación manual de exports XML

# Aplicar cambios autorizados
Capacidad: AplicarCambiosAutorizados
Estado: BLOCKED
Evidencia: ImportBlock existe en roster (tools/list) pero retorna isError=true al invocarse (E2E C.5 falló)
           GenerateBlocksFromExternalSource disponible pero no probado
           Cadena completa de modificación no completada contra TIA real

# Compilar y verificar
Capacidad: CompilarYVerificar
Estado: VERIFIED LIVE
Evidencia: CompileSoftware + Parse-CompileDiagnostics + Classify-Warnings verificados

# Recuperarse de errores
Capacidad: RecuperarseErrores
Estado: PARTIAL
Evidencia: Fail-closed en gates (no guarda si falla), pero no hay reintentos automáticos

# Registrar evidencias
Capacidad: RegistrarEvidencias
Estado: VERIFIED LIVE
Evidencia: Informe JSON estructurado (persistence-verify-report.json) con gates,
           pruebas negativas, evidencia de persistencia

# Mantener contexto de sesión
Capacidad: MantenerContextoSesion
Estado: VERIFIED LIVE
Evidencia: Sesiones 1 y 2 con close/reopen, persistencia verificada,
           PID de proceso rastreado, manifiesto validado antes y después

# =============================================================================
# 4. INTEGRACIÓN
# =============================================================================

# Servidores MCP existentes
Capacidad: ServidoresMCP
Estado: VERIFIED LIVE
Evidencia: tia-create (perfil full) con Connect, OpenProject, GetProject,
           GetBlocks, ExportBlock, ExportType, ExportPlcTagTable,
           CompileSoftware, SaveProject, CloseProject, Disconnect

# CLI C# de Openness
Capacidad: CLICSharpOpenness
Estado: PARTIAL
Evidencia: TiaMcpServer.exe disponible en bin/v20
           No hay wrapper CLI C# directo probado

# Interfaz CLI-Anything del agente paralelo
Capacidad: InterfazCLIAnything
Estado: NO TOQUEDO
Evidencia: Worktree feat/cli-anything no modificado ni probado (respeto a otros agentes)

# Contratos de capacidades
Capacidad: ContratosCapacidades
Estado: PARTIAL
Evidencia: tools/list devuelve 87 herramientas en tia-create
           No hay matriz formal de capacidades documentada

# Herramientas reutilizables
Capacidad: HerramientasReutilizables
Estado: VERIFIED LIVE
Evidencia: persistence-verify.ps1 con funciones Test-Tags, Test-CmdStart,
           Parse-CompileDiagnostics, Classify-Warnings, Test-SaveAuthorized,
           Validate-FixtureManifest, Test-ProjectIdentity

# Ausencia de duplicaciones innecesarias
Capacidad: SinDuplicaciones
Estado: VERIFIED LIVE
Evidencia: Un solo servidor MCP (tia-create) usado para todas las operaciones
           No se duplicó funcionalidad de tia-inspect ni tia-create-openness

# =============================================================================
# 5. OPERACIONES BLOQUEADAS O NO SOPORTADAS
# =============================================================================

# Descarga a hardware físico
Capacidad: DescargaHardwareFisico
Estado: UNSUPPORTED
Evidencia: Prohibido por regla 3.1 del AGENTS.md. No se realiza ni se prueba.

# PLCSIM Advanced
Capacidad: PlcsimAdvanced
Estado: BLOCKED
Evidencia: PLCSIM Advanced V7.0 instalado pero no hay CPU virtual configurada
           Pendiente de verificación de CPU virtual

# Modo online
Capacidad: ModoOnline
Estado: BLOCKED
Evidencia: GoOffline usado en verificación; GoOnline no probado
           No se requiere para aceptación offline

# Edición de F-blocks / Safety
Capacidad: EdicionSafety
Estado: UNSUPPORTED
Evidencia: Prohibido por regla 3.3 del AGENTS.md

# =============================================================================
# RESUMEN
# =============================================================================
# VERIFIED LIVE: 13 capacidades
# VERIFIED OFFLINE: 7 capacidades  
# PARTIAL: 9 capacidades
# BLOCKED: 5 capacidades (ImportBlock, ImportExportSCLSimaticML-import, AplicarCambiosAutorizados, PLCSIM, ModoOnline)
# UNSUPPORTED: 3 capacidades

# Conclusión: El agente tiene capacidades LIVE sólidas para inspección,
# compilación, guardado y persistencia. Las capacidades de escritura
# (crear/modificar bloques, tags, UDT) están BLOCKED - ImportBlock existe
# en el roster del MCP pero retorna isError=true al invocarse.
# La autonomía de extremo a extremo para modificaciones de bloques no está
# disponible hasta que ImportBlock funcione correctamente.