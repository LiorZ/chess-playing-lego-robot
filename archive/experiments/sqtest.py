"""sqtest.py R C R C ...: what does the camera say stands on these squares (the check used after lifting and after putting down)"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs, mover
v = [int(x) for x in sys.argv[1:]]; rig = bs.Rig(); code = 0
try:
    cal = bs.load_cal(); rig.limits = mover.reach(cal); ref = bs.load_ref(); bs.clear_view(rig)
    for i in range(0, len(v), 2): print((v[i], v[i + 1]), mover.square_state(rig, cal, ref, v[i], v[i + 1]), flush=True)
    park = cal["park"]; rig.goto("B", park[1]); rig.goto("A", park[0])
except Exception as e:
    import traceback; traceback.print_exc(); code = 1
finally: rig.close()
os._exit(code)
