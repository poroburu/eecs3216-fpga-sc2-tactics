#!/usr/bin/env python3
"""Build docs/img/vga_legend.png: the two simulated VGA frames side by side, with numbered callouts
and a key. Callout positions come from the vga_render map transform (px = (mx-320)*8/5,
py = (578-my)*8/5, mx/my in 1/16 map units), using the unit positions of host/sc2fpga/vectors.py
frame_v2() and frame_fallback(). Rerun after regenerating docs/img/vga_sim_v2.png / _fallback.png.

usage: python3 sim/vga_legend.py
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
IMG = ROOT / "docs/img"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def scr(mx, my):
    return (mx - 320) * 8 / 5, (578 - my) * 8 / 5


# (number, target point on the frame, badge offset from it)
LEFT = [   # frame_v2: A (6 Marines) attacks, B (3) regroups on A
    (1, (24, 12), (0, 34)), (2, (110, 12), (0, 34)), (3, (215, 12), (0, 34)), (4, (335, 12), (0, 34)),
    (5, (455, 12), (0, 34)), (6, (575, 12), (0, 34)),
    (7, scr(424, 436), (-60, 0)),           # targeted Roach (filled centre)
    (8, scr(424, 420), (-60, 0)),           # Roach nobody targets (hollow)
    (9, scr(512, 462), (0, -40)),           # squad A Marine (square)
    (10, scr(630, 449), (0, 44)),           # squad B Marine (diamond)
    (11, (240, 214), (0, -48)),             # target line
    (12, scr(518.5, 449), (40, 40)),        # magenta crosshair: REGROUP rally point
    (13, (64 + 60, 430), (0, -34)),         # strength bars
    (14, (64 + 72, 445), (40, -40)),        # threshold line P_T
    (15, (614, 438), (0, -36)),             # bar values
]
RIGHT = [  # frame_fallback: A and B together but too weak, both fall back
    (16, scr(472, 440), (-50, -10)),        # Marine in FALLBACK (blue)
    (17, scr(412, 344), (40, -36)),         # cyan crosshair: shared FALLBACK retreat point (B leads)
    (18, (100, 457), (60, -30)),            # P_AB below the threshold (dark)
]
KEY = [
    "1  Policy: orange FOCUS, cyan CLOSEST, red ERROR (SW0)",
    "2  SW1 squad tactics ON (green) / OFF (grey)",
    "3  Threshold: TUNED 1x, CAUTIOUS 2x (SW3), RECKLESS .5x (SW4)",
    "4  Unit KEY0/KEY1 add or remove: MARINE / ROACH (SW2)",
    "5, 6  Squad A / B state, on the state colour",
    "7  Roach (ring, colour = its index); filled centre = targeted",
    "8  Roach that no Marine targets (hollow)",
    "9  Squad A Marine: square, colour = squad state",
    "10  Squad B Marine: diamond with a white centre",
    "11  Target line: Marine to its Roach, in the Roach's colour",
    "12  Magenta cross: REGROUP rally point (where the smaller squad walks)",
    "13  Strength bars P_A, P_B, P_AB, P_E (2 px per unit)",
    "14  White line: attack threshold P_T",
    "15  Bar values in decimal",
    "16  Marine in FALLBACK (blue); orange = last-stand ATTACK",
    "17  Cyan cross: FALLBACK retreat point (away from the Roaches)",
    "18  P_AB bright cyan when >= P_T, dark teal when below",
]


def badge(d, xy, n, font):
    x, y = xy
    r = 11
    d.ellipse([x - r, y - r, x + r, y + r], fill="white", outline="black", width=2)
    d.text((x, y), str(n), fill="black", font=font, anchor="mm")


def panel(path, calls, font):
    im = Image.open(path).convert("RGB")
    d = ImageDraw.Draw(im)
    for n, (tx, ty), (ox, oy) in calls:
        bx, by = tx + ox, ty + oy
        d.line([(tx, ty), (bx, by)], fill="white", width=2)
        badge(d, (bx, by), n, font)
    return im


def main():
    small = ImageFont.truetype(BOLD, 13)
    text = ImageFont.truetype(FONT, 15)
    title = ImageFont.truetype(BOLD, 17)
    a = panel(IMG / "vga_sim_v2.png", LEFT, small)
    b = panel(IMG / "vga_sim_fallback.png", RIGHT, small)
    gap, top, rows = 20, 30, (len(KEY) + 1) // 2
    W, H = 640 * 2 + gap, top + 480 + 16 + rows * 21 + 10
    out = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(out)
    d.text((0, 6), "a) Squad A attacks, squad B regroups on A", fill="black", font=title)
    d.text((640 + gap, 6), "b) Both squads together but too weak: fall back", fill="black", font=title)
    out.paste(a, (0, top)); out.paste(b, (640 + gap, top))
    y0 = top + 480 + 14
    for i, line in enumerate(KEY):
        col, row = divmod(i, rows)
        d.text((col * (640 + gap), y0 + row * 21), line, fill="black", font=text)
    out.save(IMG / "vga_legend.png")
    print("saved", IMG / "vga_legend.png")


if __name__ == "__main__":
    main()
