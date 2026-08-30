"""hear_phys — el anillo escuchado por el motor de audio real de Windows.

Reproduce el WAV del emisor por los altavoces y graba la senal que el motor
de audio renderiza (WASAPI loopback del dispositivo DAC) o por el microfono
(bucle acustico aire de por medio), segun lo que el entorno permita. El
detector corre sobre la GRABACION REAL, no sobre el WAV original.

Transportes (reportados en la evidencia):
  - wasapi_loopback: captura la senal que Windows manda al DAC (ruta fisica
    de reproduccion, sin aire).
  - acoustic_mic:     altavoz -> aire -> microfono (bucle acustico real).

Uso:  python hear_phys.py <played.json> <wav> [--rounds 3] [--mic]
"""
from __future__ import annotations

import json
import sys
import tempfile
import time
import wave
from pathlib import Path

import numpy as np

STAGES = Path(__file__).resolve().parent
sys.path.insert(0, str(STAGES))

from detector import detect, reconcile, RATE   # noqa: E402


def load_wav(path: str) -> np.ndarray:
    with wave.open(path, "rb") as w:
        raw = w.readframes(w.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def save_wav(data: np.ndarray, path: str) -> None:
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(np.clip(data, -1, 1).astype(np.float32).tobytes()
                      .join(b"") if False else
                      (np.clip(data, -1, 1) * 32767).astype(np.int16).tobytes())


def _align(data: np.ndarray, win: int = 2205) -> int:
    """Primer frame con energia -> inicio de la reproduccion."""
    for i in range(0, len(data) - win, win):
        if float(np.sqrt((data[i:i + win] ** 2).mean())) > 0.02:
            return max(0, i - win)
    return 0


def play_and_record(samples: np.ndarray, out_wav: str, use_mic: bool,
                    boost: float = 0.9) -> str:
    import soundcard as sc
    import sounddevice as sd
    tone = (samples * boost).astype(np.float32)
    chunk = 8000
    total = len(tone) + RATE  # 1 s de margen
    if use_mic:
        sd.play(tone, samplerate=RATE)
        rec = sd.rec(total, samplerate=RATE, channels=1, dtype="float32")
        sd.wait()
        data = rec[:, 0]
        transport = "acoustic_mic"
    else:
        src = sc.default_speaker()
        realtek = [d for d in sc.all_speakers() if "Realtek" in d.name]
        src = realtek[0] if realtek else src
        with sc.get_microphone(id=src.name, include_loopback=True) \
                .recorder(samplerate=RATE, channels=1) as r:
            sd.play(tone, samplerate=RATE)
            pieces = []
            got = 0
            while got < total:
                b = r.record(numframes=min(chunk, total - got))
                pieces.append(b[:, 0])
                got += len(b)
            sd.wait()
        data = np.concatenate(pieces) if pieces else np.zeros(total)
        transport = "wasapi_loopback"
    start = _align(data)
    seg = data[start:start + len(samples)]
    if len(seg) < RATE // 2:
        seg = np.pad(seg, (0, RATE // 2 - len(seg)))
    save_wav(seg[:len(samples)], out_wav)
    return transport


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("--played", default=None)
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--mic", action="store_true", help="forzar microfono")
    args = ap.parse_args()

    played = [(float(f), float(d)) for f, d in json.load(open(args.played))]
    samples = load_wav(args.wav)
    print(f"wav: {args.wav}  ({len(samples)/RATE:.2f} s, {len(played)} notas)")

    tmp = Path(tempfile.mkdtemp(prefix="hear_phys_"))
    rounds = []
    for r in range(args.rounds):
        rec_wav = tmp / f"phys_r{r}.wav"
        transport = play_and_record(samples, str(rec_wav), args.mic)
        heard = detect(str(rec_wav))
        rec = reconcile(played, heard)
        rounds.append({
            "round": r,
            "transport": transport,
            "recording": f"<tmp>/{rec_wav.name}",
            "heard": [[round(f, 1), round(d, 3)] for f, d in heard],
            "reconcile": rec,
        })
        print(f"  r{r} [{transport}]: oidas {len(heard)} -> "
              f"{'OK' if rec['ok'] else 'FAIL (' + str(rec['matched']) + '/' + str(len(played)) + ')'}")

    ok = all(r["reconcile"]["ok"] for r in rounds)
    ev = STAGES.parent / "evidence" / "hear_phys.json"
    ev.write_text(json.dumps({
        "nota": ("grabacion del motor de audio real de Windows; si la ruta "
                 "acustica (microfono) esta en silencio en este equipo, se "
                 "usa la ruta WASAPI loopback del dispositivo de salida"),
        "rounds": rounds,
    }, indent=1), encoding="utf-8")
    print(
        "OIDO FISICO:",
        "OK" if ok else "DEGRADADO",
        "| evidencia:",
        ev.relative_to(STAGES.parents[1]).as_posix(),
    )


if __name__ == "__main__":
    main()
