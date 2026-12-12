"""lowlift.py [power]: gripper down softly in 5 mm steps until it meets resistance (or 12 cm below the top), then up until it meets its
top stop (found afresh), parked just below it. Nothing else moves."""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs
cap = float(sys.argv[1]) if len(sys.argv) > 1 else 0.3
rig = bs.Rig(); code = 0; out = dict(steps=[])
try:
    ref = json.load(open(bs.GRIP_REF_FILE)); assert ref.get("boot") == bs.boot_id(); top = ref["C_stop"] + bs.C_CLEAR
    out["start"] = round(rig.C.pos() - top); rig.C.cap = cap
    while rig.C.pos() - top < 720:
        c0 = rig.C.pos(); p, stalled, peak = rig.C.drive(c0 + 30, timeout=3); rig.C.coast(); time.sleep(0.15); p = rig.C.pos(); out["steps"].append((round(p - top), bool(stalled)))
        if stalled or p - c0 < 12: break
    out["lowest"] = round(rig.C.pos() - top); time.sleep(1.0)
    c0 = rig.C.pos(); rig.C.cap = 0.6; p, stalled, peak = rig.C.drive(c0 - 900, timeout=12); rig.C.coast(); time.sleep(0.3); c1 = rig.C.pos()
    out["lift"] = dict(rose=round(c0 - c1), met_top=bool(stalled), top_moved_by=round(c1 - ref["C_stop"]))
    if stalled: json.dump(dict(boot=bs.boot_id(), C_stop=c1), open(bs.GRIP_REF_FILE, "w")); rig.C.drive(c1 + bs.C_CLEAR, timeout=4); rig.C.coast()
    print(json.dumps(out), flush=True)
except Exception:
    import traceback; traceback.print_exc(); print(json.dumps(out)); code = 1
    try: rig.C.coast()
    except Exception: pass
finally: rig.close()
os._exit(code)
