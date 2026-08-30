# KALEIDOSCOPE — Especificación

Anillo Ouroboros para el hackathon: **FLOW (canal B) → BEAT → PC Speaker → WAV → detector → intención → campo R/G → FLOW**.

```
  seed PNG (R/G = campo vectorial, B = programa)
        │  ┌───────────────────────────────────────────┐
        ▼  │                                           │
   FLOW corre      (partículas leen B; B = NOP ASCII)  │
        │  │                                           │
   canal B final = programa_i+1                        │
        │  │                                           │
   imagen de disco BEAT (sector 4, 1.44MB, 0xAA55)     │
        │  │                                           │
   emulador mini-8086 → notas [(hz, dur)]              │
        │  │                                           │
   synth WAV (silencios reales en los rests 'P')       │
        │  │                                           │
   detector Goertzel (12 frecuencias 262..494) → oídas │
        │  │                                           │
   reconcile(played, heard) ──── evidencia H4          │
        │  │                                           │
   intención = promedio vectorial de las notas         │
        │  │                                           │
   giro suave (≤12°) del campo R/G hacia la intención ┘
```

## ISA compartido (qué hace que esto no colisione)

- Todos los opcodes BEAT son ASCII ≥ 0x2B (43) → **NOP en FLOW** (rango 25..254).
- Todos los opcodes FLOW son 1..24 (control chars) → **NOP en BEAT** (despacho: opcode desconocido = `jmp next_ip`).
- `255` en B = marcador de spawn (FLOW) = NOP (BEAT).
- `0` en B = HALT (FLOW y fin de programa BEAT).

Un programa de un lado es legible (y no destructivo) por el otro: la melodía es
el punto fijo del anillo; lo que evoluciona es el campo R/G.

## BEAT (motor 16-bit real)

- `BEAT.asm` (NASM, `-f bin`, org único 0x0100), imagen 1.44MB.
- Sector 1: bootsector BPB + mini-loader (lee sectores 2-3 a 0x0100, far jmp 0:0x0100).
- Sectores 2-3: motor completo (592 bytes) — estado `[0x0400]=IP`, `[0x0402]=celda`,
  `[0x0404]=120`, `[0x0406]=9`, `[0x040A]=tempo` (decorativo), `[0x040C]=duración ticks`.
- Sector 4 (offset 0x600): programa (≤511 bytes + NUL), cargado a 0x0600.
- Opcodes: `>` `<` `+` `-` `.` (toca celda, PIT 1193182/celda) `,` `[` `]` `T` `D`
  `P` (rest silencioso) `R` `W` `J` `Z` `S` `N` (lodsw LE) `H` (halt) + dígitos.
- Reloj PIT: 18.205 Hz (D4 ≈ 0.220 s por nota).

## Emulador (mini8086.py)

- x86-16 subset suficiente para el motor; `int 13h` carga sectores contiguos
  (sector N → `mem[0x0100 + (N-2)*512]` en el boot, luego programa a 0x0600).
- `int 1Ah` (ticks PIT), puertos 42h/43h/61h; notas = `[(hz, dur)]` **incluyendo
  los rests** como `(0.0, dur)`; `synth_wav()` renderiza silencio para hz ≤ 0
  (los huecos son la segmentación del detector).

## Detector (detector.py)

- Goertzel a las 12 frecuencias BEAT por segmento; segmentación por envolvente RMS.
- `reconcile(played, heard)`: `ok` ⇔ mismas frecuencias en el mismo orden (±2 Hz).
- Resultado verificado: **12/12** en todas las iteraciones del anillo.

## Flujo del anillo (kaleidoscope.py)

1. `make_seed`: campo R/G + `B = [255 marcador] + programa` (fila-mayor).
2. `run_flow`: `flow.py <seed> --max-ticks N -o <prefix>` → `<prefix>_b.png`.
3. `program_from_image`: B → bytes programa (≤511 + NUL).
4. `build_image` + `Cpu8086.run()` → notas → `synth_wav`.
5. `detect` + `reconcile` (evidencia H4) + `intencion` (frase de 8 vientos).
6. `apply_intention`: giro de vectores R/G hacia la intención (máx 12°/px).
7. Evidencia: `evidence/evidence.json` + PNGs/WAVs por iteración.

## Evidencia (generada el 14-ago-2026)

| Test | Comando | Resultado |
|---|---|---|
| Anillo (3 melodías x 5 iters) | `kaleidoscope.py --melodies chroma,pentas,octava --iterations 5` | **15/15 rondas, 5-22/22 notas OK** (`evidence/melody_*`) |
| ISA brute-force | `isa_cross_test.py` | FLOW **256/256** sin excepciones ni mutaciones inesperadas; BEAT **255/256** programas mínimos terminan. El byte `44` (`,`) espera teclado y alcanza el presupuesto: terminación universal `NOT_DEMONSTRATED` |
| Test de estrés | `stress_flips.py` | 63 rondas con 0..32 bit-flips en sector 4: reconciliación exacta **44/63**; por nivel: 9/9, 9/9, 8/9, 8/9, 6/9, 3/9, 1/9. El detector produjo **0 casos con más notas oídas que tocadas**; 12 rondas perdieron notas |
| Huella de memoria | inline en evidencia | `max_addr` por ronda < 1MB (RAM del emulador); motor + programa + estado ≈ 6KB |
| Oído físico | `hear_phys.py` | **12/12 en 3/3 rondas** por WASAPI loopback: el detector recupera las notas de la señal real que el motor de audio de Windows renderiza al DAC (el mic está en silencio digital en este equipo — documentado, ruta acústica no disponible) |

La corrupción del canal no produjo notas adicionales en estas 63 rondas. Esto
es evidencia para esta ejecución, no una garantía universal del detector.

## Ejecución

```powershell
py kaleidoscope\stages\kaleidoscope.py --iterations 3
py kaleidoscope\stages\stress_flips.py --rounds 3
py kaleidoscope\stages\isa_cross_test.py
py kaleidoscope\stages\hear_phys.py kaleidoscope\evidence\hear_src.wav --played kaleidoscope\evidence\hear_played.json
```

## Bare-metal / QEMU

BEAT es un bootsector de 16 bits. El emulador Python (`mini8086.py`) finge los
ticks del BIOS `int 1Ah` con el reloj de pared, por lo que no ejercita la ruta
real PIT + PC Speaker. `beat/qemu_test.py` arranca la imagen bajo QEMU
(`qemu-system-i386`) y captura el PC Speaker a WAV vía `-audiodev wav` +
`-machine pc,pcspk-audiodev`; el detector Goertzel corre sobre esa captura.

```powershell
py beat\qemu_test.py --smoke --seconds 4     # smoke: espera 440 Hz
py beat\qemu_test.py --image kaleidoscope\evidence\melody_chroma\it00_disk.img ^
    --played kaleidoscope\evidence\chroma_played.json --seconds 9
```

Resultados (2026-08-29):

| Sonda | Resultado |
|---|---|
| Smoke (bootsector 440 Hz continuo) | **440 Hz detectado** — la ruta boot→PIT→speaker→WAV→detector funciona en bare-metal |
| Melodía cromática (canónica) | **0 notas oídas** (`played:12 heard:0`) — `NOT_DEMONSTRATED` |

**Hallazgo.** El `wait_t` del motor (BEAT.asm) mide las notas con el timer del
BIOS (`int 1Ah`). Bajo QEMU/SeaBIOS eso no produce duraciones de nota audibles:
las 12 notas colapsan a ~0 s y el speaker nunca llega a sonar un sample. En
`mini8086.py` este bug queda enmascarado porque el emulador entrega ticks por
reloj de pared. Un delay por busy-loop de CPU (ver `beat/qemu_smoke.asm`)
produce notas audibles en QEMU. La melodía canónica en QEMU es, por tanto,
`NOT_DEMONSTRATED` con causa raíz identificada.

## Pendientes / riesgos conocidos

- `,` (teclado) es bloqueante: el emulador no provee teclado (espera infinita).
- El micro de este equipo graba silencio digital (entorno, no pipeline); la
  ruta acústica aire-de-por-medio es un driver de audio con loopback.
- `wait_t` depende del timer del BIOS (`int 1Ah`); funciona en `mini8086.py`
  pero no produce notas audibles bajo QEMU (ver sección Bare-metal / QEMU).
