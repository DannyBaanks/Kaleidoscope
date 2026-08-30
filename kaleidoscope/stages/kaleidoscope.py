"""kaleidoscope — el anillo completo: FLOW -> BEAT -> WAV -> detector -> intencion -> FLOW.

Iteracion i:
  1. semilla: campo R/G (seed anterior) + B = [255 marcador] + programa i
  2. FLOW corre sobre la semilla -> canal B final (programa i+1)
  3. programa i+1 -> imagen de disco BEAT (sector 4) -> emulador mini-8086
  4. sintetizar WAV desde las notas tocadas -> detector (Goertzel 12 frecuencias)
  5. intencion = direccion (música oida) -> giro suave del campo R/G
  6. evidencia H4: reconcile(played, heard) de cada iteracion

La melodia es el punto fijo del anillo: los bytes ASCII del programa BEAT son
NOP para FLOW, asi que las particulas las leen sin alterarlas; el campo R/G es
lo que la intencion va moldeando iteracion a iteracion.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

STAGES = Path(__file__).resolve().parent
REPO_ROOT = STAGES.parents[1]
sys.path.insert(0, str(STAGES))

from beat_build import build_image          # noqa: E402
from mini8086 import Cpu8086, synth_wav     # noqa: E402
from detector import detect, reconcile      # noqa: E402
from flow_bridge import make_seed, run_flow, apply_intention, program_from_image  # noqa: E402
from intencion import intencion             # noqa: E402

DEMO_NOTES = [262, 277, 294, 311, 330, 349, 370, 392, 415, 440, 466, 494]


def prog_from_notes(notes: list) -> bytes:
    return b"T3D4" + b"".join(
        b"N" + hz.to_bytes(2, "little") + b".P" for hz in notes
    ) + b"H"


MELODIES = {
    "chroma": prog_from_notes(DEMO_NOTES),                     # 12 notas, 67 B
    "pentas": prog_from_notes([262, 294, 330, 392, 440]),      # 5 notas, ~40 B
    "octava": prog_from_notes(DEMO_NOTES + DEMO_NOTES[-2:0:-1]),  # 23 notas, ~110 B
}


def portable(value):
    """Remove checkout-specific prefixes before evidence is serialized."""
    if isinstance(value, dict):
        return {key: portable(item) for key, item in value.items()}
    if isinstance(value, list):
        return [portable(item) for item in value]
    if isinstance(value, str):
        return value.replace(str(REPO_ROOT) + "\\", "").replace(
            str(REPO_ROOT) + "/", ""
        )
    return value


def melody_prog(name: str) -> bytes:
    if name in MELODIES:
        return MELODIES[name]
    hzs = [int(x) for x in name.split(",") if x]
    return prog_from_notes(hzs)


def stage(i: int, name: str, what: str, outdir: Path) -> Path:
    p = outdir / f"it{i:02d}_{name}.{what}"
    return p


def run_iteration(i: int, workdir: Path, rg_seed: str, max_ticks: int,
                  program: bytes) -> dict:
    seed = stage(i, "seed", "png", workdir)
    prefix = f"it{i:02d}_flow"
    make_seed(rg_seed, program, str(seed))
    flow = run_flow(str(seed), max_ticks, prefix, workdir)

    program = program_from_image(flow["out_b"])

    img_path = stage(i, "disk", "img", workdir)
    build = build_image(program, img_path)

    emu = Cpu8086(bytearray(open(img_path, "rb").read()), speed=300)
    run = emu.run()

    wav_path = stage(i, "note", "wav", workdir)
    synth_wav(run["notes"], str(wav_path))

    played = [(f, d) for f, d in run["notes"] if f > 0]
    heard = detect(str(wav_path))
    rec = reconcile(played, heard)
    meta = intencion(heard)

    return portable({
        "iteration": i,
        "seed": str(seed),
        "flow": flow,
        "program_len": len(program),
        "program_ascii": program.decode("ascii", errors="replace"),
        "image": build,
        "emulator": {"halted": run["halted"], "crash": run["crash"],
                     "steps": run["steps"],
                     "max_addr": emu.max_addr,
                     "max_addr_ok": emu.max_addr < 1 << 20},
        "wav": str(wav_path),
        "played": [[round(f, 1), round(d, 3)] for f, d in played],
        "heard": [[round(f, 1), round(d, 3)] for f, d in heard],
        "reconcile": rec,
        "intencion": meta,
    })


def main() -> None:
    ap = argparse.ArgumentParser(description="KALEIDOSCOPE: el anillo completo")
    ap.add_argument("--iterations", type=int, default=2)
    ap.add_argument("--max-ticks", type=int, default=200000)
    ap.add_argument("--melodies", default="chroma",
                    help="melodias separadas por coma: chroma|pentas|octava|262,294,...")
    ap.add_argument("--rg", default=None, help="PNG con el campo R/G de partida "
                    "(por defecto: generar vortex)")
    ap.add_argument("--out", default=None, help="directorio de trabajo")
    args = ap.parse_args()

    base = Path(args.out) if args.out else STAGES.parent / "evidence"

    if args.rg:
        rg_seed: str = args.rg
    else:
        vortex = base / "vortex.png"
        script = Path(__file__).resolve().parents[2] / "flow" / "flow.py"
        import subprocess
        if not vortex.exists():
            subprocess.run([sys.executable, str(script), "--gen-vortex",
                            str(vortex)], check=True)
        rg_seed = str(vortex)

    names = [m for m in args.melodies.split(",") if m]
    for name in names:
        workdir = base / f"melody_{name}"
        workdir.mkdir(parents=True, exist_ok=True)
        evs = []
        for i in range(args.iterations):
            ev = run_iteration(i, workdir, rg_seed, args.max_ticks,
                               melody_prog(name))
            evs.append(ev)
            print(f"[{name}] it{ev['iteration']}: {ev['intencion']['phrase']} | "
                  f"tocadas {ev['reconcile']['played']} oidas {ev['reconcile']['heard']} "
                  f"-> {'OK' if ev['reconcile']['ok'] else 'FAIL'}")
            rg_seed = apply_intention(rg_seed, ev["intencion"]["direction"],
                                      stage(i + 1, "field", "png", workdir))
        evidence = workdir / "evidence.json"
        evidence.write_text(json.dumps({
            "ring": "FLOW-B > BEAT > WAV > DETECTOR > INTENCION > FLOW-RG",
            "melody": name,
            "iterations": evs,
        }, indent=1), encoding="utf-8")
        ok = all(e["reconcile"]["ok"] for e in evs)
        print(f"[{name}] evidence: {evidence.relative_to(REPO_ROOT).as_posix()} | "
              f"{'RING: CERRADO' if ok else 'RING: ABIERTO'} "
              f"({args.iterations} iteraciones)")


if __name__ == "__main__":
    main()
