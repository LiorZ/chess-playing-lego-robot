"""gripfind.py ROW COL [c_down]: lower the empty gripper over an empty square and photograph the fingers, to find where the grip point is in the camera's picture."""
import sys, os, json, time, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs, mover
row, col = int(sys.argv[1]), int(sys.argv[2]); cdown = float(sys.argv[3]) if len(sys.argv) > 3 else 400.0; rig = bs.Rig(); code = 0
def snap(name):
    f, w, d = rig.cam.grab_stable(thr=2.0); cv2.imwrite("frames/gf_%s.jpg" % name, f, [cv2.IMWRITE_JPEG_QUALITY, 90])
    print("snap %s  A %d B %d C %d D %d fingers %d" % (name, rig.A.pos(), rig.B.pos(), rig.C.pos(), rig.D.pos(), bs.finger_pos(rig)[0]), flush=True)
try:
    cal = bs.load_cal(); rig.limits = mover.reach(cal); hand = mover.Hand(rig, dict(c_down=cdown))
    a, b = mover.cam_over(cal, row, col); rig.goto("B", b); rig.goto("A", a); frame, fit = rig.see(prior=False)
    print("grid seen:", bs.board_seen(fit), "centre error", mover.centre_error(frame, fit) if bs.board_seen(fit) else None, "Ploc", fit.get("Ploc"), flush=True)
    snap("0_raised_wide"); hand.approach(); snap("1_raised_approach")
    print("down", hand.down(), flush=True); snap("2_down_approach")
    p, how, touch = hand.close(); print("closed:", p, how, touch, flush=True); snap("3_down_closed")
    rig.cam.set_zoom(1.0); snap("4_down_closed_wide"); rig.cam.set_zoom(None or __import__("csicam").ZOOM)
    hand.approach(); hand.up(); bs.clear_view(rig); snap("5_end")
except Exception as e:
    import traceback; traceback.print_exc(); code = 1
finally: rig.close()
os._exit(code)
