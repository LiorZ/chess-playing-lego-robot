"""jog.py AXIS DEGREES [power] [tries]: one relative move of the bridge (A) or the carriage (B), no calibration needed. Stops when blocked.
+A = toward the front of the board, +B = toward the a-file. Reports how far the motor turned."""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs
from motion import fast_move
name = sys.argv[1].upper(); d = float(sys.argv[2]); cap = float(sys.argv[3]) if len(sys.argv) > 3 else 0.6; n = int(sys.argv[4]) if len(sys.argv) > 4 else 1
rig = bs.Rig(); code = 0
try:
    ax = getattr(rig, name); p0 = ax.pos(); tries = []
    for k in range(n):
        pos, ok, secs, top = fast_move(ax, p0 + d, cap=cap, vmax=400); ax.coast(); time.sleep(0.3); tries.append((round(ax.pos() - p0), ok))
        if ok or abs(ax.pos() - (p0 + d)) <= 25: break
    print(json.dumps(dict(axis=name, start=round(p0), end=round(ax.pos()), asked=d, tries=tries, C=round(rig.C.pos()))), flush=True)
except Exception:
    import traceback; traceback.print_exc(); code = 1
finally: rig.close()
os._exit(code)
