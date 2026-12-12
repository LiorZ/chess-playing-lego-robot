"""survey.py: wide pictures along the a-file side of the board (where the turn lever is) and along the back edge (where the basket is).
Only the camera looks; the gripper stays raised and nothing is touched."""
import sys, os, cv2, json, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs, mover
rig = bs.Rig(); code = 0; notes = []
try:
    cal = bs.ready(rig); rig.limits = mover.reach(cal); rig.cam.set_zoom(1.0); side = []; back = []
    bmax = rig.limits["B"][1] - 3; amin = rig.limits["A"][0] + 3
    for row in (0, 2, 4, 6):                                   # along the a-file side, camera as far out as the carriage goes
        a, b = mover.cam_over(cal, row, 7); rig.goto("A", mover.cam_a(rig, a)); rig.goto("B", bmax); f, w, d = rig.cam.grab_stable(thr=2.0)
        cv2.imwrite("frames/survey_side_%d.jpg" % row, f); side.append(cv2.resize(f, (640, 360))); notes.append(("side", row, round(rig.A.pos()), round(rig.B.pos())))
    for col in (6, 4, 2, 0):                                   # along the back edge, camera as far back as the bridge goes
        a, b = mover.cam_over(cal, 7, col); rig.goto("A", amin); rig.goto("B", mover.cam_b(rig, b)); f, w, d = rig.cam.grab_stable(thr=2.0)
        cv2.imwrite("frames/survey_back_%d.jpg" % col, f); back.append(cv2.resize(f, (640, 360))); notes.append(("back", col, round(rig.A.pos()), round(rig.B.pos())))
    cv2.imwrite("frames/survey_side.jpg", np.vstack([np.hstack(side[:2]), np.hstack(side[2:])]), [cv2.IMWRITE_JPEG_QUALITY, 82])
    cv2.imwrite("frames/survey_back.jpg", np.vstack([np.hstack(back[:2]), np.hstack(back[2:])]), [cv2.IMWRITE_JPEG_QUALITY, 82])
    print(json.dumps(dict(cal={k: cal[k] for k in ("A_back", "B_left", "B_stop")}, limits=rig.limits, notes=notes)), flush=True)
    rig.cam.set_zoom(__import__("csicam").ZOOM); park = cal["park"]; rig.goto("B", park[1]); rig.goto("A", park[0])
except Exception:
    import traceback; traceback.print_exc(); code = 1
finally: rig.close()
os._exit(code)
