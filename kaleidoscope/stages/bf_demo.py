"""bf_demo — un interprete Brainfuck para BEAT (traductor BF -> BEAT).

BEAT expone el ISA de Brainfuck (><+-.[]) pero su semantica difiere del BF
canonico: `+`/`-` actuan sobre el registro CELDA (0x0402), no sobre la cinta
bajo el puntero; la cinta de BEAT es memoria viva a la que se accede con R/W
(peek/poke por [0x0406]). Para ejecutar BF fiel con celdas de 8 bits:

    BF | BEAT        (traduccion de 1-3 bytes por opcode)
    +  | R + W        celda = cinta[p]; celda++; cinta[p] = celda
    -  | R - W
    >  | >
    <  | <
    .  | R .          toca el PC Speaker: el output de BF es MELODIA
    [  | R [
    ]  | R ]

El scan de brackets de `[`/`]` es el nativo del motor (op_7/op_8) — el
traductor reutiliza los bucles reales del 16-bit. La cinta es de 8 bits:
el rango de frecuencias de la musica BF es 0..255 Hz.

El traductor antepone un prologo que pone a cero las celdas de cinta que el
programa usa (BF asume cinta limpia; la memoria real no la da). Requiere que
el motor inicialice el registro celda a 0 (fix: rep stosw con cx=32, antes
era un no-op con cx=0 y la celda heredaba bytes del codigo del motor).

Verificacion: notas del emulador == salida del simulador BF puro.
Salida: evidence/bf_demo.json
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

STAGES = Path(__file__).resolve().parent
sys.path.insert(0, str(STAGES))

from beat_build import build_image        # noqa: E402
from mini8086 import Cpu8086              # noqa: E402

# c0=12; c1=120 (12*10); c1+=8 -> 128; c2=12; 12x { .  c1+=11 }
BF_SRC = (b"++++++++++++[>++++++++++<-]>++++++++"
          b">++++++++++++[<.+++++++++++>-]")

TABLE = {0x2B: b"R+W", 0x2D: b"R-W", 0x3E: b">", 0x3C: b"<",
         0x2E: b"R.", 0x5B: b"R[", 0x5D: b"R]"}


def translate(prog: bytes) -> bytes:
    ptr = 0
    max_ptr = 0
    for b in prog:
        if b == 0x3E:
            ptr += 1
            max_ptr = max(max_ptr, ptr)
        elif b == 0x3C:
            ptr -= 1
    prologue = b"W" + b">W" * max_ptr + b"<" * max_ptr
    out = bytearray(prologue)
    for b in prog:
        out += TABLE[b]
    return bytes(out)


def bf_sim(prog: bytes, n_out: int = 256) -> list:
    tape = [0] * 65536
    ptr = 0
    ip = 0
    out = []
    steps = 0
    while ip < len(prog) and len(out) < n_out and steps < 5_000_000:
        c = prog[ip]
        if c == 0x3E:
            ptr = (ptr + 1) & 0xFFFF
        elif c == 0x3C:
            ptr = (ptr - 1) & 0xFFFF
        elif c == 0x2B:
            tape[ptr] = (tape[ptr] + 1) & 0xFF
        elif c == 0x2D:
            tape[ptr] = (tape[ptr] - 1) & 0xFF
        elif c == 0x2E:
            out.append(tape[ptr])
        elif c == 0x5B and tape[ptr] == 0:
            d = 1
            while d:
                ip += 1
                if prog[ip] == 0x5B:
                    d += 1
                elif prog[ip] == 0x5D:
                    d -= 1
        elif c == 0x5D and tape[ptr] != 0:
            d = 1
            while d:
                ip -= 1
                if prog[ip] == 0x5D:
                    d += 1
                elif prog[ip] == 0x5B:
                    d -= 1
        ip += 1
        steps += 1
    return out


def main() -> None:
    translated = translate(BF_SRC)
    expected = bf_sim(BF_SRC)
    print(f"BF sim  -> {len(expected)} notas: {expected}")
    print(f"traducido: {len(BF_SRC)} bytes BF -> {len(translated)} bytes BEAT")

    tmp = Path(tempfile.mkdtemp(prefix="bf_demo_"))
    out = tmp / "bf_disk.img"
    build_image(translated, out, keep_raw=True)
    emu = Cpu8086(bytearray(out.read_bytes()), speed=300)
    run = emu.run()
    played = [int(f) for f, d in run["notes"] if f > 0]

    ok = played == expected
    print(f"motor   -> {len(played)} notas: {played}")
    print("BF EJECUTADO:", "OK" if ok else "FAIL")

    ev = STAGES.parent / "evidence" / "bf_demo.json"
    ev.write_text(json.dumps({
        "nota": ("traductor BF->BEAT (celda 8-bit, musica 0..255 Hz); "
                 "los bucles reusan el scan nativo op_7/op_8 del motor"),
        "bf_source": BF_SRC.decode("ascii"),
        "bf_len": len(BF_SRC),
        "translated_len": len(translated),
        "expected_notes": expected,
        "played_notes": played,
        "ok": ok,
        "emulator": {"halted": run["halted"], "crash": run["crash"],
                     "steps": run["steps"]},
    }, indent=1), encoding="utf-8")
    print("evidencia:", ev.relative_to(STAGES.parents[1]).as_posix())


if __name__ == "__main__":
    main()
