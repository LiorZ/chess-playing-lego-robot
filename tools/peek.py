"""peek.py ROW COL [name]: put the camera over a square, save a half-size picture, and say where a light wooden piece on it stands
relative to the square centre (px and mm, corrected for the piece leaning away from the picture centre)."""
import sys, os, cv2, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs, mover, grid
row, col = int(sys.argv[1]), int(sys.argv[2]); name = sys.argv[3] if len(sys.argv) > 3 else "peek"; rig = bs.Rig(); code = 0
try:
    cal = bs.load_cal(); rig.limits = mover.reach(cal); a, b, ac, bc, at = mover.view_of(rig, cal, row, col); NX, NY = mover.NADIR; rig.goto("B", bc); rig.goto("A", ac)      # the square straight below the lens
    frame, fit = rig.see(prior=False); cv2.imwrite("frames/%s.jpg" % name, cv2.resize(frame, (640, 360), interpolation=cv2.INTER_AREA))
    ex, ey = mover.centre_error(frame, fit, at); sx, sy = 640 + ex, 360 + ey
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV); mask = ((hsv[:, :, 1] > 60) & (hsv[:, :, 2] > 90)).astype(np.uint8)
    near = np.zeros_like(mask); cv2.circle(near, (int(sx), int(sy)), int(fit["Ploc"] * 0.75), 1, -1); mask &= near
    n, lab, st, cen = cv2.connectedComponentsWithStats(mask)
    if n > 1 and st[1:, 4].max() > 800:
        i = 1 + int(np.argmax(st[1:, 4])); hx, hy = cen[i]; bx = NX + (hx - NX) * 0.79; by = NY + (hy - NY) * 0.79      # the middle of what is seen leans away from the point straight below the lens
        print("piece base is %+.0f px right, %+.0f px toward the basket of the square centre (%+.1f mm, %+.1f mm)" % (bx - sx, by - sy, (bx - sx) * 32 / fit["Ploc"], (by - sy) * 32 / fit["Ploc"]), flush=True)
    else:                                                     # a dark piece shows only on a white square
        ref = bs.load_ref(); px, py = mover.piece_offset(frame, fit, ref, row, col, at) if ref is not None else (0.0, 0.0)
        if px or py: print("piece (dark) is %+.0f px right, %+.0f px toward the basket of the square centre (%+.1f mm, %+.1f mm)" % (px, py, px * 32 / fit["Ploc"], py * 32 / fit["Ploc"]), flush=True)
        else: print("no piece that the camera can tell from the square", flush=True)
    park = cal.get("park")
    if park: rig.goto("B", park[1]); rig.goto("A", park[0])           # back to where the next move expects the gantry
except Exception as e:
    import traceback; traceback.print_exc(); code = 1
finally: rig.close()
os._exit(code)
