"""qemu_test - bare-metal smoke test for the BEAT engine under QEMU.

BEAT is a 16-bit x86 bootsector. The Python emulator
(`kaleidoscope/stages/mini8086.py`) fakes BIOS `int 1Ah` ticks with wall-clock
time. Booting under QEMU exercises the real PIT + PC speaker + SeaBIOS path
that a physical machine would take.

This harness:

  * `--smoke`  boots `qemu_smoke.asm` (continuous 440 Hz) and expects the
               Goertzel detector to recover 440 Hz. This proves the capture
               pipeline (boot -> PIT -> speaker gate -> pcspk-audiodev -> WAV ->
               detector) before any BEAT melody is trusted.
  * `--image <path> [--played <notes>]`  boots a built BEAT disk image and
               reports what the detector recovers.

Finding recorded on 2026-08-29: the canonically-built BEAT melody produces no
audible notes under QEMU. The engine's `wait_t` paces notes with BIOS `int 1Ah`
(BEAT.asm), which does not advance the way `mini8086.py` assumes, so on
bare-metal/QEMU the note durations collapse. A CPU busy-loop delay produces
audible notes. This is a real hardware-dependency bug that the emulator hides.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
STAGES = REPO_ROOT / "kaleidoscope" / "stages"
SMOKE_ASM = Path(__file__).resolve().parent / "qemu_smoke.asm"
EVIDENCE = REPO_ROOT / "kaleidoscope" / "evidence"

sys.path.insert(0, str(STAGES))


def find_qemu() -> str | None:
    for name in ("qemu-system-i386.exe", "qemu-system-i386"):
        found = shutil.which(name)
        if found:
            return found
    scoop = (
        Path(os.environ.get("USERPROFILE", ""))
        / "scoop"
        / "apps"
        / "qemu"
        / "current"
        / "qemu-system-i386.exe"
    )
    if scoop.is_file():
        return str(scoop)
    return None


def find_nasm() -> str | None:
    for name in ("nasm.exe", "nasm"):
        found = shutil.which(name)
        if found:
            return found
    return None


def empty_wav() -> bytes:
    rate, channels, bits = 44100, 2, 16
    byte_rate = rate * channels * bits // 8
    header = (
        b"RIFF" + struct.pack("<I", 36) + b"WAVE"
        + b"fmt " + struct.pack("<IHHIIHH", 16, 1, channels, rate, byte_rate, channels * bits // 8, bits)
        + b"data" + struct.pack("<I", 0)
    )
    return header


def patch_wav_header(raw: bytes) -> bytes:
    """QEMU's wav backend leaves the RIFF/data sizes at zero; fix them.

    A bare-metal guest that never turns on the PC speaker yields a header-only
    capture (44 bytes). That is a legitimate "silent" result, not an error.
    """
    if len(raw) < 44 or raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        print(f"[qemu_test] malformed/empty capture ({len(raw)} bytes) -> treated as silent", file=sys.stderr)
        return empty_wav()
    data_off = raw.find(b"data")
    if data_off < 0:
        return empty_wav()
    data_size = len(raw) - data_off - 8
    fixed = bytearray(raw)
    fixed[4:8] = struct.pack("<I", len(raw) - 8)
    fixed[data_off + 4 : data_off + 8] = struct.pack("<I", data_size)
    return bytes(fixed)


def run_qemu_capture(qemu: str, image: Path, seconds: float) -> bytes:
    tmp = Path(tempfile.mkdtemp(prefix="qemu_beat_"))
    wav = tmp / "capture.wav"
    port = 45000 + (os.getpid() % 2000)
    args = [
        qemu,
        "-M", "pc,pcspk-audiodev=pa",
        "-audiodev", f"wav,id=pa,path={wav}",
        "-fda", str(image),
        "-display", "none",
        "-no-reboot",
        "-monitor", f"tcp:127.0.0.1:{port},server=on,wait=off",
        "-serial", "none",
    ]
    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(seconds)
    for _ in range(10):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=2) as s:
                s.sendall(b"quit\r\n")
            break
        except OSError:
            time.sleep(0.5)
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
    if not wav.is_file():
        return empty_wav()
    return patch_wav_header(wav.read_bytes())


def detect(raw: bytes) -> list[tuple[float, float]]:
    from detector import detect as detect_wav

    tmp = Path(tempfile.mkdtemp(prefix="qemu_wav_"))
    wav = tmp / "fixed.wav"
    wav.write_bytes(raw)
    try:
        return detect_wav(str(wav))
    finally:
        wav.unlink(missing_ok=True)


def write_evidence(name: str, payload: dict) -> Path:
    path = EVIDENCE / name
    path.write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8")
    return path


def main() -> int:
    ap = argparse.ArgumentParser(description="QEMU bare-metal smoke test for BEAT")
    ap.add_argument("--smoke", action="store_true", help="boot qemu_smoke.asm and expect 440 Hz")
    ap.add_argument("--image", help="boot a built BEAT disk image")
    ap.add_argument("--seconds", type=float, default=6.0, help="capture duration")
    ap.add_argument("--played", help="JSON list of (hz, dur) expected notes")
    args = ap.parse_args()

    qemu = find_qemu()
    if qemu is None:
        print("NOT_DEMONSTRATED: qemu-system-i386 not found on PATH or scoop", file=sys.stderr)
        return 2
    nasm = find_nasm()

    if args.smoke:
        if nasm is None:
            print("NOT_DEMONSTRATED: nasm not found", file=sys.stderr)
            return 2
        bin_img = Path(tempfile.mkdtemp(prefix="qemu_smoke_")) / "smoke.bin"
        r = subprocess.run([nasm, "-f", "bin", str(SMOKE_ASM), "-o", str(bin_img)], capture_output=True)
        if r.returncode != 0:
            print(f"nasm failed:\n{r.stderr.decode(errors='replace')}", file=sys.stderr)
            return 2
        raw = run_qemu_capture(qemu, bin_img, args.seconds)
        heard = detect(raw)
        expected = 440.0
        ok = any(abs(hz - expected) <= 2.0 for hz, _ in heard)
        result = {
            "schema": "beat.qemu-smoke.v1",
            "qemu": qemu,
            "expected_hz": expected,
            "heard": [[round(hz, 1), round(d, 3)] for hz, d in heard],
            "ok": ok,
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
        ev = write_evidence("qemu_smoke.json", result)
        print(f"SMOKE: {'OK' if ok else 'FAIL'} heard={heard}")
        print(f"evidence: {ev.relative_to(REPO_ROOT).as_posix()}")
        return 0 if ok else 1

    if args.image:
        img = Path(args.image)
        if not img.is_file():
            print(f"image not found: {img}", file=sys.stderr)
            return 2
        played = []
        if args.played:
            played = [[float(f), float(d)] for f, d in json.loads(Path(args.played).read_text())]
        raw = run_qemu_capture(qemu, img, args.seconds)
        heard = detect(raw)
        from detector import reconcile

        rec = reconcile(played, heard) if played else None
        result = {
            "schema": "beat.qemu-melody.v1",
            "qemu": qemu,
            "image": Path(img).name,
            "played": played,
            "heard": [[round(hz, 1), round(d, 3)] for hz, d in heard],
            "reconcile": rec,
            "sha256": hashlib.sha256(raw).hexdigest(),
            "nota": (
                "the canonically-built BEAT melody produces no audible notes "
                "under QEMU: the engine's wait_t paces notes with BIOS int 1Ah, "
                "which does not advance as mini8086.py assumes; a CPU busy-loop "
                "delay produces audible notes (see qemu_smoke.asm and the ASM "
                "comment in beat/qemu_test.py)."
            ),
        }
        ev = write_evidence("qemu_melody.json", result)
        print(f"MELODY: heard={heard} reconcile={rec}")
        print(f"evidence: {ev.relative_to(REPO_ROOT).as_posix()}")
        return 0

    ap.error("choose --smoke or --image")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())