import sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from beat_build import build_image
from bf_demo import translate, BF_SRC
import mini8086

translated = translate(BF_SRC)
tmp = Path(tempfile.mkdtemp(prefix="bf_full_"))
out = tmp / "disk.img"
build_image(translated, out, keep_raw=True)
emu = mini8086.Cpu8086(bytearray(out.read_bytes()), speed=300)
orig_step = emu.step
n = [0]
prev_ob = [None]

def hook_step():
    orig_step()
    n[0] += 1
    if emu.halted:
        return
    ob = emu.r["si"] - 1
    if 0x0600 <= ob <= 0x06C0:
        b = emu.mem[ob]
        if b in (0x3E, 0x3C, 0x2B, 0x2D, 0x2E, 0x5B, 0x5D, 0x52, 0x57):
            if ob != prev_ob[0]:
                cell = emu.mem[0x0402] | (emu.mem[0x0403] << 8)
                ptr = emu.mem[0x0406] | (emu.mem[0x0407] << 8)
                print(f"st={n[0]:5d} off={ob-0x600:03X} {chr(b)} cell={cell:3d} ptr={ptr} tape[{ptr}]={emu.mem[ptr]}")
                prev_ob[0] = ob

emu.step = hook_step
emu.run()
print("== steps:", emu.steps, "halted:", emu.halted, "crash:", emu.crash)
print("== notes:", emu.notes)
