# Kaleidoscope

Kaleidoscope es un bucle cerrado experimental que conecta un esolang basado en imagenes,
un motor de musica de 16-bit en modo real, sintesis WAV, deteccion de notas y
retroalimentacion de campo vectorial:

`FLOW-B -> BEAT -> WAV -> detector -> intention -> FLOW-RG`

El paquete publico contiene fuente, fixtures deterministas, evidencia generada,
y los limites observados durante la reproduccion. Empieza con [GUIA.md](GUIA.md) para
comandos y salidas reales, o lee la
[especificacion completa de Kaleidoscope](kaleidoscope/KALEIDOSCOPE_SPEC.md).

## Evidencia Actual

Reproducido el 2026-08-29:

| Sonda | Resultado observado |
|---|---|
| Pruebas unitarias de FLOW | 8 pasaron |
| Anillo cerrado | 15/15 iteraciones reconciliadas (5, 12, o 22 notas) |
| Traduccion a Brainfuck | 12/12 notas coincidieron |
| Barrido de bytes de FLOW | 256/256 consistentes |
| Barrido de bytes de BEAT | 255/256 terminan dentro del presupuesto; byte 44 espera input |
| Stress de corrupcion | 44/63 reconciliaciones exactas; ninguna ronda escucho mas notas de las que toco |
| Smoke bare-metal QEMU | 440 Hz recuperados del PC speaker bajo QEMU |
| Melodia bare-metal QEMU | 0 notas escuchadas (12 tocadas) — ver abajo |

La terminacion universal de BEAT es `NOT_DEMONSTRATED`: el opcode `,` es un limite
intencional de input de teclado y excede el presupuesto de 50,000 pasos sin input.
La ruta de microfono acustico no se re-ejecuto durante el empaquetado porque depende
del hardware de audio local.

La melodia construida canonicamente no suena bajo QEMU: el `wait_t` del motor
sincroniza notas con BIOS `int 1Ah`, que no avanza como el emulador Python
asume, asi que las duraciones de las notas colapsan a silencio ahi. El emulador
`mini8086.py` finge `int 1Ah` con tiempo de reloj de pared, enmascarando el bug.
Un busy-loop de CPU (ver `beat/qemu_smoke.asm`) si produce notas audibles bajo QEMU. Ver
`kaleidoscope/KALEIDOSCOPE_SPEC.md` (Bare-metal / QEMU).

## Requisitos

- Python 3.10 o mas reciente
- NASM en `PATH`
- `numpy`, `Pillow` y `pytest`
- Sonda de audio fisico opcional: `soundcard` y `sounddevice`

Instala las dependencias de software en un entorno aislado:

```powershell
py -m pip install numpy pillow pytest
```

## Layout

- `beat/`: fuente assembly de BEAT de 16-bit.
- `flow/`: interprete de FLOW, fixtures, especificacion y pruebas.
- `kaleidoscope/stages/`: etapas del anillo y productores de evidencia.
- `kaleidoscope/evidence/`: salidas reproducidas.
- `methodology/`: limites de claims y metodo de reproduccion.
- `fixtures/`: inventario de fixtures.
- `evidence/SHA256SUMS.txt`: hashes del paquete de evidencia.

## Licencia

FLOW esta documentado como public domain / CC0 en `flow/README.md`. No se afirma
una concesion de licencia mas amplia para archivos que no traigan una.
