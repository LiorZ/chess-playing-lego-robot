"""aimcheck.py ROW COL [c_down]: does the gripper come down where the camera says the square is? The square must be EMPTY.
Aims at the square centre exactly as a pick-up would (camera look, then the fixed camera-to-gripper distance), lowers the empty gripper,
closes it and photographs the fingertips. Prints where the centre of that square shows in the same picture."""
import sys, os, json, time, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs, mover, grid
row, col = int(sys.argv[1]), int(sys.argv[2]); cdown = float(sys.argv[3]) if len(sys.argv) > 3 else 400.0; rig = bs.Rig(); code = 0
try:
    cal = bs.ready(rig); rig.limits = mover.reach(cal); hand = mover.Hand(rig, dict(c_down=cdown))
    a, b = mover.over_square(rig, cal, row, col, None); mover.goto_precise(rig, "B", mover.grip_b(rig, b)); mover.goto_precise(rig, "A", a)
    frame, fit = rig.see(prior=False); out = dict(square=(row, col), aim=(round(a), round(b)), at=(round(rig.A.pos()), round(rig.B.pos())), grid=bool(bs.board_seen(fit)))
    if bs.board_seen(fit):                                    # every square centre in view, as picture coordinates; the one nearest the expected grip point is the target
        G = __import__("numpy").linalg.inv(fit["H"]); ex = bs.XC - mover.GRIP_DB * bs.PXDEG["B"]; ey = bs.YC - mover.GRIP_DA * bs.PXDEG["A"]
        q = G @ __import__("numpy").array([ex, ey, 1.0]); u, v = q[0] / q[2], q[1] / q[2]; import numpy as np
        cx, cy = grid.to_img(fit["H"], np.floor(u) + 0.5, np.floor(v) + 0.5); out["square_centre_px"] = (round(float(cx), 1), round(float(cy), 1)); out["expected_grip_px"] = (round(ex, 1), round(ey, 1)); out["Ploc"] = round(fit["Ploc"], 1)
    hand.approach(); out["down"] = hand.down(); p, how, touch = hand.close(); out["closed"] = (round(p), how)
    f, w, d = rig.cam.grab_stable(thr=2.0); cv2.imwrite("frames/aimcheck_%d%d.jpg" % (row, col), f, [cv2.IMWRITE_JPEG_QUALITY, 90])
    hand.approach(); hand.up(); mover.fingers_out(rig, col); print(json.dumps(out), flush=True)
    park = cal["park"]; rig.goto("B", park[1]); rig.goto("A", park[0])
except Exception as e:
    import traceback; traceback.print_exc(); code = 1
finally: rig.close()
os._exit(code)
