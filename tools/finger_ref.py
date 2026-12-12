"""finger_ref.py : re-reference the finger scale. With the gripper raised and empty, the fingers are closed gently until they meet each
other; that position is 1420 on the finger scale (measured 2026-12-04 before the finger drive slipped). Then they are opened to the
approach opening and wide, with a picture of each."""
import sys, os, json, time, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs, mover
CLOSED = 1420.0; rig = bs.Rig(); code = 0
def snap(name):
    f, w, d = rig.cam.grab_stable(thr=2.0); cv2.imwrite("frames/fr_%s.jpg" % name, cv2.resize(f, (640, 360)), [cv2.IMWRITE_JPEG_QUALITY, 85])
    print("snap %s  C %d D %d fingers %d" % (name, rig.C.pos(), rig.D.pos(), bs.finger_pos(rig)[0]), flush=True)
try:
    hand = mover.Hand(rig, dict(push=0.4, hold=0.05)); snap("0_start")
    if "open" in sys.argv: print("opened a little first:", bs.move_fingers(rig, bs.finger_pos(rig)[0] - 250, cap=0.45), flush=True); snap("0b_opened")
    p, how, touch = hand.close(); print("closed:", p, how, touch, flush=True); snap("1_closed")
    if how != "contact": raise RuntimeError("fingers did not meet")
    st = json.load(open(bs.FINGER_FILE)); st["zero"] += CLOSED - touch; st["last"] = rig.D.pos() + st["zero"]; json.dump(st, open(bs.FINGER_FILE, "w")); print("scale shifted by", CLOSED - touch, flush=True)
    hand.approach(); snap("2_approach"); bs.clear_view(rig); snap("3_wide")
except Exception as e:
    import traceback; traceback.print_exc(); code = 1
finally: rig.close()
os._exit(code)
