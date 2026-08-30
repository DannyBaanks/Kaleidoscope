# Reproduction Methodology

## Scope

The experiment tests transport across five concrete stages: FLOW image state,
BEAT disk image, emulated PC-speaker notes, WAV detection, and vector-field
feedback. Passing one stage does not prove a general property of esolangs,
emulators, audio hardware, or corrupted channels.

## Controls

1. `flow/test_flow.py` checks interpolation, instruction behavior, spawning,
   and the included examples.
2. `bf_demo.py` compares the BEAT execution of translated Brainfuck with a
   separate Brainfuck simulator.
3. `isa_cross_test.py` exhaustively feeds all 256 byte values to both engines.
4. `stress_flips.py` uses a fixed random seed and corruption levels
   `0,1,2,4,8,16,32`, with three rounds per melody.
5. `kaleidoscope.py` runs three melodies for five feedback iterations each.

## Evidence Rules

- Commands run from the repository root.
- Generated JSON stores repository-relative paths, never checkout paths.
- Negative results remain in the evidence and documentation.
- `evidence/hash_evidence.py` hashes every file under `kaleidoscope/evidence`
  except generated raw-build scratch directories.
- A clean Repo Engine candidate scan establishes only that its configured
  publication rules found no issue in the scanned surface.

## Observed Limits

- BEAT opcode `,` waits for keyboard input. The byte sweep therefore establishes
  bounded termination for 255 byte fixtures, not all 256.
- Exact detector reconciliation degrades under corruption: 44/63 rounds passed.
- The 2026-08-29 reproduction did not exercise real audio hardware. The existing
  `hear_phys.json` is retained as historical evidence, not upgraded to a new run.
- The bare-metal QEMU smoke test recovers 440 Hz, proving the boot→PIT→PC
  speaker→WAV→detector path. The canonically-built melody yields 0 notes under
  QEMU (`qemu_melody.json`): its `wait_t` depends on BIOS `int 1Ah`, which the
  Python emulator fakes with wall-clock ticks. A CPU busy-loop delay produces
  audible notes. Full-melody-in-QEMU is `NOT_DEMONSTRATED`.
