"""step.py PORT DELTA [name] [cap]: one camera-checked move. Prints the grid before and after, how far the picture moved, and what each cell looks like."""
import sys, os, json, cv2, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import grid
from csicam import Cam
from motion import Axis, fast_move
port = sys.argv[1]; delta = float(sys.argv[2]); name = sys.argv[3] if len(sys.argv) > 3 else "step"; cap = float(sys.argv[4]) if len(sys.argv) > 4 else 0.9
cam = Cam()
def see(tag):
    f, w, d = cam.grab_stable(thr=2.0); fit = grid.find_grid(f); cells, des = grid.cell_stats(fit, f); grid.classify_cells(cells)
    cv2.imwrite(os.path.expanduser("~/chessbot/frames/%s_%s.jpg" % (name, tag)), f, [cv2.IMWRITE_JPEG_QUALITY, 88])
    print(tag, json.dumps(dict(theta=fit["theta"], phase=[round(fit["phase_x"], 1), round(fit["phase_y"], 1)], strength=fit["strength"], xs=[round(v) for v in fit["xs"]], ys=[round(v) for v in fit["ys"]], rows=grid.label_rows(cells))), flush=True)
    return fit
a = see("a")
if delta != 0:
    ax = Axis(port, cap=cap, vmax=150); p0 = ax.pos(); r = fast_move(ax, p0 + delta, cap=cap, vmax=700); ax.coast(); time.sleep(0.25)
    print("move", json.dumps(dict(port=port, start=p0, end=ax.pos(), ok=bool(r[1]), secs=round(r[2], 2), top=round(r[3]))), flush=True)
    b = see("b"); P = grid.P_NOM
    def d(pa, pb): return round(((pb - pa + P / 2) % P) - P / 2, 1)
    print("picture moved (mod one square) x %s y %s" % (d(a["phase_x"], b["phase_x"]), d(a["phase_y"], b["phase_y"])), flush=True)
cam.close(); os._exit(0)
