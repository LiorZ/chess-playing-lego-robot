"""aimtest.py R C [R C ...]: where would the gripper aim for the piece on each square? Looks only; the gripper stays up."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs, mover
v = [int(x) for x in sys.argv[1:]]; rig = bs.Rig(); code = 0
try:
    cal = bs.ready(rig); rig.limits = mover.reach(cal); ref = bs.load_ref()
    for i in range(0, len(v), 2):
        info = {}; a, b = mover.over_square(rig, cal, v[i], v[i + 1], ref, info=info); print((v[i], v[i + 1]), "gripper aim A %.0f B %.0f" % (a, b), info, flush=True)
    park = cal["park"]; rig.goto("B", park[1]); rig.goto("A", park[0])
except Exception as e:
    import traceback; traceback.print_exc(); code = 1
finally: rig.close()
os._exit(code)
