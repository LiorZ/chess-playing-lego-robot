"""gotosq.py ROW COL : put the (raised) gripper over a square, aiming at the piece if it can be seen. Leaves the gantry there."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs, mover
row, col = int(sys.argv[1]), int(sys.argv[2]); rig = bs.Rig(); code = 0
try:
    cal = bs.load_cal(); rig.limits = mover.reach(cal); a, b = mover.over_square(rig, cal, row, col, bs.load_ref())
    mover.goto_precise(rig, "B", b); mover.goto_precise(rig, "A", a); print("gripper over (%d, %d): A %d B %d" % (row, col, rig.A.pos(), rig.B.pos()), flush=True)
except Exception as e:
    import traceback; traceback.print_exc(); code = 1
finally: rig.close()
os._exit(code)
