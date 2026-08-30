; qemu_smoke.asm - self-contained 512-byte bootsector that drives the PC speaker.
;
; Purpose: prove the bare-metal audio path end-to-end under QEMU:
;   bootsector -> PIT channel 2 (42h/43h) -> speaker gate (61h) -> pcspk-audiodev
;   -> WAV capture -> Goertzel detector.
;
; Plays a continuous 440 Hz square wave (divisor 2711 = 1193182 / 440). This is
; the control for beat/qemu_test.py: if this is not detected as 440 Hz, the
; capture pipeline is broken and any BEAT melody result is meaningless.
;
; Unlike BEAT.asm's engine, this bootsector uses no BIOS interrupts for timing,
; so it does not depend on int 1Ah behaviour (see beat/qemu_test.py).

bits 16
org 0x7c00

start:
    mov al, 0xB6          ; PIT channel 2, lobyte/hibyte, mode 3 (square wave)
    out 0x43, al
    mov ax, 2711          ; divisor for 440 Hz (1193182 / 2711 = 440)
    out 0x42, al
    mov al, ah
    out 0x42, al
    in al, 0x61           ; turn on speaker gate (bits 0 + 1)
    or al, 3
    out 0x61, al
spin:
    hlt
    jmp spin

times 510-($-$$) db 0
dw 0xAA55