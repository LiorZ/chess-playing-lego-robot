"""liftonly.py [degrees] [power]: gripper up by at most this many motor degrees (stops when it meets resistance). Reports what the motor did."""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs
deg = float(sys.argv[1]) if len(sys.argv) > 1 else 700.0; cap = float(sys.argv[2]) if len(sys.argv) > 2 else 0.6
rig = bs.Rig(); code = 0
try:
    c0 = rig.C.pos(); rig.C.cap = cap; t = time.time(); p, stalled, peak = rig.C.drive(c0 - deg, timeout=14); rig.C.coast(); time.sleep(0.3); c1 = rig.C.pos()
    print(json.dumps(dict(start=round(c0), stop=round(c1), rose=round(c0 - c1), met_resistance=bool(stalled), secs=round(time.time() - t, 1), fingers=round(bs.finger_pos(rig)[0]), B=round(rig.B.pos()))), flush=True)
except Exception:
    import traceback; traceback.print_exc(); code = 1
finally: rig.close()
os._exit(code)
