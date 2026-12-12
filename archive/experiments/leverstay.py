"""leverstay.py: carriage all the way to the h-file side, bridge all the way back (softly, 5 mm steps past the old limit until a step
does not go through), one wide picture, and the gantry STAYS there. Gripper stays raised."""
import sys, os, cv2, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs, mover, csicam
from motion import fast_move
rig = bs.Rig(); code = 0; notes = []
try:
    cal = bs.ready(rig); rig.limits = mover.reach(cal)
    bmin = rig.limits["B"][0] + 3; amin = rig.limits["A"][0] + 3
    a, b0 = mover.cam_over(cal, 7, 0); rig.goto("B", b0); rig.goto("A", amin); rig.goto("B", bmin)
    for k in range(1, 9):
        a0 = rig.A.pos(); pos, ok, secs, top = fast_move(rig.A, a0 - 35.0, cap=0.5, vmax=250); rig.A.coast(); time.sleep(0.3); pos = rig.A.pos(); notes.append((k, round(pos), ok))
        if not ok or abs(pos - a0) < 15: break
    rig.cam.set_zoom(1.0); f, w, d = rig.cam.grab_stable(thr=2.0); cv2.imwrite("frames/corner_wide.jpg", f, [cv2.IMWRITE_JPEG_QUALITY, 92])
    rig.cam.set_zoom(csicam.ZOOM); f, w, d = rig.cam.grab_stable(thr=2.0); cv2.imwrite("frames/corner_normal.jpg", f, [cv2.IMWRITE_JPEG_QUALITY, 92])
    print(json.dumps(dict(A=round(rig.A.pos()), B=round(rig.B.pos()), amin=amin, bmin=bmin, notes=notes)), flush=True)
except Exception:
    import traceback; traceback.print_exc(); print(json.dumps(notes)); code = 1
finally: rig.close()
os._exit(code)
