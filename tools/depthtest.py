"""depthtest.py - how deep does a pawn really sit between the fingers when it is picked up deeper or shallower?
A black pawn is taken from d7 to d5, then carried back and forth between d5 and d3 (both white squares, nothing near them). Every
trip picks it up with a different depth (motor A degrees that the fingertips go past the middle of the piece; 7 degrees = 1 mm), but
always puts it down with the gripper in the same place over the square. So where it lands shows where it sat: 1 mm deeper in the
gripper = 1 mm further toward the basket on the board. At the end the pawn goes back to d7. Results: depth.log"""
import sys, os, json, time
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs, mover
from boardscan import ScanError, PXDEG, XC, YC
DEPTHS = [62, 41, 83, 104, 104, 83, 41, 62, 83, 41, 104, 62]; PLACE = 62.0; HOME, S1, S2 = (6, 4), (4, 4), (2, 4)
FEN = "rnbqkbnr/pppppppp/8/8/8/8/8/8"

def measure(rig, cal, ref, sq):
    """where the pawn stands on its (white) square, mm right / toward the basket of the centre, seen from straight above"""
    a, b = mover.cam_over(cal, sq[0], sq[1]); rig.goto("B", b); rig.goto("A", a); frame, fit = rig.see(prior=False)
    ex, ey = mover.centre_error(frame, fit); px, py = mover.piece_offset(frame, fit, ref, sq[0], sq[1]); b1, a1 = rig.B.pos(), rig.A.pos()
    rig.goto("B", b1 + (ex + px) / PXDEG["B"]); rig.goto("A", a1 - (ey + py) / PXDEG["A"]); frame, fit = rig.see(prior=False)      # camera over the pawn itself
    at = (XC + ex - (rig.B.pos() - b1) * PXDEG["B"], YC + ey + (rig.A.pos() - a1) * PXDEG["A"])                                # where the square centre shows now
    area, cx, cy, box = mover.piece_blob(frame, fit, ref, sq[0], sq[1], at)
    if box is None or area < 0.03: return None
    n = bs.N; left, top, w, h = box; r = w / 2.0; mid = (n - 1) / 2.0
    if top > 1 and top + h < n - 1: y = top + h / 2.0 - 0.5        # all of the foot is on the square
    elif top > 1: y = top + r - 0.5                                # it reaches over the back edge: go by its front edge
    else: y = top + h - r - 0.5                                    # it reaches over the front edge: go by its back edge
    mm = 32.0 / n; return round((left + r - 0.5 - mid) * mm, 1), round((y - mid) * mm, 1)

rig = bs.Rig(); code = 0; log = open("depth.log", "a"); log.write("--- %s  put-down depth %.0f\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), PLACE)); log.flush()
try:
    ref = bs.load_ref(); r0 = mover.move_piece(HOME, S1, "pawn", rig=rig, board=mover.board_from_fen(FEN)); cal = bs.load_cal()
    log.write("pawn brought to d5: %s\n" % (measure(rig, cal, ref, S1),)); log.flush(); here, there = S1, S2
    for n, d in enumerate(DEPTHS, 1):
        out = mover.move_piece(here, there, "pawn", rig=rig, board={}, params=dict(deeper=float(d), place_deeper=PLACE)); cal = bs.load_cal(); m = measure(rig, cal, ref, there)
        log.write("trip %2d  pick depth %3d (%4.1f mm)  held at %d, squeezed to %d  landed %s mm (right, toward basket)\n" % (n, d, d / 7.0, out["touch"], out["grip"], m)); log.flush()
        here, there = there, here
    out = mover.move_piece(here, HOME, "pawn", rig=rig, board=mover.board_from_fen(FEN)); log.write("pawn back on d7\nDONE\n"); log.flush()
except ScanError as e:
    log.write("STOPPED: %s\n" % e); log.flush(); code = 2
except BaseException:
    import traceback; log.write("CRASHED:\n" + traceback.format_exc()); log.flush(); code = 1
finally:
    rig.close()
os._exit(code)
