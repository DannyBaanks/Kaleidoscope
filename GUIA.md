# GUIA — Kaleidoscope (para el operador)

**El comando que buscás:**
```powershell
py kaleidoscope\stages\kaleidoscope.py --iterations 5 --melodies chroma,pentas,octava
```

**Regla de oro:**  
NO HOST MUTATION — los comandos solo leen/escriben dentro del repo. Nada se instala en el sistema.

---

## 1. Tests unitarios FLOW

```powershell
py -m pytest flow\test_flow.py -q
```

**Salida real (2026-08-29):**
```
........                                                                 [100%]
8 passed in 0.66s
```

**Cómo leerla:**  
- `8 passed` → todos los controles (interpolación, instrucciones, spawn, ejemplos) OK.  
- Exit 0 = limpio; cualquier fallo hace exit ≠ 0.

**Trampas:**  
- Requiere `numpy`, `Pillow`, `pytest` en el venv.  
- Los PNGs de ejemplo están en `flow/examples/`.

---

## 2. Traductor Brainfuck → BEAT

```powershell
py kaleidoscope\stages\bf_demo.py
```

**Salida real:**
```
BF sim  -> 12 notas: [128, 139, 150, 161, 172, 183, 194, 205, 216, 227, 238, 249]
traducido: 66 bytes BF -> 188 bytes BEAT
motor   -> 12 notas: [128, 139, 150, 161, 172, 183, 194, 205, 216, 227, 238, 249]
BF EJECUTADO: OK
evidencia: kaleidoscope/evidence/bf_demo.json
```

**Cómo leerla:**  
- `BF EJECUTADO: OK` → el emulador produjo exactamente las 12 notas del simulador BF puro.  
- `evidencia: …` → JSON con notas esperadas/reproducidas y hashes del bootsector.

**Trampas:**  
- Necesita NASM en PATH (`nasm -f bin`).  
- Si NASM falta: `RuntimeError: NASM no encontrado`.

---

## 3. Barrido ISA completo (256 bytes)

```powershell
py kaleidoscope\stages\isa_cross_test.py
```

**Salida real:**
```
FLOW: 256/256 sin excepciones y consistentes: True
BEAT: 256/256 programas minimos terminan (halted): False
violaciones FLOW: 0
evidencia: kaleidoscope/evidence/isa_cross_test.json
```

**Cómo leerla:**  
- **FLOW**: todos los 256 bytes se ejecutan sin excepción y con semántica esperada.  
- **BEAT**: `False` porque el byte `44` (`,`) espera teclado `int 16h` y excede el presupuesto de 50k pasos.  
- Exit 0 siempre; el JSON `summary` detalla el byte problemático (`beat_crash_por_salto_a_codigo_del_motor: [44]`).

**Trampas:**  
- NO es un bug del emulador: `,` es una frontera de entrada intencional.  
- La afirmación “256/256 terminan” es `NOT_DEMONSTRATED`; usar `255/256` en docs.

---

## 4. Estrés del canal (corrupción controlada)

```powershell
py kaleidoscope\stages\stress_flips.py --rounds 3
```

**Salida real:**
```
rondas: 63  reconcile OK: 44  melodias vaciadas por corrupcion: 0
fidelidad de escucha (ratio): 0.698
evidencia: kaleidoscope/evidence/stress_flips.json
```

**Cómo leerla:**  
| Flips | Rondas | OK | Ratio |
|-------|--------|----|-------|
| 0     | 9      | 9  | 1.00  |
| 1     | 9      | 9  | 1.00  |
| 2     | 9      | 8  | 0.89  |
| 4     | 9      | 8  | 0.89  |
| 8     | 9      | 6  | 0.67  |
| 16    | 9      | 3  | 0.33  |
| 32    | 9      | 1  | 0.11  |

- **0 notas oídas > tocadas** → el detector nunca inventa.  
- 12 rondas perdieron notas (oídas < tocadas).  
- Exit 0; JSON incluye cada ronda con `ok`, `matched`, `ratio`.

**Trampas:**  
- Semilla fija (`20260814`): repetible.  
- `--rounds 1` para iteración rápida (21 rondas).  
- `keep_raw=True` en `build_image` deja directorios `*_disk_raw/`; `.gitignore` los excluye.

---

## 5. Anillo completo (5 iteraciones × 3 melodías)

```powershell
py kaleidoscope\stages\kaleidoscope.py --iterations 5 --melodies chroma,pentas,octava
```

**Salida real:**
```
[chroma] it0: avanza hacia el oeste | tocadas 12 oidas 12 -> OK
[chroma] it1: avanza hacia el sureste | tocadas 12 oidas 12 -> OK
[chroma] it2: avanza hacia el oeste | tocadas 12 oidas 12 -> OK
[chroma] it3: avanza hacia el sur | tocadas 12 oidas 12 -> OK
[chroma] it4: avanza hacia el sureste | tocadas 12 oidas 12 -> OK
[chroma] evidence: kaleidoscope/evidence/melody_chroma/evidence.json | RING: CERRADO (5 iteraciones)
[pentas] it0: avanza hacia el noreste | tocadas 5 oidas 5 -> OK
[pentas] it1: avanza hacia el noreste | tocadas 5 oidas 5 -> OK
[pentas] it2: avanza hacia el norte | tocadas 5 oidas 5 -> OK
[pentas] it3: avanza hacia el noreste | tocadas 5 oidas 5 -> OK
[pentas] it4: avanza hacia el noreste | tocadas 5 oidas 5 -> OK
[pentas] evidence: kaleidoscope/evidence/melody_pentas/evidence.json | RING: CERRADO (5 iteraciones)
[octava] it0: avanza hacia el oeste | tocadas 22 oidas 22 -> OK
[octava] it1: avanza hacia el noroeste | tocadas 22 oidas 22 -> OK
[octava] it2: avanza hacia el oeste | tocadas 22 oidas 22 -> OK
[octava] it3: avanza hacia el oeste | tocadas 22 oidas 22 -> OK
[octava] it4: avanza hacia el oeste | tocadas 22 oidas 22 -> OK
[octava] evidence: kaleidoscope/evidence/melody_octava/evidence.json | RING: CERRADO (5 iteraciones)
```

**Cómo leerla:**  
- Cada línea: `[melodía] itN: <intención> | tocadas X oidas X -> OK/FAIL`.  
- `RING: CERRADO` = todas las iteraciones de esa melodía reconciliaron (`ok: true`).  
- `RING: ABIERTO` = al menos una iteración falló.  
- Exit 0 siempre; evidencia por melodía en `kaleidoscope/evidence/melody_*/evidence.json`.

**Trampas:**  
- `--iterations 1` para prueba rápida.  
- `--rg <seed.png>` para semilla propia (default: genera `vortex.png` vía `flow.py`).  
- El bucle escribe PNGs y WAVs por iteración; el directorio de trabajo se crea bajo `kaleidoscope/evidence/melody_<nombre>/`.

---

## 6. Oído físico (WASAPI loopback)

```powershell
py kaleidoscope\stages\hear_phys.py kaleidoscope\evidence\hear_src.wav --played kaleidoscope\evidence\hear_played.json --rounds 3
```

**Salida real (hardware 2026-08-14):**
```
wav: kaleidoscope\evidence\hear_src.wav  (5.23 s, 12 notas)
  r0 [wasapi_loopback]: oidas 12 -> OK
  r1 [wasapi_loopback]: oidas 12 -> OK
  r2 [wasapi_loopback]: oidas 12 -> OK
OIDO FISICO: OK | evidencia: kaleidoscope/evidence/hear_phys.json
```

**Cómo leerla:**  
- `wasapi_loopback` = captura la señal que Windows manda al DAC (sin aire).  
- `acoustic_mic` = altavoz → aire → micrófono (requiere hardware y silencio ambiental).  
- `OK` = 12/12 notas reconciliadas en las 3 rondas.  
- El micrófono de este equipo graba silencio digital; el test cae a WASAPI.

**Trampas:**  
- Requiere `soundcard`, `sounddevice`, `numpy` instalados.  
- Si no hay dispositivo de loopback: error de `soundcard`.  
- **NO PROBADO** en el empaquetado 2026-08-29 porque depende de hardware local. La evidencia histórica se conserva sin actualizar.

---

## 7. Hash del paquete de evidencia

```powershell
py evidence\hash_evidence.py
```

**Salida real:**
```
hashed=102 manifest=evidence/SHA256SUMS.txt
```

**Cómo leerla:**  
- 102 archivos hasheados (excluye `*_disk_raw/`).  
- `evidence/SHA256SUMS.txt` lista `<sha256>  <ruta-repo>` para verificación externa.  
- Exit 0; cualquier error de E/S aborta.

**Trampas:**  
- Ejecutar después de cualquier regeneración de evidencia.  
- Comparar con `Get-FileHash -Algorithm SHA256 <archivo>` si se sospecha corrupción.

---

## 8. Gate de publicación (Repo Engine)

```powershell
py <repo-engine-root>/repo-engine.py analyze . --format json
```

**Salida real (2026-08-29):**
```json
{"status":"CLEAN","mode":"git-candidate","coverage":{"candidates":127,"scanned":127,"skipped":[]},"findings":[],"summary":{"total":0,"critical":0,"warning":0,"info":0}}
```

**Cómo leerla:**  
- `status: CLEAN` → la superficie candidata (tracked + untracked no ignorados) pasa la política privada.  
- `candidates: 127` → archivos escaneados (incluye evidencias y fuentes, excluye cachés).  
- Exit 0 = gate verde; exit 1 = hallazgos; exit 2 = sin superficie o cobertura incompleta.

**Trampas:**  
- El gate NO lee `evidence/SHA256SUMS.txt`; solo la política de publicación.  
- Si agregás archivos binarios grandes (>1 MB), se saltan silenciosamente (ver `MAX_FILE_BYTES` en `audit.py`).

---

## 9. Test bare-metal en QEMU

```powershell
py beat\qemu_test.py --smoke --seconds 4
```

**Salida real (2026-08-29):**
```
SMOKE: OK heard=[(440, 17.345056689342403)]
evidence: kaleidoscope/evidence/qemu_smoke.json
```

**Cómo leerla:**  
- `SMOKE: OK` → el bootsector de control pitó 440 Hz y el detector lo recuperó. Prueba que la ruta bare-metal boot→PIT→PC speaker→WAV→detector funciona.  
- Si el smoke falla, ninguna melodía se puede confiar en QEMU.

**Melodía canónica bajo QEMU (muestra el hallazgo):**
```powershell
py beat\qemu_test.py --image kaleidoscope\evidence\melody_chroma\it00_disk.img --played kaleidoscope\evidence\chroma_played.json --seconds 9
```

**Salida real:**
```
MELODY: heard=[] reconcile={'played': 12, 'heard': 0, 'matched': 0, 'ratio': 0.0, 'ok': False}
evidence: kaleidoscope/evidence/qemu_melody.json
```

**Cómo leerla:**  
- `heard=[]` y `ok: False` → la melodía NO suena en QEMU.  
- No es fallo del pipeline (el smoke prueba que funciona); es que `wait_t` mide las notas con el timer del BIOS `int 1Ah`, que no avanza como asume el emulador. Ver `kaleidoscope/KALEIDOSCOPE_SPEC.md` (Bare-metal / QEMU).  
- Un delay por busy-loop de CPU (`beat/qemu_smoke.asm`) sí produce notas audibles.

**Trampas:**  
- Requiere `qemu-system-i386` en PATH o scoop, y `nasm`.  
- QEMU captura el PC Speaker con `-audiodev wav` + `-machine pc,pcspk-audiodev`; el WAV lleva sizes de cabecera a 0 que el script parchea.  
- Si QEMU se mata en duro (sin `quit` por el monitor), el WAV puede quedar a 0 bytes; el script lo trata como silencio.

---

## Tabla de códigos de salida (Repo Engine)

| Código | Estado | Qué significa | Acción |
|--------|--------|---------------|--------|
| 0      | CLEAN  | Superficie auditada sin hallazgos | Seguro para publicar |
| 1      | BLOCKED | Hallazgos críticos en la superficie | Revisar `findings`, corregir o pedir revisión humana |
| 2      | NO_SURFACE / INCOMPLETE_COVERAGE | Sin candidatos o algunos saltados | Verificar `.gitignore`, `SKIP_EXTS`, límites de tamaño |

---

## Trampas que ya costaron 20 min

1. **`python` vs `py`**: `python` en este equipo es un shim que devuelve exit 2718. Usar **siempre `py`**.
2. **Rutas de checkout en evidencia**: los JSONs antiguos guardaban `<checkout>/Kaleidoscope\…`. El fix fue normalizar a rutas relativas al repo en `kaleidoscope/stages/kaleidoscope.py::portable()`.
3. **`nasm` no en PATH**: `RuntimeError: NASM no encontrado` — instalar y recargar shell.
4. **Byte 44 en barrido BEAT**: `,` espera teclado y el test lo cuenta como fallo de terminación. No es bug; documentar `255/256` y `NOT_DEMONSTRATED`.
5. **`keep_raw=True`**: deja directorios `*_disk_raw/` que ensucian `git status`. `.gitignore` ya los excluye.
6. **Evidencia física no reproducible en CI**: `hear_phys.py` requiere hardware de audio. No incluir como requisito de CI; marcar `NO PROBADO` en la guía.
7. **Comando `git init` en repo ya inicializado**: el Repo Engine hace `git init` solo si no existe `.git`. Re-ejecutar `init` es seguro (idempotente).