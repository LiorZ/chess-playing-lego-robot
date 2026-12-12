"""gripup.py [power]: try to raise the gripper to its parking height, report where it stops. Nothing else moves."""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs
cap = float(sys.argv[1]) if len(sys.argv) > 1 else 0.6
rig = bs.Rig(open_cam=False) if "open_cam" in bs.Rig.__init__.__code__.co_varnames else bs.Rig(); code = 0
try:
    ref = json.load(open(bs.GRIP_REF_FILE)); assert ref.get("boot") == bs.boot_id(); top = ref["C_stop"] + bs.C_CLEAR
    c0 = rig.C.pos(); rig.C.cap = cap; p, stalled, peak = rig.C.drive(top, timeout=8); rig.C.coast(); time.sleep(0.2)
    print(json.dumps(dict(before=round(c0 - top), after=round(rig.C.pos() - top), stalled=bool(stalled), peak=round(peak, 2), fingers=round(bs.finger_pos(rig)[0]), A=round(rig.A.pos()), B=round(rig.B.pos()))), flush=True)
except Exception:
    import traceback; traceback.print_exc(); code = 1
finally: rig.close()
os._exit(code)
