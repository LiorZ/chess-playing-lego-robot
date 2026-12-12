"""topcheck.py: is the gripper at its top stop? Drives up by at most 150 motor degrees; at the top it stalls at once."""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs
rig = bs.Rig(); code = 0
try:
    c0 = rig.C.pos(); rig.C.cap = 0.6; p, stalled, peak = rig.C.drive(c0 - 150, timeout=5); rig.C.coast(); time.sleep(0.3); c1 = rig.C.pos()
    out = dict(start=round(c0), stop=round(c1), rose=round(c0 - c1), met_top=bool(stalled))
    if stalled: json.dump(dict(boot=bs.boot_id(), C_stop=c1), open(bs.GRIP_REF_FILE, "w")); rig.C.drive(c1 + bs.C_CLEAR, timeout=4); rig.C.coast(); out["parked"] = round(rig.C.pos())
    print(json.dumps(out), flush=True)
except Exception:
    import traceback; traceback.print_exc(); code = 1
finally: rig.close()
os._exit(code)
