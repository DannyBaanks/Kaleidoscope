# FLOW v0.1 — Image-as-Vector-Field Esolang

**Premisa**: El programa ES una imagen. La imagen codifica un campo vectorial (dirección) y un campo escalar (datos/instrucciones). Partículas fluyen por el campo, leyendo/escibiendo el campo escalar en su posición continua.

---

## 1. Representación del Programa

Archivo: PNG (o cualquier imagen legible por PIL).

Canales (RGB):
- **R (Red)** = componente X del campo vectorial ∈ [0, 255] → mapeado a [-1, 1]
- **G (Green)** = componente Y del campo vectorial ∈ [0, 255] → mapeado a [-1, 1]
- **B (Blue)** = campo escalar (datos + instrucciones) ∈ [0, 255]

Mapeo:
```
vx = (R / 127.5) - 1.0    # [-1, 1]
vy = (G / 127.5) - 1.0    # [-1, 1]
scalar = B                # [0, 255] entero
```

Coordenadas: (0,0) = esquina superior izquierda. X crece a la derecha, Y crece hacia abajo.
El campo se interpola bilinealmente para posiciones sub-pixel.

---

## 2. Partículas (Instruction Pointers)

Cada partícula tiene:
- `pos`: (x, y) en R2 (posicion continua)
- `vel`: (vx, vy) en R2 (velocidad actual, se actualiza por el campo)
- `state`: entero ∈ [0, 255] (acumulador/registro)
- `alive`: bool

Inicialización:
- Una partícula en cada píxel donde `B == 255` (marcador de inicio).
- Posición inicial = centro del píxel (x+0.5, y+0.5).
- Velocidad inicial = (0, 0).
- State inicial = 0.

---

## 3. Paso de Simulación (por partícula viva)

Para cada partícula viva, en cada tick:

```
1. READ:  instr = sample_bilinear(B_field, pos)  # 0..255
2. EXECUTE: exec_instruction(instr, particle, B_field, pos)
3. FIELD:  (vx, vy) = sample_bilinear(RG_field, pos)
           particle.vel = (particle.vel * 0.9) + (vx, vy) * 0.1  # damping + field
3. MOVE:   particle.pos += particle.vel * dt
4. BOUNDS: if pos fuera de [0, W) x [0, H): particle.alive = False
5. TERMINATE: if instr == 0 (HALT): particle.alive = False
```

`dt = 1.0` (unidad de tiempo por tick).

Interpolación bilineal para campos continuos.

---

## 4. Instrucciones (campo escalar B = 0..255)

| Valor | Mnemónico | Semántica |
|-------|-----------|-----------|
| 0     | `HALT`    | Mata la partícula |
| 1     | `NOP`     | Nada |
| 2     | `INC`     | `state = (state + 1) % 256` |
| 3     | `DEC`     | `state = (state - 1) % 256` |
| 4     | `READ`    | `state = instr` (auto-leer, redundante pero útil) |
| 5     | `WRITE`   | `B_field[pos] = state` (escribe state en campo escalar en pos actual) |
| 6     | `JMP+`    | `pos += (vel.normalized() * 5.0)` (salto adelante junto a velocidad) |
| 7     | `JMP-`    | `pos -= (vel.normalized() * 5.0)` (salto atrás) |
| 8     | `SPLIT`   | Crea partícula hija en `pos + perpendicular(vel) * 3.0` con mismo state |
| 9     | `TURN+`   | `vel = rotate(vel, +π/4)` (gira 45°) |
| 10    | `TURN-`   | `vel = rotate(vel, -π/4)` |
| 11    | `PUSH`    | `stack.append(state)` (pila por partícula, máx 16) |
| 12    | `POP`     | `state = stack.pop() if stack else 0` |
| 13    | `DUP`     | `stack.append(state)` |
| 14    | `SWAP`    | `state, stack[-1] = stack[-1], state` |
| 15    | `ADD`     | `a=stack.pop(); b=stack.pop(); stack.append((a+b)%256)` |
| 16    | `SUB`     | `a=stack.pop(); b=stack.pop(); stack.append((b-a)%256)` |
| 17    | `MUL`     | `a=stack.pop(); b=stack.pop(); stack.append((a*b)%256)` |
| 18    | `DIV`     | `a=stack.pop(); b=stack.pop(); stack.append(b//a if a else 0)` |
| 19    | `MOD`     | `a=stack.pop(); b=stack.pop(); stack.append(b%a if a else 0)` |
| 20    | `EQ`      | `a=stack.pop(); b=stack.pop(); stack.append(1 if a==b else 0)` |
| 21    | `LT`      | `a=stack.pop(); b=stack.pop(); stack.append(1 if b<a else 0)` |
| 22    | `RAND`    | `state = random(0,255)` |
| 23    | `COLOR`   | `B_field[pos] = (B_field[pos] + state) % 256` (tinte) |
| 24    | `TRACE`   | Deja rastro: `trace_layer[pos] = state` (capa separada) |
| 255   | `HALT`    | Alias de 0 |

Otras valores (25..254): reservados / NOP.

---

## 5. Terminación Global

La simulación termina cuando:
- No quedan partículas vivas, O
- Se alcanza `max_ticks` (default 10000).

Output:
- Imagen final del canal B (campo escalar final) → PNG
- Imagen final del canal TRACE (si se usó `TRACE`) → PNG
- Log CSV: `tick, particle_id, x, y, state, instr`

---

## 6. Ejemplos Mínimos

### 6.1 `examples/hello_flow.png`
Partícula única que escribe "48" en el campo B y halta.
- Campo vectorial: cero (R=128, G=128) → partícula quieta.
- B inicial: 255 en (10,10) para spawn.
- Programa en B alrededor: secuencia `INC x48, WRITE, HALT` codificada en vecindario.

### 6.2 `examples/vortex.png`
Campo vectorial = vórtice (R,G codifican rotación).
B inicial: 255 en centro + anillo de `SPLIT` (8) → explosión de partículas que trazan espiral.
`TRACE` (24) deja rastro visual.

---

## 7. Archivos del Experimento

```
flow/
├── flow.py              # Interpreter (~150 líneas)
├── flow_spec.md         # Esta spec
├── examples/
│   ├── hello_flow.png
│   └── vortex.png
├── test_flow.py         # Tests unitarios
`-- README.md
```

---

## 8. Diferencias Clave vs Piet

| Aspecto | Piet | FLOW |
|---------|------|------|
| Espacio | Discreto (bloques) | Continuo (sub-pixel) |
| Tiempo | Discreto (pasos) | Continuo (dt, integración) |
| Control | IP salta entre bloques | Partículas fluyen por campo |
| Estado | Pila global | Estado por partícula + campo mutable |
| Instrucciones | Delta hue/lightness | Valor absoluto canal B |
| Geometría | Bloques rectangulares | Cualquier forma (campo vectorial) |
| Paralelismo | No | Nativo (múltiples partículas) |
| Depuración | Difícil | Visual nativa (ver partículas/campo) |

---

## 8. Próximos Pasos (si el experimento vale la pena)

- RK4 en vez de Euler
- Múltiples capas de campo (RGBA completo)
- Interacción partícula-partícula (colisiones, fuerzas)
- Compilador: DSL → PNG
- GPU acceleration (shaders)
