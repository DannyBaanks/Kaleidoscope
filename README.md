# Kaleidoscope

Kaleidoscope is an experimental closed loop connecting an image-based esolang,
a real-mode 16-bit music engine, WAV synthesis, note detection, and vector-field
feedback:

`FLOW-B -> BEAT -> WAV -> detector -> intention -> FLOW-RG`

The public package contains source, deterministic fixtures, generated evidence,
and the limits observed during reproduction. Start with [GUIA.md](GUIA.md) for
commands and real output, or read the full
[Kaleidoscope specification](kaleidoscope/KALEIDOSCOPE_SPEC.md).

## Current Evidence

Reproduced on 2026-08-29:

| Probe | Observed result |
|---|---|
| FLOW unit tests | 8 passed |
| Closed ring | 15/15 iterations reconciled (5, 12, or 22 notes) |
| Brainfuck translation | 12/12 notes matched |
| FLOW byte sweep | 256/256 consistent |
| BEAT byte sweep | 255/256 terminate within budget; byte 44 waits for input |
| Corruption stress | 44/63 exact reconciliations; no round heard more notes than played |
| Bare-metal QEMU smoke | 440 Hz recovered from the PC speaker under QEMU |
| Bare-metal QEMU melody | 0 notes heard (12 played) — see below |

Universal BEAT termination is `NOT_DEMONSTRATED`: opcode `,` is an intentional
keyboard-input boundary and exceeds the 50,000-step test budget without input.
The acoustic microphone path was not rerun during packaging because it depends
on local audio hardware.

The canonically-built melody does not sound under QEMU: the engine's `wait_t`
paces notes with BIOS `int 1Ah`, which does not advance as the Python emulator
assumes, so note durations collapse to silence there. The emulator's `mini8086.py`
fakes `int 1Ah` with wall-clock time, masking the bug. A CPU busy-loop delay
(see `beat/qemu_smoke.asm`) does produce audible notes under QEMU. See
`kaleidoscope/KALEIDOSCOPE_SPEC.md` (Bare-metal / QEMU).

## Requirements

- Python 3.10 or newer
- NASM on `PATH`
- `numpy`, `Pillow`, and `pytest`
- Optional physical-audio probe: `soundcard` and `sounddevice`

Install the software dependencies in an isolated environment:

```powershell
py -m pip install numpy pillow pytest
```

## Layout

- `beat/`: BEAT 16-bit assembly source.
- `flow/`: FLOW interpreter, fixtures, specification, and tests.
- `kaleidoscope/stages/`: ring stages and evidence producers.
- `kaleidoscope/evidence/`: reproduced outputs.
- `methodology/`: claim boundaries and reproduction method.
- `fixtures/`: fixture inventory.
- `evidence/SHA256SUMS.txt`: hashes for the evidence package.

## License

FLOW is documented as public domain / CC0 in `flow/README.md`. No broader
license grant is asserted for files that do not carry one.
