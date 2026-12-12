"""mv.py PORT TARGET [cap] [fast] : move one motor to an encoder target and report. Gentle by default (Axis.drive, stops as soon as it meets resistance)."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from motion import Axis, fast_move
port = sys.argv[1]; target = float(sys.argv[2]); cap = float(sys.argv[3]) if len(sys.argv) > 3 else 0.3; fast = len(sys.argv) > 4
ax = Axis(port, cap=cap, vmax=150); p0 = ax.pos()
if fast: r = fast_move(ax, target, cap=cap, vmax=700)
else: r = ax.drive(target)
ax.coast(); print(json.dumps(dict(port=port, start=p0, target=target, result=[round(float(x), 2) if not isinstance(x, bool) else x for x in r], end=ax.pos())), flush=True)
os._exit(0)
