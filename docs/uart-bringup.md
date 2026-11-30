# SH-U09C5 / DE10-Lite bring-up

## Established setup

The earlier project thread established COM5, an Altera USB-Blaster, and 3.3 V
settings confirmed by the user. The wiring below is from the user's diagram,
with wire colours read from a photo of the adapter's header silkscreen
(November 29, 2026).

```text
SH-U09C5 TXD (blue)  -----------------> JP1 pin 1  / GPIO[0] / MAX 10 PIN_V10 (uart_rx)
SH-U09C5 RXD (green) <----------------- JP1 pin 2  / GPIO[1] / MAX 10 PIN_W10 (uart_tx)
SH-U09C5 GND (black) ------------------ JP1 pin 12 (GND); pin 30 is also GND
SH-U09C5 VCC (dark orange)              disconnected; board powered via USB
SH-U09C5 RTS (light orange), CTS (white) unused
```

| Wire | Adapter pin | JP1 pin | FPGA signal |
|---|---|---|---|
| Blue | TXD | 1 | `GPIO[0]`, PIN_V10, `uart_rx`, 3.3-V LVTTL |
| Green | RXD | 2 | `GPIO[1]`, PIN_W10, `uart_tx`, 3.3-V LVTTL |
| Black | GND | 12 (or 30) | GND |
| Dark orange | VCC | none | Can be 5 V. Keep it insulated. |
| Light orange | RTS | none | unused |
| White | CTS | none | unused |

The wire colours belong to this particular jumper set, so check them against
the adapter silkscreen (`VCC GND TXD RXD RTS CTS`, left to right with the
labels upright). If a jumper is replaced, go by pin labels, not colour.

![SH-U09C5 adapter wired to DE10-Lite JP1: blue TXD to pin 1, green RXD to pin 2, black GND to pin 12](img/uart-jp1-wiring.svg)

### JP1 header reference

From the Terasic DE10-Lite User Manual, section 3.5 "Using 2x20 GPIO Expansion
Headers", Figure 3-18 and Table 3-7 (p. 30-31). The June 5, 2020 and
October 17, 2022 revisions have identical content for this section.

```text
          GPIO (JP1)
PIN_V10  GPIO_[0]   1 o o 2   GPIO_[1]  PIN_W10   <- UART RX / TX
PIN_V9   GPIO_[2]   3 o o 4   GPIO_[3]  PIN_W9
PIN_V8   GPIO_[4]   5 o o 6   GPIO_[5]  PIN_W8
PIN_V7   GPIO_[6]   7 o o 8   GPIO_[7]  PIN_W7
PIN_W6   GPIO_[8]   9 o o 10  GPIO_[9]  PIN_V5
         5V        11 o o 12  GND                 <- 5 V next to GND: count carefully
          ...                  ...
         3.3V      29 o o 30  GND
          ...                  ...
PIN_AB2  GPIO_[34] 39 o o 40  GPIO_[35] PIN_AA2
```

In the manual's board photo, JP1 runs along the right edge of the board, with
pins 1 and 2 at the end near the USB-Blaster connector and pins 39 and 40 near
the VGA port. The figure doesn't show which column is nearer the board edge.
On November 29, 2026 the user checked the board by eye against this layout
(pins 1 and 2 at the USB-Blaster end) and confirmed it matches. No meter was
used. Before connecting anything:

- Find pin 1 from the board marking (a square pad or a printed "1").
- Make sure nothing touches pin 11 (5 V) or pin 29 (3.3 V).
- The loopback test below is the electrical check: all bytes returning
  confirms TX, RX and GND together. If you have a meter, pin 12 should also
  show continuity to the VGA connector shell with the board unpowered.

JP1 physical pin numbers differ from GPIO indices. The diagram transcription
and checked-in QSF preserve the actual signal mapping.

Sources: [Terasic-authored manual, June 5 2020, GPIO section](https://e2e.ti.com/cfs-file/__key/communityserver-discussions-components-files/73/DE10_2D00_Lite_5F00_User_5F00_Manual.pdf),
the October 17, 2022 revision of the same manual,
and [DSD TECH adapter specifications](https://www.deshide.com/product-details_1663161.html).
Confirm **TX and RX** selections are 3.3 V on the actual adapter, with USB
disconnected before changing jumpers. Do not infer TX/RX levels from VCC alone.
Leave VCC disconnected; no 5 V UART may reach the FPGA. Remove any TEST/TXD–RXD
loopback for normal use. Power the FPGA separately. If the loopback test gets
no bytes back, swap the blue and green wires first, then check GND.

## Reproduce the GPIO path test

Windows 11 Pro 10.0.26300, FTDI VCP 2.12.36.20, USB-Blaster driver 2.12.28.0;
Quartus Lite 25.1std.0 Build 1129. FTDI LatencyTimer was read as 16 ms without
modification. COM5 belongs to Windows; no Linux ttyUSB device is required.
List ports with `[System.IO.Ports.SerialPort]::GetPortNames()`.

From Windows PowerShell in `quartus/bringup`, with the actual Quartus path:

```powershell
& 'C:\altera_lite\25.1std\quartus\bin64\quartus_sh.exe' --flow compile uart_loopback
& 'C:\altera_lite\25.1std\quartus\bin64\quartus_pgm.exe' -m JTAG -c 'USB-Blaster [USB-0]' -o 'p;output_files\uart_loopback.sof@1'
powershell -NoProfile -ExecutionPolicy Bypass -File .\test_loopback.ps1 -Port COM5
powershell -NoProfile -ExecutionPolicy Bypass -File .\send_text.ps1 -Port COM5 -Text UARTon
```

The process-only execution policy permits inspected local scripts; persistent
machine policy is unchanged. `.sof` programming is volatile, leaving flash
unchanged. The loopback compares 100 rotated blocks of all 256 byte values
(25,600 bytes), including `00 FF 55 AA`. The text command restores the earlier
UART-driven `UArton` display. This project's TX is a direct GPIO echo: it
verifies the electrical path, not a transmitter FSM.

An **adapter-only** test requires disconnecting the FPGA and joining adapter
TXD to RXD. Run the same loopback script. This physical rewiring has not been
performed by the agent; the through-FPGA test is a separate measurement.
For reconnect reliability, unplug/replug the adapter and rerun after enumeration;
record the resulting port. Enumeration alone is not a binary communication test.

## Framed-UART diagnostic

Compile `quartus/uart_diagnostic.qpf` and program its `.sof` with the same command,
substituting that project/output path. From the repository root:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File host\test_frames.ps1 -Port COM5 -Fixtures sim\fixtures\protocol.json
```

Valid STARTs receive byte-exact ACKs; valid snapshots receive UNSUPPORTED because
the tactical core is absent. Invalid requests must produce no response. The test
enforces 120 ms silence between cases for recovery and emits raw TX/RX, sizes
and host elapsed time as JSONL. This checks the new UART RX/TX, not gameplay.
Restore the bring-up bitstream and send `UARTon` after testing if preserving the
previous display is desired.

See [protocol](diagnostic-protocol.md) for deadlines/IDs and [verification](verification.md)
for measured results and remaining acceptance work.
