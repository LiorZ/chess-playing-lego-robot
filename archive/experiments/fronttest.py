"""fronttest.py R C: is the from-the-front estimate of where a piece stands right? Looks at the piece on (R, C) from straight above (the
truth) and then from 20, 40 and 60 motor degrees in front of it, as on the row next to the basket. Nothing is gripped."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs, mover
from boardscan import PXDEG, XC, YC
row, col = int(sys.argv[1]), int(sys.argv[2]); rig = bs.Rig(); code = 0
try:
    cal = bs.ready(rig); rig.limits = mover.reach(cal); ref = bs.load_ref()
    a, b = mover.over_square(rig, cal, row, col, ref); a0 = a - mover.GRIP_DA; b0 = b - mover.GRIP_DB      # camera position straight over the piece
    for d in (0.0, 20.0, 40.0, 60.0):
        rig.goto("B", b0); mover.goto_precise(rig, "A", a0 + d); frame, fit = rig.see(prior=False)
        at = (XC, YC + (rig.A.pos() - a0) * PXDEG["A"])      # where the piece's foot should show
        ex, ey = mover.centre_error(frame, fit, at); pn = mover.piece_offset(frame, fit, ref, row, col, at); pf = mover.piece_offset(frame, fit, ref, row, col, at, True)
        truth = at[1] - YC                                    # the piece really is this far below the picture centre
        print("camera %2.0f deg in front: piece really %+.0f px from picture centre | usual estimate %+.0f | from-front estimate %+.0f" % (d, truth, ey + pn[1], ey + pf[1]), flush=True)
    park = cal["park"]; rig.goto("B", park[1]); rig.goto("A", park[0])
except Exception:
    import traceback; traceback.print_exc(); code = 1
finally: rig.close()
os._exit(code)
