# FLOW v0.1 — Image-as-Vector-Field Esolang

**Experimento mínimo**: un lenguaje donde el programa ES una imagen que codifica un campo vectorial + campo escalar, y partículas fluyen ejecutando instrucciones.

---

## Instalación

```bash
pip install pillow numpy
```

---

## Ejecutar

```bash
# Generar ejemplos
py flow.py --gen-hello examples/hello_flow.png
py flow.py --gen-vortex examples/vortex.png

# Ejecutar
py flow.py examples/hello_flow.png --max-ticks 200 --output examples/hello_out
py flow.py examples/vortex.png --max-ticks 500 --output examples/vortex_out

# Salidas:
#   hello_out_b.png      # campo B final
#   hello_out_trace.png  # trazas (si se usó TRACE)
#   hello_out.csv        # log tick-by-tick
```

---

## Ejemplos incluidos

| Archivo | Descripción |
|---------|-------------|
| `examples/hello_flow.png` | Partícula fluye derecha, INC×5 → WRITE → HALT |
| `examples/vortex.png` | 8 partículas en vórtice con SPLIT + TRACE |

---

## Concepto Central

> **La imagen ES el programa** — no una codificación de tokens.

| Canal | Significado |
|-------|-------------|
| **R** | Componente X del campo vectorial (0..255 → -1..+1) |
| **G** | Componente Y del campo vectorial (0..255 → -1..+1) |
| **B** | Campo escalar: datos + instrucciones (0..255) |

- Espacio **continuo** (posición sub-pixel, interpolación bilineal)
- Tiempo **continuo** (dt, integración Euler, damping)
- Control = **dinámica del campo**, no IP saltando
- Estado = partículas (pos, vel, state, stack) + campo B mutable
- Paralelismo nativo: múltiples partículas simultáneas

---

## Instrucciones (canal B)

| Val | Mnemónico | Efecto |
|-----|-----------|--------|
| 0   | `HALT`    | Mata partícula |
| 1   | `NOP`     | — |
| 2   | `INC`     | state = (state+1)%256 |
| 3   | `DEC`     | state = (state-1)%256 |
| 5   | `WRITE`   | B[pos] = state |
| 8   | `SPLIT`   | Crea hija perpendicular |
| 9/10| `TURN±`   | Gira vel ±45° |
| 11-14| Stack ops | PUSH, POP, DUP, SWAP |
| 15-21| Aritmética | ADD, SUB, MUL, DIV, MOD, EQ, LT |
| 22  | `RAND`    | state = random |
| 23  | `COLOR`   | B[pos] += state |
| 24  | `TRACE`   | trace_layer[pos] = state |
| 255 | `NOP`     | (también marcador de spawn) |
| 0   | `HALT`    | Mata partícula |

---

## Diferencia vs Piet

| Piet | FLOW |
|------|------|
| Bloques discretos | Espacio continuo |
| IP salta entre bloques | Partículas fluyen por campo |
| Tokens = delta hue/lightness | Valor absoluto canal B |
| Stack global | Estado por partícula + campo mutable |
| Secuencial | Paralelo nativo (múltiples partículas) |

---

## Tests

```bash
py -m pytest test_flow.py -v
# 8 tests: bilinear, vector sampling, INC, SPLIT, SPLIT child, hello run, vortex spawn, vortex move
```

---

## Ejemplo Mínimo: hello_flow.png

```
Spawn @ (2,2) ───�� Campo vectorial → ───�� INC×5 ── WRITE ── HALT
                      (R=255, G=128)
```

La partícula nace en (2,2), el campo vectorial la empuja a la derecha (R=255 → vx=+1). Cruza 5 celdas `INC` (state=5), ejecuta `WRITE` (escribe state=5 en B), luego `HALT`.

Output final: B[8,2] = 5 (state escrito por WRITE).

---

## Vórtice: vortex.png

8 partículas spawn en anillo radio 3 alrededor del centro. Campo vectorial tangencial (vórtice). Cada partícula lleva `SPLIT` + vector tangencial. Al ejecutar `SPLIT`, crea hija perpendicular que traza espiral con `TRACE`.

---

## Archivos

```
flow/
├── flow.py              # Interpreter (~250 líneas)
├── flow_spec.md         # Spec completa
├── test_flow.py         # 8 tests (pytest)
├── examples/
│   ├── hello_flow.png
│   └── vortex.png
├── README.md            # Este archivo
`-- flow_spec.md         # Spec formal
```

---

## Próximos Pasos (out of scope for v0.1)

- RK4 integration
- Multiple field layers (RGBA full)
- Particle-particle forces
- DSL → PNG compiler
- GPU shader backend

---

## Licencia

Dominio público / CC0. Hacer lo que quieras.
