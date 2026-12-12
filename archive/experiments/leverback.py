"""leverback.py: carriage all the way to the h-file side, then the bridge backward past the old back limit in 5 mm steps (softly; stops
at the first step that does not go through), with a wide picture at every stop and close pictures at the last one. Gripper stays raised."""
import sys, os, cv2, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs, mover, csicam
from motion import fast_move
STEP, MAX_STEPS = 35.0, int(sys.argv[1]) if len(sys.argv) > 1 else 6
rig = bs.Rig(); code = 0; notes = []
try:
    cal = bs.ready(rig); rig.limits = mover.reach(cal)
    bmin = rig.limits["B"][0] + 3; amin = rig.limits["A"][0] + 3
    a, b0 = mover.cam_over(cal, 7, 0); rig.goto("B", b0); rig.goto("A", amin); rig.goto("B", bmin); rig.cam.set_zoom(1.0)
    f, w, d = rig.cam.grab_stable(thr=2.0); cv2.imwrite("frames/back_0.jpg", f, [cv2.IMWRITE_JPEG_QUALITY, 88]); notes.append((0, round(rig.A.pos()), round(rig.B.pos())))
    for k in range(1, MAX_STEPS + 1):
        a0 = rig.A.pos(); pos, ok, secs, top = fast_move(rig.A, a0 - STEP, cap=0.5, vmax=250); rig.A.coast(); time.sleep(0.3); pos = rig.A.pos()
        f, w, d = rig.cam.grab_stable(thr=2.0); cv2.imwrite("frames/back_%d.jpg" % k, f, [cv2.IMWRITE_JPEG_QUALITY, 88]); notes.append((k, round(pos), round(rig.B.pos()), ok))
        if not ok or abs(pos - a0) < 15: notes.append("step %d did not go through: end of travel at %.0f" % (k, pos)); break
    rig.cam.p.set_controls({"ScalerCrop": (360, 1296, 2304, 1296)}); time.sleep(0.6)
    for lens in (5.0, 8.0):
        rig.cam.set_lens(lens); f, w, d = rig.cam.grab_stable(thr=2.0); cv2.imwrite("frames/backzoom_%d.jpg" % int(lens * 10), f, [cv2.IMWRITE_JPEG_QUALITY, 90])
    print(json.dumps(dict(cal={k: cal[k] for k in ("A_back", "B_left", "B_stop")}, amin=amin, bmin=bmin, notes=notes)), flush=True)
    rig.cam.set_lens(csicam.LENS); rig.cam.set_zoom(csicam.ZOOM); park = cal["park"]; rig.goto("A", amin); rig.goto("B", park[1]); rig.goto("A", park[0])
except Exception:
    import traceback; traceback.print_exc(); print(json.dumps(notes)); code = 1
finally: rig.close()
os._exit(code)
