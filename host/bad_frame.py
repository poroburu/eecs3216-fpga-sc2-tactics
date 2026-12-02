#!/usr/bin/env python3
"""Live demo of error handling and the VGA test picture, without SC2.

1. Sends the two-squad frame from docs/img/vga_sim_v2.png: the board replies OK and the
   monitor shows squad A attacking, squad B holding in reserve, and the strength bars.
2. Sends the same frame with one bit of its checksum flipped: the board must reply
   BAD_CHECKSUM, LEDR1 lights, HEX5:4 show 01 (SW9 down), and the picture is unchanged.
3. Sends the good frame again: OK, with no reset in between.
Press Enter between steps. Set SW1 up (regrouping on) for the picture to match.

usage: python3 host/bad_frame.py [--port win:COM5] [--no-wait]
"""
import argparse, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from sc2fpga.protocol import Snapshot, encode_request, decode_reply, STATUS, OK, BAD_CHECKSUM, STATE_NAME
from sc2fpga.transport import open_transport, LinkError
from sc2fpga.vectors import REACH2

ap = argparse.ArgumentParser()
ap.add_argument("--port", default="win:COM5")
ap.add_argument("--no-wait", action="store_true", help="don't pause between steps")
a = ap.parse_args()

# Same layout as vectors.frame_v2(): 6 Marines in A, 3 in B (7 map units away), 3 Roaches.
A = [(512 + 13 * (k // 3), 436 + 13 * (k % 3)) for k in range(6)]
B = [(624 + 13 * (k // 3), 436 + 13 * (k % 3)) for k in range(3)]
ROACHES = [(424, 420 + 16 * k, 145 - 40 * k) for k in range(3)]
sync = encode_request(Snapshot(0x01, REACH2, [], [], squads=[]))          # clears the squad FSM
good = encode_request(Snapshot(0x02, REACH2, A + B, ROACHES, squads=[0] * 6 + [1] * 3))
bad = bytearray(good); bad[-1] ^= 0x01


def send(label, req, expect):
    try:
        r = decode_reply(link.transact(bytes(req)))
    except (LinkError, ValueError) as e:
        print(f"{label}: no valid reply ({e}). Is SW8 (pause) down and the board programmed?")
        sys.exit(1)
    ok = r.status == expect
    line = f"{label}: board replied {STATUS.get(r.status, r.status)}"
    if r.status == OK and r.is_v2:
        line += (f"  A={STATE_NAME[r.state_a]} B={STATE_NAME[r.state_b]}"
                 f"  P_A={r.p_a} P_B={r.p_b} P_AB={r.p_ab} P_E={r.p_e}  targets={r.targets}")
    print(line, "" if ok else f"   <-- expected {STATUS[expect]}")
    if r.status != OK:
        link.flush()
    return ok


def pause(msg):
    print("   " + msg)
    if not a.no_wait:
        input("   [Enter] ")


link = open_transport(a.port)
try:
    good_ok = send("sync frame (no Roaches)", sync, OK)
    good_ok &= send("1. good frame", good, OK)
    pause("VGA: squad A green (ATTACK), squad B yellow (REGROUP), bars 36 / 9 / 81 / 26 (wounded Roaches). LEDR0 on.")
    bad_ok = send("2. same frame, checksum bit flipped", bad, BAD_CHECKSUM)
    pause("LEDR1 lit, HEX5:4 = 01 (SW9 down). The picture did not change: nothing was committed.")
    rec_ok = send("3. good frame again, no reset", good, OK)
    print("   HEX5:4 back to 00. LEDR1 stays lit (sticky) until KEY0+KEY1 are held for 1 s.")
finally:
    link.close()
print("RESULT", "PASS" if good_ok and bad_ok and rec_ok else "FAIL")
sys.exit(0 if good_ok and bad_ok and rec_ok else 1)
