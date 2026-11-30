# tia_agentico

Paquete Python del workspace T-IA-Portal. Traduce una propuesta de ingeniería
(crear un bloque, añadir un tag, compilar, descargar a PLCSIM o plantear una
descarga a un PLC físico) en tres pasos: validarla, exigir una atestación
humana firmada con SSH y, solo entonces, delegar en las herramientas que ya
viven en `30-tools`.

El nombre importable es `tia_agentico`. El nombre de distribución es
`tia-portal-agentico`.

## Estado real

Verificado el 2026-11-30 en esta máquina (Linux, Python 3.12.3, sin TIA Portal):

```text
cd 40-agentico
ruff check src tests          # All checks passed
ruff format --check src tests # 24 files already formatted
pytest -q                     # 51 passed, 1 skipped
```

El test omitido es `test_human_attestation_ssh.py`: `pip` no puede clonar
AutoCAD-Agentico. Con el árbol de `src/human_attestation` del commit `2d53b75`
en `PYTHONPATH` (fuera de este repo; los blobs coinciden con GitHub) y
`/usr/bin/ssh-keygen` OpenSSH 9.6p1, ese test firmó y verificó de verdad y la
suite quedó en **52 passed**.

También quedó verificado aquí:

- la validación de propuestas, el hash canónico y el rechazo de LAD;
- el flujo fail-closed: sin un `aceptado` que coincida con la propuesta, el
  portal no se llama; una firma de PLCSIM no autoriza una descarga física y al
  revés;
- el adaptador real, al no encontrar `Siemens.Engineering.dll` ni Windows,
  lanza `TIA_UNAVAILABLE` y no arranca ningún proceso;
- con la disponibilidad inyectada en tests, el plan de PLCSIM y el de tags
  apuntan a los scripts existentes y no a una API inventada;
- la descarga a un PLC físico se rechaza aunque el probe diga que TIA está.

No verificado, porque esta VM no tiene TIA Portal ni Openness:

- que `Invoke-TiaSimulationAcceptance.ps1` o `Invoke-TiaTagProposalApply.ps1`
  terminen bien cuando el adaptador los lance;
- cualquier lectura o escritura de un proyecto `.ap20`.

Bloqueado a propósito:

- crear un bloque nuevo y compilar como comando suelto: `30-tools` no ofrece
  una entrada autónoma para eso (ADR-020);
- descargar a hardware físico: el script de aceptación solo sigue si el destino
  es PLCSIM. Una firma no convierte esta CLI en esa descarga.

La atestación SSH real depende de tener instalado `human_attestation` (ver el
ADR). Si en la ejecución de pytest ese módulo se importa, el test
`test_human_attestation_ssh.py` firma y verifica con `/usr/bin/ssh-keygen`.
Si no está instalado, ese test se omite. El resultado concreto de esta VM está
en la descripción del PR.

## Capas

```
domain        propuestas, validación, hash, reglas de aceptación. Sin I/O.
infra         puerto TIA, adaptador falso, adaptador a 30-tools, puente opcional
application   propuesta → atestación → ejecución, y la CLI
```

`domain` no importa `infra` ni `application`. `infra` no importa `application`.
El puente a `human_attestation` importa ese paquete dentro de funciones: sin
él, el resto del paquete se importa igual.

## Instalación

Desde la raíz del workspace:

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e "./40-agentico[dev]"
```

El extra `dev` trae pytest y ruff. No hay extra de `human_attestation`: una
dependencia git al repo privado `iagorobo24-hub/AutoCAD-Agentico` rompería
`pip install` de este repo público.

## CLI

```bash
tia-portal-agentico validate examples/create-fb-motor.json
tia-portal-agentico bindings examples/create-fb-motor.json
tia-portal-agentico anchor
tia-portal-agentico execute propuesta.json atestacion.json --signature atestacion.json.sig
```

`bindings` imprime el `subject_sha256`, el nonce y `physical_plc`. La persona
que revisa completa `reviewer`, `principal`, `observations`, `issued_at` y
`review_generation`, escribe el JSON canónico y lo firma fuera de este
programa con `ssh-keygen -Y sign`. El agente no firma: no hay subcomando
`sign` ni bandera de clave privada.

El anclaje no se pasa por argumento ni por variable de entorno.

| Sistema | Ruta |
|---|---|
| Windows | `C:\ProgramData\TIA-Portal-Agentico\trusted_signers` |
| Linux | `/etc/tia-portal-agentico/trusted_signers` |

`tia-portal-agentico anchor` imprime la de esta máquina. En Windows es el
literal `C:\ProgramData\...`, no el valor de `PROGRAMDATA`.

## Qué hace el adaptador real

Solo después de un `aceptado` válido, y solo si el probe local ve Windows,
`Siemens.Engineering.dll` en la ruta que ya usa
`30-tools/scripts/Invoke-TiaDirectOpennessProbe.ps1`, PowerShell y los scripts:

| Propuesta | Delegación |
|---|---|
| `download_plcsim` | `Invoke-TiaSimulationAcceptance.ps1` con `-Run`, `-AcknowledgeVirtualTarget`, `-StartVirtualPlc`, `DevicePath`, `TargetIpAddress` y la evidencia visual. Softbus fuerza la interfaz `PLCSIM`. |
| `add_tag` | `Invoke-TiaTagProposalApply.ps1 -Apply` si el operador aporta el `proposal.json` PROPOSED que ese script ya exige. Este paquete no lo fabrica. |
| `create_block` | `CAPABILITY_BLOCKED`. AGENTS.md §3.3: no hay alta de bloque nuevo probada. |
| `compile` | `CAPABILITY_BLOCKED`. `CompileSoftware` solo aparece dentro de runners que ya existen. |
| `download_physical` | `PHYSICAL_DOWNLOAD_REFUSED`, con o sin TIA. |

Si falta TIA, el código es `TIA_UNAVAILABLE` (salida 3) y no se lanza PowerShell.
La salida 2 es validación, atestación o rechazo de capacidad.

## Qué tiene que hacer Iago para probar el adaptador de verdad

Un PC con TIA Portal V20, el usuario en el grupo Siemens TIA Openness, la DLL
en `C:\Program Files\Siemens\Automation\Portal V20\PublicAPI\V20\Siemens.Engineering.dll`
y PowerShell capaz de ejecutar `30-tools`. Para una descarga a PLCSIM hace
falta además PLCSIM Advanced compatible con V20, la evidencia de Computer Use
que el script exige y un proyecto desechable. El anclaje de claves públicas va
en `C:\ProgramData\TIA-Portal-Agentico\trusted_signers`, fuera del repositorio.
`human_attestation` tiene que estar instalado en ese intérprete; hoy no se
publica desde este repo.

## Decisiones

[ADR-020](docs/ADR-020-capas-y-human-attestation.md).
