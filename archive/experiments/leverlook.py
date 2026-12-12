"""leverlook.py: wide pictures of the corner behind h8, where the turn lever is. Camera as far back as the bridge goes, carriage in steps
toward its end stop on the h-file side. Only the camera looks; the gripper stays raised and nothing is touched."""
import sys, os, cv2, json, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs, mover
rig = bs.Rig(); code = 0; notes = []
try:
    cal = bs.ready(rig); rig.limits = mover.reach(cal); rig.cam.set_zoom(1.0)
    bmin = rig.limits["B"][0] + 3; amin = rig.limits["A"][0] + 3
    a, b0 = mover.cam_over(cal, 7, 0); rig.goto("B", b0); rig.goto("A", amin)
    for k, b in enumerate((b0, (b0 + bmin) / 2.0, bmin)):
        rig.goto("B", b); f, w, d = rig.cam.grab_stable(thr=2.0)
        cv2.imwrite("frames/lever_%d.jpg" % k, f, [cv2.IMWRITE_JPEG_QUALITY, 88]); notes.append((k, round(rig.A.pos()), round(rig.B.pos())))
    print(json.dumps(dict(cal={k: cal[k] for k in ("A_back", "B_left", "B_stop")}, limits=rig.limits, notes=notes)), flush=True)
    rig.cam.set_zoom(__import__("csicam").ZOOM); park = cal["park"]; rig.goto("B", park[1]); rig.goto("A", park[0])
except Exception:
    import traceback; traceback.print_exc(); code = 1
finally: rig.close()
os._exit(code)
