# TEST.md — cli-anything-tia

## Inventario

| Área | Qué se verifica | Fichero |
|---|---|---|
| Contrato de salida | sobre `{ok, data|error, meta}`, códigos 0/1/2/3/4, propagación al proceso | `test_core.py` |
| Estado de sesión | roundtrip, tope de historial, escritura atómica, backup sha256 | `test_core.py` |
| Lectura | `doctor`, `tree`, `blocks`, `tags`, `block read` | `test_cli_e2e.py` |
| Escritura clásica | `compile` 0/0 → `save --apply`; bloqueo si compila sucio | `test_cli_e2e.py` |
| Compuertas clásicas | `save` sin compilación, `call` que muta sin `--apply`, hardware sin 2.ª llave | `test_cli_e2e.py` |
| Transporte stdio | JSON-RPC real contra subproceso (`tests/mock_mcp_server.py`) | `test_cli_e2e.py` |
| Daemon | una sesión para varios comandos, instancia única, stop | `test_cli_e2e.py` |
| Descubrimiento | `tools list`, `tools schema`, `skill` | `test_cli_e2e.py` |
| Binding | PLC vs HMI, ambigüedad de dos PLC, `--software` explícito | `test_control.py` |
| Registro | 79 verbos con nivel y herramientas; cobertura contra roster; deriva simulada | `test_control.py` |
| Verbos por dominio | preview con `wouldCall`, backup obligatorio, escritura real, gate online | `test_control.py` |
| apply | preview sin efecto, backup obligatorio, evidencia, fail-stop, verificación fallida | `test_control.py` |
| verify | readback con `--contains` | `test_control.py` |
| export | manifiesto, chequeo limpio, edición local, deriva del proyecto, sin manifiesto | `test_control.py` |

## Plan unitario

1. Sobre con `ok`, `command`, `meta`; `data` XOR `error`.
2. Error de uso → exit 2 y sin sobre (Click).
3. `save` sin compilación previa → 3 y `TIA_GATE_BLOCKED`.
4. `main()` propaga el código de Click/SystemExit (regresión: devolvía 0).
5. `session.record` recorta a 200 entradas; `make_backup` devuelve sha256 de 64 hex.
6. `binding.candidates` prefiere devices tipados y no confunde HMI con PLC.
7. Todo verbo del registro declara nivel válido y al menos una herramienta.
8. `build_arguments` falla con `TIA_USAGE` si falta un placeholder obligatorio y omite los `{x?}`.

## Plan E2E

1. Motor sintético persistente: lectura completa del proyecto mock.
2. `compile` (0/0) habilita `save --apply`; `TIA_CLI_MOCK_FORCE_ERRORS=2` bloquea `save`.
3. `call SaveProject` sin `--apply` → 3; con `--apply` → ejecuta.
4. `download --target PLCSIM` → 0; `--target PLC_1516` sin `--confirm-hardware` → 3.
5. stdio contra `tests/mock_mcp_server.py`; binario inexistente → `TIA_TRANSPORT` (4).
6. Daemon `mock`: `tree` y `blocks` comparten proceso; segundo `serve` se niega; `stop` apaga.
7. `tag create --apply` sin backup → 3; con backup → crea y `tag list` lo refleja.
8. Proyecto online → toda escritura se rechaza con 3 hasta `go-offline`.
9. `apply` con dos operaciones: evidencia con 2 entradas y hash del bloque en `lastApply`.
10. `apply` con `expect.contains` que no aparece → `verification_failed`, fail-stop.
11. `export` → 5 ficheros + manifiesto; `--check` limpio → 0; edición local → 1 con `localEdits`;
    cambio en el proyecto → 1 con `projectDrift`.
12. `capabilities --check` con `GetTags` omitido → exit 1 y `tag list` en `verifiedMissing`.

## Resultados

```
$ ./.venv/Scripts/python.exe -m pytest tests -q
............................................                             [100%]
44 passed in 2.05s
```

Verificación manual de consola (misma máquina, sin TIA):

| Comprobación | Resultado |
|---|---|
| `tia --help` | 13 grupos de dominio + atajos |
| `tia --transport mock bind` | `PLC_1/Software (resolved)`; `--kind hmi` → `HMI_1/Software` |
| `tia capabilities --check` | 79/79 disponibles en mock; exit 0 |
| `tia tag create --apply` sin backup | exit **3**, `TIA_GATE_BLOCKED` |
| `tia apply prop.json` | preview exit **3**; con backup → `status ok` + evidencia |
| `tia export --out src` … `--check` | 5 ficheros; limpio 0; tras import → **1** con `projectDrift` |
| `tia verify --path … --contains` | `ok True` tras import |
| `tia daemon start` + segundo `serve` | `ya hay un daemon vivo…`; `status` por ping; `stop` correcto |

## No cubierto (y por qué)

- **TIA Portal real / Openness**: no hay TIA V20 en esta máquina. El transporte `stdio` está verificado
  contra un servidor MCP de prueba; contra `TiaMcpServer.exe` falta la corrida en host (F1–F2).
- **59 de los 79 verbos** no tienen evidencia de firma en vivo (`verified: false`); se ejecutan pero
  pueden fallar por argumento. Plan por lotes en F4.
- **HMI clásico / Safety / multiuser**: cobertura real incierta; no se afirma nada.
- **Descarga a hardware**: sólo se prueba la compuerta, nunca la descarga.
- **Concurrencia de dos agentes**: el daemon serializa y rechaza un segundo proceso, pero no hay test
  de dos clientes peleando por el lock.
- **Reattach tras reiniciar TIA**: pendiente (F3).
