# ADR-020 — Capas de `tia_agentico` y dependencia de `human_attestation`

> Estado: **aceptado para este paquete**. La ejecución contra TIA Portal V20
> queda **no verificada** en la VM donde se escribió. Fecha: 2026-11-30.
> Ámbito: `40-agentico/`. No modifica `00-meta/`, `10-kb/` ni `20-standards/`.

## Contexto

T-IA-Portal es un repositorio público. La atestación humana compartida está en
el repositorio privado `iagorobo24-hub/AutoCAD-Agentico`, pull request 8,
commit `2d53b75`, directorio `src/human_attestation/`.

Ese commit se leyó antes de diseñar este paquete. El dominio
(`errors`, `payload`, `profile`, `registry`) es biblioteca estándar y no hace
I/O. La infraestructura verifica con `ssh-keygen -Y verify` sobre el JSON
canónico y no firma. Un producto declara:

```text
AttestationProfile(profile_id, schema, namespace, kinds=(KindSpec(...),))
```

`profile_id` tiene que casar con `^[a-z0-9][a-z0-9._-]{0,63}$`. Por eso el
identificador de TIA es `tia-portal-agentico-human-approval` y la cadena con
barras `tia-portal-agentico/human-approval/v1` es el `schema`, igual que en
AutoCAD el schema es `autocad-agentico/human-approval/v1`. El namespace SSH es
`tia-portal-agentico-human-approval-v1`. El único tipo es `proposal`, con nonce
y un campo booleano `physical_plc`.

Una dependencia `git+https` a AutoCAD-Agentico haría fallar `pip install` a
quien no tenga acceso a ese repo privado. Copiar `src/human_attestation/` aquí
crearía un fork silencioso del motor compartido.

## Decisión

1. El paquete vive en `40-agentico/` y no toca la base de conocimiento.
2. Tres capas, de abajo arriba:
   - `domain`: propuestas tipadas y reglas de aceptación. Sin I/O.
   - `infra`: puerto `PortalPort`, `FakePortal` para tests, y
     `ScriptedOpennessAdapter`, que solo lanza scripts ya existentes en
     `30-tools` o se detiene.
   - `application`: validar el fichero de atestación, verificar, y solo
     entonces `portal.execute`. La CLI no tiene parámetro de anclaje ni de firma.
3. El anclaje lo inyecta el producto: `C:\ProgramData\TIA-Portal-Agentico\trusted_signers`
   en Windows (literal, sin leer `PROGRAMDATA`) y
   `/etc/tia-portal-agentico/trusted_signers` en Linux.
4. No se declara dependencia de instalación sobre AutoCAD-Agentico.
   `HumanAttestationVerifier` importa `human_attestation` solo si está en el
   intérprete y llama a `human_attestation.infra.verify.verify_attestation`
   con el perfil de este producto, el anclaje fijo y la raíz del repositorio.
   Si el import falla, la ejecución se detiene con
   `ATTESTATION_INTEGRATION_UNAVAILABLE`. No hay un verificador de mentira en
   el flujo de la CLI.
5. Propuesta de extracción: publicar `src/human_attestation` del commit
   `2d53b75` como paquete propio, solo biblioteca estándar, sin código de
   AutoCAD y sin datos de cliente. Cuando exista, el extra de este paquete
   puede pasar a ser ese nombre. Hasta entonces el extra no se declara, porque
   un nombre de PyPI inventado también rompería la instalación.
6. El agente no firma. Este árbol no invoca `ssh-keygen -Y sign`. La persona
   firma fuera y el programa solo verifica.
7. Toda ejecución exige `decision=aceptado` ligado al `proposal_id`, al
   SHA-256 canónico, al nonce y a `physical_plc`. No hay bandera para saltárselo.
   Una descarga física exige `physical_plc=true` y, además, el adaptador la
   rechaza: `Invoke-TiaSimulationAcceptance.ps1` solo descarga si la ruta PG/PC
   es la CPU simulada, y no hay otro script de descarga a hardware.

## Adaptador y APIs que no se inventan

El probe de disponibilidad usa la ruta de
`30-tools/scripts/Invoke-TiaDirectOpennessProbe.ps1` y de
`30-tools/openness/TiaClaude.DirectOpennessProbe.csproj`:

`C:\Program Files\Siemens\Automation\Portal V20\PublicAPI\V20\Siemens.Engineering.dll`

Si el sistema no es Windows o esa DLL no está, `ScriptedOpennessAdapter`
lanza `TIA_UNAVAILABLE` y no llama a `subprocess`.

Cuando el probe pasa, el plan solo conoce dos scripts, con los parámetros de
su `param()`:

- `30-tools/scripts/Invoke-TiaSimulationAcceptance.ps1` para `download_plcsim`.
  Con `-Run` el script exige `ProjectFile`, `ProjectName`, `DevicePath`,
  `SoftwarePath`, `TargetIpAddress`, `-AcknowledgeVirtualTarget` y
  `-StartVirtualPlc`, y la evidencia `-SimulationTargetEvidencePath`.
  Softbus añade `-VirtualInterfacePattern PLCSIM`. TCP/IP local añade el
  valor por defecto del propio script, `Siemens PLCSIM Virtual Ethernet Adapter`.
- `30-tools/scripts/Invoke-TiaTagProposalApply.ps1` para `add_tag`, y solo si
  el operador ya tiene el JSON `PROPOSED` que ese runner valida. No se genera
  aquí un `CreateTag`.

`create_block` y `compile` quedan bloqueados: el alta de un bloque nuevo no
tiene flujo probado (AGENTS.md §3.3) y `CompileSoftware` no es un comando
suelto; aparece dentro de `Invoke-TiaSclProposalApply.ps1`,
`Invoke-TiaTagProposalApply.ps1` e `Invoke-TiaProjectFromSpec.ps1`.

## Consecuencias

- Un clon público instala el paquete sin credenciales del repo privado.
- La CLI no ejecuta nada hasta que `human_attestation` esté en el entorno y
  haya una firma `aceptado` vigente.
- Probar el adaptador contra un proyecto exige el PC de Iago con TIA Portal
  V20 y Openness. Esta VM no puede hacerlo.
- Si el motor compartido cambia de contrato, el puente falla cerrado al no
  encontrar `AttestationProfile` o `verify_attestation`.
