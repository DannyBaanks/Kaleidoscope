# Fixture Inventory

- `../beat/BEAT.asm`: fixed 1.44 MB disk-image source used by BEAT probes.
- `../flow/examples/hello_flow.png`: minimal FLOW write-and-halt fixture.
- `../flow/examples/vortex.png`: multi-particle vector-field fixture.
- `../kaleidoscope/stages/kaleidoscope.py`: defines the `chroma`, `pentas`, and
  `octava` melody fixtures.
- `../kaleidoscope/stages/bf_demo.py`: contains the fixed Brainfuck source used
  for cross-execution.
- `../beat/qemu_smoke.asm`: self-contained 512-byte bootsector that drives the
  PC speaker at 440 Hz; the control for the bare-metal QEMU smoke test.

Generated outputs are evidence, not input fixtures. They live under
`../kaleidoscope/evidence/` and are covered by `../evidence/SHA256SUMS.txt`.
