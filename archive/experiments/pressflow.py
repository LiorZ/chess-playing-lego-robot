"""pressflow.py [shift_mm] [power]: the lever press as tried on 2026-12-05. Gantry in the corner behind h8, fingers folded back, gripper up.
1. carriage to its end on the h-file side (softly, until a 4 mm step does not go through)
2. gripper down softly in 5 mm steps until it meets resistance
3. carriage shift_mm to the right (toward the a-file), so the gripper comes clear of the handle
4. gripper up until it meets its top stop, parked just below it."""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs
from motion import fast_move
shift = float(sys.argv[1]) if len(sys.argv) > 1 else 10.0; cap = float(sys.argv[2]) if len(sys.argv) > 2 else 0.3
rig = bs.Rig(); code = 0; out = dict(left=[], down=[])
try:
    for k in range(4):
        b0 = rig.B.pos(); pos, ok, secs, top = fast_move(rig.B, b0 - 28.0, cap=0.5, vmax=200, tol=5); rig.B.coast(); time.sleep(0.3); out["left"].append((round(rig.B.pos() - b0), ok))
        if not ok or abs(rig.B.pos() - b0) < 10: break
    c_start = rig.C.pos(); rig.C.cap = cap
    while rig.C.pos() - c_start < 1100:
        c0 = rig.C.pos(); p, stalled, peak = rig.C.drive(c0 + 30, timeout=3); rig.C.coast(); time.sleep(0.15); p = rig.C.pos(); out["down"].append(round(p - c_start))
        if stalled or p - c0 < 12: break
    out["lowest"] = round(rig.C.pos() - c_start); time.sleep(0.5)
    b0 = rig.B.pos(); pos, ok, secs, top = fast_move(rig.B, b0 + shift * 7.0, cap=0.5, vmax=150, tol=4); rig.B.coast(); time.sleep(0.3); out["shift"] = (round(rig.B.pos() - b0), ok)
    c0 = rig.C.pos(); rig.C.cap = 0.6; p, stalled, peak = rig.C.drive(c0 - 1100, timeout=14); rig.C.coast(); time.sleep(0.3); c1 = rig.C.pos()
    out["up"] = dict(rose=round(c0 - c1), ends_vs_start=round(c1 - c_start), met_top=bool(stalled))
    if stalled: json.dump(dict(boot=bs.boot_id(), C_stop=c1), open(bs.GRIP_REF_FILE, "w")); rig.C.drive(c1 + bs.C_CLEAR, timeout=4); rig.C.coast()
    print(json.dumps(out), flush=True)
except Exception:
    import traceback; traceback.print_exc(); print(json.dumps(out)); code = 1
    for m in (rig.B, rig.C):
        try: m.coast()
        except Exception: pass
finally: rig.close()
os._exit(code)
