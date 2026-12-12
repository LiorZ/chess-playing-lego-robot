"""leverleft.py [max_steps]: from the corner behind h8, carriage further toward the h-file end, softly, in 4 mm steps, until a step does
not go through. Gripper must be raised. The gantry stays where it ends."""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs, mover
from motion import fast_move
n = int(sys.argv[1]) if len(sys.argv) > 1 else 8
step = float(sys.argv[2]) if len(sys.argv) > 2 else 28.0
rig = bs.Rig(); code = 0; notes = []
try:
    cal = bs.load_cal(); assert cal, "no calibration from this power-up"
    rig.prepare_gripper(); start = (round(rig.A.pos()), round(rig.B.pos()))
    for k in range(1, n + 1):
        b0 = rig.B.pos(); pos, ok, secs, top = fast_move(rig.B, b0 - step, cap=0.5, vmax=250, tol=5); rig.B.coast(); time.sleep(0.3); pos = rig.B.pos(); notes.append((k, round(pos), ok))
        if not ok or abs(pos - b0) < 10: break
    print(json.dumps(dict(start=start, A=round(rig.A.pos()), B=round(rig.B.pos()), B_stop=cal["B_stop"], notes=notes)), flush=True)
except Exception:
    import traceback; traceback.print_exc(); print(json.dumps(notes)); code = 1
finally: rig.close()
os._exit(code)
