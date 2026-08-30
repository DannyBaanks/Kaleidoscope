"""mini8086 — emulador x86-16 (subset) para ejecutar el BEAT.bin real.

Ejecuta la imagen de disco bit a bit: BIOS simula carga del bootsector a
0x7C00, int 13h lee sectores del "disco", y los puertos del PC Speaker
(43h/42h/61h) se traducen a eventos de audio (freq, duracion). Subset
suficiente para BEAT.asm: mov/xor/add/sub/cmp/test/inc/dec/and/or/shl/
movzx/div, lodsb/lodsw/stosw/rep, saltos condicionales, call/ret,
push/pop, in/out, int 13h/1Ah/10h/16h, cli/sti/hlt.
"""

from __future__ import annotations

import time
import math
import struct
from typing import List, Tuple, Optional

RAM_SIZE = 1 << 20
BOOT_OFF = 0x7C00
TICKS_HZ = 18.205
REGS16 = ["ax", "cx", "dx", "bx", "sp", "bp", "si", "di"]
REGS8 = ["al", "cl", "dl", "bl", "ah", "ch", "dh", "bh"]
RM16 = ["bx+si", "bx+di", "bp+si", "bp+di", "si", "di", "bp", "bx"]

COND = {
    0x70: lambda c: c.fo, 0x71: lambda c: not c.fo,
    0x72: lambda c: c.fc, 0x73: lambda c: not c.fc,
    0x74: lambda c: c.fz, 0x75: lambda c: not c.fz,
    0x76: lambda c: c.fc or c.fz, 0x77: lambda c: not (c.fc or c.fz),
    0x7C: lambda c: c.fs != c.fo, 0x7D: lambda c: c.fs == c.fo,
    0x7E: lambda c: (c.fs != c.fo) or c.fz, 0x7F: lambda c: (c.fs == c.fo) and not c.fz,
}


class Cpu8086:
    def __init__(self, image: bytearray, speed: float = 1.0, max_steps: int = 20_000_000):
        self.image = image
        self.mem = bytearray(RAM_SIZE)
        self.r = {n: 0 for n in REGS16}
        self.ip = BOOT_OFF
        self.ds = self.es = self.ss = self.cs = 0
        self.fz = self.fc = self.fs = self.fo = False
        self.ticks = 0
        self.t0 = time.perf_counter()
        self.speed = speed
        self.max_steps = max_steps
        self.screen = ""
        self.halted = False
        self.crash = ""
        self.steps = 0
        self.notes: List[Tuple[float, float]] = []
        self.max_addr = 0
        self._note_freq: Optional[float] = None
        self._note_tick: Optional[float] = None
        self._off_tick: Optional[float] = None
        self.pit_divisor: Optional[int] = None
        self.pit_low: Optional[int] = None
        self.port61 = 0
        self.mem[BOOT_OFF:BOOT_OFF + 512] = image[0:512]

    # ---------------- registros ----------------
    def rv(self, reg: str) -> int:
        if reg in REGS16:
            return self.r[reg]
        v = self.r[reg[0] + "x"]
        return (v >> 8) if reg.endswith("h") else (v & 0xFF)

    def sv(self, reg: str, v: int):
        if reg in REGS16:
            self.r[reg] = v & 0xFFFF
        elif reg.endswith("h"):
            self.r[reg[0] + "x"] = (self.r[reg[0] + "x"] & 0x00FF) | ((v & 0xFF) << 8)
        else:
            self.r[reg[0] + "x"] = (self.r[reg[0] + "x"] & 0xFF00) | (v & 0xFF)

    def setf16(self, v: int):
        v &= 0xFFFF
        self.fz = v == 0
        self.fs = bool(v & 0x8000)
        self.fo = bool(((v ^ (v << 1)) & 0x10000))
        self.fc = bool(v & 0x10000) if hasattr(self, "_fcset") else (bool(v & 0x10000) if False else False)

    def arith16(self, a: int, b: int) -> int:
        r = a + b
        r &= 0xFFFF
        self.fc = bool((a & 0xFFFF) + (b & 0xFFFF) > 0xFFFF or (a + b) > 0xFFFF)
        self.fz = r == 0
        self.fs = bool(r & 0x8000)
        self.fo = bool(((a & 0x7FFF) + (b & 0x7FFF) > 0x7FFF) and not ((a ^ b) & 0x8000))
        return r

    def arith16_s(self, a: int, b: int) -> int:
        r = (a - b) & 0xFFFF
        self.fz = r == 0
        self.fs = bool(r & 0x8000)
        self.fc = a < b
        self.fo = ((a & 0x7FFF) - (b & 0x7FFF) < -0x7FFF - 1) or ((a ^ b) & 0x8000 and (a - b) % 0x10000 > 0x7FFF)
        return r

    def cmp16(self, a: int, b: int) -> int:
        return self.arith16_s(a, b)

    def arith8(self, a: int, b: int) -> int:
        r = (a + b) & 0xFF
        self.fz = r == 0
        self.fs = bool(r & 0x80)
        self.fc = (a & 0xFF) + (b & 0xFF) > 0xFF
        self.fo = (((a & 0xFF) ^ r) & ((b & 0xFF) ^ r) & 0x80) != 0
        return r

    def cmp8(self, a: int, b: int) -> int:
        r = (a - b) & 0xFF
        self.fz = r == 0
        self.fs = bool(r & 0x80)
        self.fc = a < b
        self.fo = (((a & 0xFF) ^ (b & 0xFF)) & ((a & 0xFF) ^ r) & 0x80) != 0
        return r

    def logic(self, v: int):
        v &= 0xFFFF
        self.fz = v == 0
        self.fs = bool(v & 0x8000)
        self.fc = self.fo = False

    # ---------------- memoria / modrm ----------------
    def eff(self, seg: int, off: int) -> int:
        a = (seg << 4) + off
        if a > self.max_addr:
            self.max_addr = a
        return a

    def rd8(self, a: int) -> int:
        if a > self.max_addr:
            self.max_addr = a
        return self.mem[a]

    def rd16(self, a: int) -> int:
        if a + 1 > self.max_addr:
            self.max_addr = a + 1
        return self.mem[a] | (self.mem[a + 1] << 8)

    def wr8(self, a: int, v: int):
        if a > self.max_addr:
            self.max_addr = a
        self.mem[a] = v & 0xFF

    def wr16(self, a: int, v: int):
        if a + 1 > self.max_addr:
            self.max_addr = a + 1
        v &= 0xFFFF
        self.mem[a] = v & 0xFF
        self.mem[a + 1] = v >> 8

    def fetch(self, n: int = 1) -> int:
        v = int.from_bytes(self.mem[self.ip:self.ip + n], "little")
        self.ip += n
        return v

    def base(self, rm: str, seg: int) -> int:
        if rm == "bp":
            return self.eff(self.ss, self.r["bp"])
        return self.eff(seg, self.r["bx"] if "bx" in rm else 0 +
                        (self.r["si"] if "si" in rm else 0) +
                        (self.r["di"] if "di" in rm else 0))

    def modrm(self, seg: int):
        m = self.fetch()
        mod, reg, rm = m >> 6, (m >> 3) & 7, m & 7
        reg16 = REGS16[reg]
        if mod == 3:
            return reg16, rm, True, 0
        r = RM16[rm]
        if mod == 0 and rm == 6:
            addr = self.fetch(2)
        else:
            addr = self.base(r, seg)
            if mod == 1:
                d = self.fetch()
                addr += (d - 0x100) if d >= 0x80 else d
            elif mod == 2:
                addr += self.fetch(2)
        return reg16, rm, False, addr

    def rmval(self, rm: int, mod3: bool, addr: int, byte: bool) -> int:
        if mod3:
            return self.rv(REGS8[rm] if byte else REGS16[rm])
        return self.rd8(addr) if byte else self.rd16(addr)

    def rmstore(self, rm: int, mod3: bool, addr: int, byte: bool, v: int):
        if mod3:
            self.sv(REGS8[rm] if byte else REGS16[rm], v)
        elif byte:
            self.wr8(addr, v)
        else:
            self.wr16(addr, v)

    # ---------------- BIOS / puertos ----------------
    def int_handler(self, n: int):
        if n == 0x13:
            al = self.r["ax"] & 0xFF
            cx = self.r["cx"]
            track, sect = cx >> 8, cx & 0xFF
            for i in range(al):
                off = (track * 2 + (sect - 1 + i)) * 512
                dst = self.eff(self.es, self.r["bx"]) + i * 512
                self.mem[dst:dst + 512] = self.image[off:off + 512]
            self.fc = False
        elif n == 0x1A:
            self.r["cx"] = (self.ticks >> 16) & 0xFFFF
            self.r["dx"] = self.ticks & 0xFFFF
        elif n == 0x10:
            self.screen += chr(self.r["ax"] & 0xFF)
        elif n == 0x16:
            self.r["ax"] = 0
        elif n == 0x00:
            self.crash = f"int 0 (divide by zero) ip={self.ip - 2:04X}"
            self.halted = True

    def update_ticks(self):
        self.ticks = int((time.perf_counter() - self.t0) * self.speed * TICKS_HZ)

    def out(self, port: int, v: int):
        v &= 0xFF
        if port == 0x43:
            self.pit_low = None
        elif port == 0x42:
            if self.pit_low is None:
                self.pit_low = v
            else:
                self.pit_divisor = self.pit_low | (v << 8)
                self.pit_low = None
        elif port == 0x61:
            was_on = (self.port61 & 3) == 3
            self.port61 = v
            on = (v & 3) == 3
            if on and not was_on and self.pit_divisor:
                if self._off_tick is not None and self.ticks - self._off_tick > 2:
                    gap = (self.ticks - self._off_tick) / TICKS_HZ
                    self.notes.append((0.0, round(gap, 4)))
                self._off_tick = None
                self._note_freq = 1193182.0 / self.pit_divisor
                self._note_tick = self.ticks
            elif not on and was_on and self._note_freq is not None:
                dur = (self.ticks - self._note_tick) / TICKS_HZ
                self.notes.append((round(self._note_freq, 2), dur))
                self._off_tick = self.ticks
                self._note_freq = None

    # ---------------- ejecucion ----------------
    def step(self):
        self.steps += 1
        if self.steps > self.max_steps:
            self.crash = "step budget"
            self.halted = True
            return
        self.update_ticks()
        seg = self.ds
        op = self.fetch()
        if op == 0xF3:
            op = self.fetch()
            if op == 0xAB:
                while self.r["cx"]:
                    self.wr16(self.eff(self.es, self.r["di"]), self.r["ax"])
                    self.r["di"] = (self.r["di"] + 2) & 0xFFFF
                    self.r["cx"] -= 1
                return
            raise RuntimeError(f"rep {op:02X}")
        if op == 0x2E:
            seg = self.cs
            op = self.fetch()

        if op == 0x90:
            return
        if op == 0xF4:
            self.halted = True
            return
        if op == 0xFA or op == 0xFB:
            return

        if 0x40 <= op <= 0x4F:
            name = REGS16[op & 7]
            v = (self.r[name] + 1) if op < 0x48 else (self.r[name] - 1)
            v &= 0xFFFF
            self.r[name] = v
            self.fz = v == 0
            return

        if 0xB0 <= op <= 0xB7:
            self.sv(REGS8[op - 0xB0], self.fetch())
            return
        if 0xB8 <= op <= 0xBF:
            self.r[REGS16[op - 0xB8]] = self.fetch(2)
            return

        if 0xA0 <= op <= 0xA3:  # mov r, moffs / mov moffs, r
            moffs = self.fetch(2)
            a = self.eff(self.ds if op <= 0xA1 else self.ds, moffs)
            if op in (0xA0, 0xA1):
                reg = "al" if op == 0xA0 else "ax"
                v = self.rd8(a) if op == 0xA0 else self.rd16(a)
                self.sv(reg, v)
            else:
                reg = "al" if op == 0xA2 else "ax"
                v = self.rv(reg)
                if op == 0xA2:
                    self.wr8(a, v & 0xFF)
                else:
                    self.wr16(a, v & 0xFFFF)
            return

        if 0x50 <= op <= 0x57:
            self.r["sp"] = (self.r["sp"] - 2) & 0xFFFF
            self.wr16(self.eff(self.ss, self.r["sp"]), self.r[REGS16[op & 7]])
            return
        if 0x58 <= op <= 0x5F:
            self.r[REGS16[op & 7]] = self.rd16(self.eff(self.ss, self.r["sp"]))
            self.r["sp"] = (self.r["sp"] + 2) & 0xFFFF
            return

        if op in (0xE8, 0xE9):
            d = self.fetch(2)
            d = d - 0x10000 if d >= 0x8000 else d
            if op == 0xE8:
                self.r["sp"] = (self.r["sp"] - 2) & 0xFFFF
                self.wr16(self.eff(self.ss, self.r["sp"]), self.ip)
            self.ip = (self.ip + d) & 0xFFFF
            return
        if op == 0xEB:
            d = self.fetch()
            d = d - 0x100 if d >= 0x80 else d
            self.ip = (self.ip + d) & 0xFFFF
            return
        if 0x70 <= op <= 0x7F:
            d = self.fetch()
            d = d - 0x100 if d >= 0x80 else d
            if COND[op](self):
                self.ip = (self.ip + d) & 0xFFFF
            return
        if op == 0xC3:
            self.ip = self.rd16(self.eff(self.ss, self.r["sp"]))
            self.r["sp"] = (self.r["sp"] + 2) & 0xFFFF
            return

        if op == 0xCD:
            self.int_handler(self.fetch())
            return
        if op == 0xE4:
            self.sv("al", self.in_port(self.fetch()))
            return
        if op == 0xE6:
            self.out(self.fetch(), self.r["ax"] & 0xFF)
            return

        if op == 0xAC:
            self.sv("al", self.rd8(self.eff(self.ds, self.r["si"])))
            self.r["si"] = (self.r["si"] + 1) & 0xFFFF
            return
        if op == 0xAD:
            self.r["ax"] = self.rd16(self.eff(self.ds, self.r["si"]))
            self.r["si"] = (self.r["si"] + 2) & 0xFFFF
            return
        if op == 0xAB:
            self.wr16(self.eff(self.es, self.r["di"]), self.r["ax"])
            self.r["di"] = (self.r["di"] + 2) & 0xFFFF
            return
        if op == 0xA2:
            self.wr8(self.eff(self.ds, self.fetch(2)), self.r["ax"] & 0xFF)
            return
        if op == 0xA3:
            self.wr16(self.eff(self.ds, self.fetch(2)), self.r["ax"])
            return

        if op in (0x88, 0x89, 0x8A, 0x8B):
            reg16, rm, mod3, addr = self.modrm(seg)
            byte = op in (0x88, 0x8A)
            if byte:
                reg16 = REGS8[REGS16.index(reg16)]
            if op in (0x8A, 0x8B):
                self.sv(reg16, self.rmval(rm, mod3, addr, byte))
            else:
                self.rmstore(rm, mod3, addr, byte, self.rv(reg16))
            return

        if op == 0x8E:
            reg16, rm, mod3, addr = self.modrm(seg)
            sreg = ["es", "cs", "ss", "ds"][REGS16.index(reg16)] if reg16 in ("ax", "cx", "dx", "bx") else None
            names = {"ax": 0, "cx": 1, "dx": 2, "bx": 3}
            sreg = ["es", "cs", "ss", "ds"][names[reg16]]
            v = self.rmval(rm, mod3, addr, False)
            if sreg == "ds":
                self.ds = v
            elif sreg == "es":
                self.es = v
            elif sreg == "ss":
                self.ss = v
            return

        if op in (0x01, 0x03, 0x29, 0x2B, 0x31, 0x39, 0x3B):
            reg16, rm, mod3, addr = self.modrm(seg)
            a, b = self.rv(reg16), self.rmval(rm, mod3, addr, False)
            if op in (0x01, 0x03):
                v = self.arith16(a, b)
                if op == 0x03:
                    self.sv(reg16, v)
                else:
                    self.rmstore(rm, mod3, addr, False, v)
            elif op in (0x29, 0x2B):
                v = self.arith16_s(a, b)
                if op == 0x2B:
                    self.sv(reg16, v)
                else:
                    self.rmstore(rm, mod3, addr, False, v)
            elif op == 0x31:
                v = a ^ b
                self.logic(v)
                self.rmstore(rm, mod3, addr, False, v)
            else:
                self.cmp16(b if op == 0x39 else a, a if op == 0x39 else b)
            return

        if op in (0x3C, 0x2C, 0x0C, 0x24, 0x34):
            imm = self.fetch()
            al = self.r["ax"] & 0xFF
            if op == 0x3C:
                self.cmp8(al, imm)
            elif op == 0x2C:
                r = (al - imm) & 0xFF
                self.fz = r == 0
                self.fs = bool(r & 0x80)
                self.fc = al < imm
                self.fo = (((al & 0xFF) ^ (imm & 0xFF)) & ((al & 0xFF) ^ r) & 0x80) != 0
                self.sv("al", r)
            elif op == 0x0C:
                self.sv("al", self.logic(al | imm) if False else (al | imm))
            elif op == 0x24:
                self.sv("al", (al & imm))
            else:
                self.sv("al", al ^ imm)
            return

        if op == 0x84:
            reg16, rm, mod3, addr = self.modrm(seg)
            v = self.rv(reg16) & 0xFF
            w = self.rmval(rm, mod3, addr, True)
            self.logic(v & w)
            return

        if op == 0x85:
            reg16, rm, mod3, addr = self.modrm(seg)
            v = self.rv(reg16)
            w = self.rmval(rm, mod3, addr, False)
            self.logic(v & w)
            return

        if op in (0x80, 0x81, 0x83):
            reg16, rm, mod3, addr = self.modrm(seg)
            byte = op == 0x80
            if op == 0x81:
                imm = self.fetch(2)
            else:
                imm = self.fetch()
                if op == 0x83 and imm & 0x80:
                    imm -= 0x100
            a = self.rmval(rm, mod3, addr, byte)
            grp = REGS16.index(reg16)
            if grp == 0:
                v = self.arith8(a, imm) if byte else self.arith16(a, imm)
                self.rmstore(rm, mod3, addr, byte, v)
            elif grp == 1:
                self.logic(a | imm)
                self.rmstore(rm, mod3, addr, byte, a | imm)
            elif grp == 5:
                if byte:
                    self.cmp8(a, imm)
                    self.rmstore(rm, mod3, addr, True, (a - imm) & 0xFF)
                else:
                    v = self.arith16_s(a, imm)
                    self.rmstore(rm, mod3, addr, False, v)
            elif grp == 6:
                self.logic(a ^ imm)
                self.rmstore(rm, mod3, addr, byte, a ^ imm)
            elif grp == 4:
                self.logic(a & imm)
                self.rmstore(rm, mod3, addr, byte, a & imm)
            elif grp == 7:
                self.cmp8(a, imm) if byte else self.cmp16(a, imm)
            return

        if op in (0xC6, 0xC7):
            reg16, rm, mod3, addr = self.modrm(seg)
            v = self.fetch(1 if op == 0xC6 else 2)
            self.rmstore(rm, mod3, addr, op == 0xC6, v)
            return

        if op in (0xFE, 0xFF):
            reg16, rm, mod3, addr = self.modrm(seg)
            byte = op == 0xFE
            grp = REGS16.index(reg16)
            if grp == 0 or grp == 1:
                v = self.rmval(rm, mod3, addr, byte)
                if grp == 0:
                    v = self.arith8(v, 1) if byte else self.arith16(v, 1)
                else:
                    v = self.arith8_s(v) if byte else self.arith16_s(v, 1)
                self.rmstore(rm, mod3, addr, byte, v)
            elif grp == 6:  # push r/m
                self.r["sp"] = (self.r["sp"] - 2) & 0xFFFF
                self.wr16(self.eff(self.ss, self.r["sp"]), self.rmval(rm, mod3, addr, False))
            return

        if op == 0xD1:
            m = self.fetch()
            grp = (m >> 3) & 7
            rm, mod3 = m & 7, (m >> 6) == 3
            addr = 0 if mod3 else self.base(RM16[rm], seg)
            v = self.rmval(rm, mod3, addr, False)
            if grp == 4:
                v = self.arith16(v, v)
            elif grp == 7:
                v = (v >> 1) | (0x8000 if self.fc else 0)
                self.fc = bool(v & 1)
            self.rmstore(rm, mod3, addr, False, v)
            return

        if op == 0xF7:
            reg16, rm, mod3, addr = self.modrm(seg)
            grp = REGS16.index(reg16)
            if grp == 6:  # div r/m16
                d = self.rmval(rm, mod3, addr, False)
                if d == 0:
                    self.int_handler(0)
                    return
                num = (self.r["dx"] << 16) | self.r["ax"]
                q = num // d
                if q > 0xFFFF:
                    self.crash = "DIV overflow"
                    self.halted = True
                    return
                self.r["ax"] = q
                self.r["dx"] = num % d
            return

        if op == 0xEA:  # jmp far ptr16:16
            ip = self.fetch(2)
            cs = self.fetch(2)
            self.ip = ip
            self.cs = cs
            return

        if op == 0x0F:
            nxt = self.fetch()
            if 0x80 <= nxt <= 0x8F:  # Jcc rel16 (modo 16-bit)
                d = self.fetch(2)
                d = d - 0x10000 if d & 0x8000 else d
                if COND[0x70 + (nxt & 0x0F)](self):
                    self.ip = (self.ip + d) & 0xFFFF
                return
            if nxt == 0xB6:  # movzx r16 <- r/m8
                reg16, rm, mod3, addr = self.modrm(seg)
                self.sv(reg16, self.rmval(rm, mod3, addr, True))
                return
            raise RuntimeError(f"0F {nxt:02X} ip={self.ip - 2:04X}")

        raise RuntimeError(f"opcode {op:02X} ip={self.ip - 1:04X}")

    def arith8_s(self, v: int) -> int:
        r = (v - 1) & 0xFF
        self.fz = r == 0
        self.fs = bool(r & 0x80)
        self.fc = v == 0
        return r

    def in_port(self, port: int) -> int:
        return self.port61 if port == 0x61 else 0

    def run(self) -> dict:
        while not self.halted and not self.crash:
            self.step()
        if self._note_freq is not None:
            dur = (self.ticks - self._note_tick) / TICKS_HZ
            if dur > 0.003:
                self.notes.append((round(self._note_freq, 2), dur))
            self._note_freq = None
        return {
            "steps": self.steps,
            "halted": self.halted,
            "crash": self.crash,
            "screen": self.screen,
            "notes": self.notes,
            "ticks": self.ticks,
        }


def synth_wav(notes: List[Tuple[float, float]], path: str, sr: int = 44100, amp: float = 0.3):
    total = sum(d for _, d in notes)
    n = int(math.ceil(total * sr))
    buf = bytearray()
    for freq, dur in notes:
        count = int(dur * sr)
        if freq <= 0:
            buf += b"\0\0" * count
            continue
        period = sr / freq
        amp_i = int(amp * 32767)
        for i in range(count):
            buf += struct.pack("<h", amp_i if (i % period) < period / 2 else -amp_i)
    if not buf:
        buf = b"\0\0" * (sr // 5)
    with open(path, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", 36 + len(buf)) + b"WAVE")
        f.write(b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, sr, sr * 2, 2, 16))
        f.write(b"data" + struct.pack("<I", len(buf)))
        f.write(bytes(buf))
    return total