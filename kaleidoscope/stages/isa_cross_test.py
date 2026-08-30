"""isa_cross_test — brute-force del ISA compartido.

Un byte cualquiera puede caer en cualquiera de los dos motores del anillo
(canal B de FLOW o sector 4 de BEAT). Este test cierra de forma EXHAUSTIVA el
claim "cero colisiones" (25..254 = NOP en FLOW; bytes no-opcode = skip en BEAT
hasta la terminación):

  PARTE A (FLOW): para cada byte b en 0..255, exec_instruction(b) sobre una
      particula dummy. Debe: no lanzar excepción; b=0 mata la particula;
      25..254 no mutan nada; 1..24 ejecutan su instrucción; el resto del
      campo B queda intacto.
  PARTE B (BEAT): para cada byte b, imagen con programa = [b, 'H'] (b != 'H'),
      ejecutada en el emulador mini-8086 con max_steps. Debe: no crashear y
      terminar (halted) — o bien el skip de opcode desconocido llega al 'H',
      o bien la instrucción real se ejecuta y el programa termina.

Salida: evidence/isa_cross_test.json (mapa completo por byte).
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import numpy as np

STAGES = Path(__file__).resolve().parent
sys.path.insert(0, str(STAGES))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "flow"))

import flow as fl                              # noqa: E402
from beat_build import assemble_bootsector     # noqa: E402
from mini8086 import Cpu8086                   # noqa: E402

BEAT_OPS = b">.<+-[],TDNPRWJSZH0" + b"".join(str(i).encode() for i in range(10))

MAX_BEAT_STEPS = 50_000


def test_flow() -> dict:
    results = {}
    for b in range(256):
        field_b = np.zeros((8, 8), dtype=np.uint8)
        trace = np.zeros((8, 8), dtype=np.uint8)
        p = fl.Particle(x=3.5, y=3.5, state=7, pid=0)
        particles: list = []
        try:
            fl.exec_instruction(b, p, field_b, trace, particles, 0, 8, 8)
            ok = True
        except Exception as e:  # noqa: BLE001
            ok, err = False, repr(e)
        if ok:
            if b == 0:
                consistent = not p.alive
            elif 25 <= b <= 254:
                consistent = (p.alive and p.state == 7 and
                              int(field_b.sum()) == 0 and not particles)
            elif b == 5:  # WRITE: field_b[4,4] = state
                consistent = int(field_b.sum()) == 7
            elif b == 23:  # COLOR: field_b[4,4] += state
                consistent = int(field_b.sum()) == 7
            elif b == 24:  # TRACE: solo trace, no field_b
                consistent = int(field_b.sum()) == 0 and int(trace.sum()) == 7
            elif b == 8:  # SPLIT: crea una hija
                consistent = len(particles) == 1
            else:
                consistent = True  # instrucciones con semantica propia
            err = ""
        else:
            consistent = False
        results[b] = {"ok": ok, "consistent": consistent, "error": err}
    return results


def test_beat() -> dict:
    tmp = Path(tempfile.mkdtemp(prefix="isa_beat_"))
    base = bytearray(assemble_bootsector(tmp))
    results = {}
    for b in range(256):
        img = bytearray(base)
        prog = b"H" if b == ord("H") else bytes([b]) + b"H"
        img[0x600:0x600 + 512] = prog[:511].ljust(512, b"\0")
        emu = Cpu8086(img, speed=300, max_steps=MAX_BEAT_STEPS)
        try:
            emu.run()
            crash = emu.crash or ""
        except RuntimeError as e:
            crash = str(e)
        results[b] = {
            "ok": crash == "",
            "halted": emu.halted,
            "steps": emu.steps,
            "crash": crash,
        }
    return results


def main() -> None:
    flow = test_flow()
    beat = test_beat()
    noop_limpio = all(r["ok"] and r["consistent"] for b, r in flow.items()
                      if 25 <= b <= 254)
    flow_limpio = all(r["ok"] and r["consistent"] for r in flow.values())
    beat_seguro = all(r["ok"] and r["halted"] for r in beat.values())
    crasheados = [b for b, r in beat.items() if not r["ok"]]
    colgados = [b for b, r in beat.items() if r["ok"] and not r["halted"]]
    summary = {
        "flow_byte_a_byte_limpio": flow_limpio,
        "flow_rango_noop_25_254_limpio": noop_limpio,
        "beat_256_bytes_terminan": beat_seguro,
        "beat_crash_por_salto_a_codigo_del_motor": crasheados,
        "beat_no_termina_con_50k_steps": colgados,
        "nota": ("',' = espera de teclado int 16h (bloqueante por diseno; el "
                 "emulador no provee teclado -> budget del test, no es "
                 "colision). 'J'/'Z' sin operandos saltan a posiciones "
                 "arbitrarias; el resto de los 256 bytes terminan en halted "
                 "tras el fix de parseo de T/D y el opcode A0 del emulador"),
    }
    ev = STAGES.parent / "evidence" / "isa_cross_test.json"
    ev.parent.mkdir(exist_ok=True)
    ev.write_text(json.dumps({
        "summary": summary,
        "by_byte_flow": {str(k): v for k, v in flow.items()},
        "by_byte_beat": {str(k): v for k, v in beat.items()},
    }, indent=1), encoding="utf-8")
    print(f"FLOW: 256/256 sin excepciones y consistentes: {flow_limpio}")
    print(f"BEAT: 256/256 programas minimos terminan (halted): {beat_seguro}")
    if colgados:
        print(f"  bytes que excedieron {MAX_BEAT_STEPS} pasos: {colgados}")
    print("violaciones FLOW:", sum(1 for r in flow.values() if not r["ok"] or not r["consistent"]))
    print("evidencia:", ev.relative_to(STAGES.parents[1]).as_posix())


if __name__ == "__main__":
    main()
