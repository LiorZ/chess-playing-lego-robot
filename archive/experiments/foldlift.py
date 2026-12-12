"""foldlift.py [max_steps]: 1. fold the fingers back to their rest (swung round to the back), 2. raise the gripper until it meets its top
stop (found afresh: the stored top is not trusted after the gripper was moved by hand), 3. carriage toward the h-file end, softly,
in 4 mm steps until a step does not go through. The gantry stays where it ends."""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs
from motion import fast_move
n = int(sys.argv[1]) if len(sys.argv) > 1 else 12
rig = bs.Rig(); code = 0; out = dict(steps=[])
try:
    f0 = bs.finger_pos(rig)[0]; f1 = bs.move_fingers(rig, bs.D_WIDE, cap=0.45); out["fingers"] = (round(f0), round(f1))
    if abs(f1 - bs.D_WIDE) > 40: raise bs.ScanError("fingers did not fold back (stopped at %d)" % f1)
    c0 = rig.C.pos(); rig.C.cap = 0.6; p, stalled, peak = rig.C.drive(c0 - 700, timeout=10); rig.C.coast(); time.sleep(0.3); c1 = rig.C.pos()
    out["lift"] = dict(start=round(c0), stop=round(c1), rose=round(c0 - c1), met_top=bool(stalled))
    if not stalled: raise bs.ScanError("the gripper did not meet its top stop")
    json.dump(dict(boot=bs.boot_id(), C_stop=c1), open(bs.GRIP_REF_FILE, "w")); rig.C.cap = 0.6; rig.C.drive(c1 + bs.C_CLEAR, timeout=4); rig.C.coast()
    out["start"] = (round(rig.A.pos()), round(rig.B.pos()))
    for k in range(1, n + 1):
        b0 = rig.B.pos(); pos, ok, secs, top = fast_move(rig.B, b0 - 28.0, cap=0.5, vmax=200, tol=5); rig.B.coast(); time.sleep(0.3); pos = rig.B.pos(); out["steps"].append((k, round(pos), ok))
        if not ok or abs(pos - b0) < 10: break
    out["end"] = (round(rig.A.pos()), round(rig.B.pos())); print(json.dumps(out), flush=True)
except Exception:
    import traceback; traceback.print_exc(); print(json.dumps(out)); code = 1
    for m in (rig.B, rig.C, rig.D):
        try: m.coast()
        except Exception: pass
finally: rig.close()
os._exit(code)
