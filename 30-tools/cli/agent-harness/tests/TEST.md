# TEST.md — cli-anything-tia

## Inventario

| Área | Qué se verifica | Fichero |
|---|---|---|
| Contrato de salida | sobre `{ok, data|error, meta}`, códigos de salida 0/1/2/3/4 | `test_core.py` |
| Estado de sesión | roundtrip, tope de historial, escritura atómica | `test_core.py` |
| Backup | copia + sha256, rechazo de extensión no-TIA | `test_core.py` |
| Lectura | `doctor`, `tree`, `blocks`, `tags`, `block read` | `test_cli_e2e.py` |
| Escritura | `compile` 0/0 → `save --apply`; bloqueo si la compilación falla | `test_cli_e2e.py` |
| Compuertas | `save` sin compilación, `call` que muta sin `--apply`, hardware sin segunda llave | `test_cli_e2e.py` |
| Transporte stdio | JSON-RPC real contra un subproceso (`tests/mock_mcp_server.py`) | `test_cli_e2e.py` |
| Daemon | una sesión sirve varios comandos; `stop` deja el puerto cerrado | `test_cli_e2e.py` |
| Descubrimiento | `tools list`, `tools schema`, `skill` | `test_cli_e2e.py` |

## Plan unitario

1. El sobre tiene siempre `ok`, `command`, `meta`; `data` XOR `error`.
2. Un error de uso (opción inválida) sale con código 2 y sin sobre (Click).
3. `save` sin compilación previa sale con 3 y `error.code == TIA_GATE_BLOCKED`.
4. `session.record` recorta el historial a 200 entradas.
5. `make_backup` devuelve `bytes` y `sha256` de 64 hex; rechaza `.txt`.
6. `main()` propaga el código de Click/SystemExit al proceso (regresión: se devolvía 0).

## Plan E2E

1. Motor sintético, transporte en proceso: lectura completa del proyecto mock.
2. `compile` (0/0) habilita `save --apply`; con `TIA_CLI_MOCK_FORCE_ERRORS=2`, `save` queda bloqueado.
3. `call SaveProject` sin `--apply` → 3; con `--apply` → ejecuta.
4. `download --target PLCSIM --apply` → 0; `--target PLC_1516` sin `--confirm-hardware` → 3.
5. Transporte stdio contra `tests/mock_mcp_server.py` (subproceso Python, mismo framing que `TiaMcpServer.exe`).
6. Binario inexistente → `TIA_TRANSPORT` y código 4.
7. Daemon `mock`: `tree` y `blocks` por `--transport daemon` comparten el proceso; `stop` lo apaga.

## Resultados

```
$ ./.venv/Scripts/python.exe -m pytest tests -q
....................                                                     [100%]
20 passed in 1.73s
```

Verificación manual de consola (misma máquina, sin TIA):

| Comprobación | Resultado |
|---|---|
| `tia --help` | 22 comandos, `--json` y `--transport` documentados |
| `tia --transport mock tree` | árbol con rutas Openness reales del mock |
| `tia --transport mock doctor` | `entorno listo`, exit 0 |
| `tia --transport mock save --apply` | exit **3**, `TIA_GATE_BLOCKED` |
| `tia daemon start --transport mock` … `tia daemon stop` | daemon vivo en puerto efímero, `tree` servido, stop correcto |
| `tia --json --transport daemon tree` tras el stop | exit **4**, `TIA_TRANSPORT` |

## No cubierto (y por qué)

- **TIA Portal real / Openness**: no hay TIA V20 en esta máquina en el momento de escribir.
  El transporte `stdio` está verificado contra un servidor MCP real *de prueba*; contra
  `TiaMcpServer.exe` falta la corrida en host. Checklist en
  [`docs/tia/08-cli-anything-tia-portal.md`](../../../../docs/tia/08-cli-anything-tia-portal.md).
- **Descarga a hardware**: sólo se prueba la compuerta, nunca la descarga.
- **Unicode de rutas Windows**: cubierto por el uso de `pathlib`, sin test dedicado.
- **Concurrencia de dos agentes**: el daemon serializa; no hay test de dos clientes
  simultáneos peleándose por el lock.
