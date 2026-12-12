"""leverstay2.py: from wherever the gantry stands (same power-up, stored calibration): carriage to the h-file end, then the bridge
backward softly in 5 mm steps until a step does not go through. One wide picture; the gantry STAYS there. Gripper is not touched."""
import sys, os, cv2, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs, mover, csicam
from motion import fast_move
rig = bs.Rig(); code = 0; notes = []
try:
    cal = bs.load_cal(); assert cal, "no calibration from this power-up"
    rig.limits = mover.reach(cal); bmin = rig.limits["B"][0] + 3; start = (round(rig.A.pos()), round(rig.B.pos()))
    rig.goto("B", bmin)
    for k in range(1, 13):
        a0 = rig.A.pos(); pos, ok, secs, top = fast_move(rig.A, a0 - 35.0, cap=0.5, vmax=250); rig.A.coast(); time.sleep(0.3); pos = rig.A.pos(); notes.append((k, round(pos), ok))
        if not ok or abs(pos - a0) < 15: break
    rig.cam.set_zoom(1.0); f, w, d = rig.cam.grab_stable(thr=2.0); cv2.imwrite("frames/corner_wide.jpg", f, [cv2.IMWRITE_JPEG_QUALITY, 92])
    rig.cam.set_zoom(csicam.ZOOM)
    print(json.dumps(dict(start=start, A=round(rig.A.pos()), B=round(rig.B.pos()), A_back=cal["A_back"], notes=notes)), flush=True)
except Exception:
    import traceback; traceback.print_exc(); print(json.dumps(notes)); code = 1
finally: rig.close()
os._exit(code)
