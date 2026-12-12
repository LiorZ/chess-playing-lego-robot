"""leverlook2.py: close pictures of the corner behind h8 (the turn lever), at three focus settings. Only the camera looks."""
import sys, os, cv2, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs, mover, csicam
rig = bs.Rig(); code = 0
try:
    cal = bs.ready(rig); rig.limits = mover.reach(cal)
    bmin = rig.limits["B"][0] + 3; amin = rig.limits["A"][0] + 3
    a, b0 = mover.cam_over(cal, 7, 0); rig.goto("B", b0); rig.goto("A", amin); rig.goto("B", bmin)
    rig.cam.p.set_controls({"ScalerCrop": (360, 1296, 2304, 1296)}); time.sleep(0.6)
    for lens in (5.0, 7.5, 10.0):
        rig.cam.set_lens(lens); f, w, d = rig.cam.grab_stable(thr=2.0); cv2.imwrite("frames/leverzoom_%d.jpg" % int(lens * 10), f, [cv2.IMWRITE_JPEG_QUALITY, 90])
    print(json.dumps(dict(A=round(rig.A.pos()), B=round(rig.B.pos()))), flush=True)
    rig.cam.set_lens(csicam.LENS); rig.cam.set_zoom(csicam.ZOOM); park = cal["park"]; rig.goto("B", park[1]); rig.goto("A", park[0])
except Exception:
    import traceback; traceback.print_exc(); code = 1
finally: rig.close()
os._exit(code)
