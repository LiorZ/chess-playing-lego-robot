"""leverpress.py [finger_degrees] [depth] : first try at pressing the turn lever. The gantry must already stand in the corner behind h8
(carriage at the h-file end, bridge at the back end). Turns the fingers from their wide-open rest toward sideways by about
finger_degrees (8 motor degrees per finger degree, after about 250 degrees of slack on reversal), lowers the gripper softly in 1 cm steps
(stops at the first step that meets resistance, at most depth motor degrees, 6 per mm), waits, and raises it again. Fingers stay turned."""
import sys, os, cv2, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs, mover, csicam
rot = float(sys.argv[1]) if len(sys.argv) > 1 else 60.0; depth = float(sys.argv[2]) if len(sys.argv) > 2 else 400.0
force = float(sys.argv[3]) if len(sys.argv) > 3 else 0.3                    # motor power for the press itself (the free way down is always done at 0.3)
SLACK, PER_DEG = 250.0, 8.0
rig = bs.Rig(); code = 0; out = dict(steps=[])
try:
    out["gantry"] = (round(rig.A.pos()), round(rig.B.pos()))
    rig.prepare_gripper(); top = rig.c_top; f0 = bs.finger_pos(rig)[0]; out["fingers_before"] = round(f0)
    if abs(f0 - bs.D_WIDE) > 30: f0 = bs.move_fingers(rig, bs.D_WIDE, cap=0.45); out["fingers_reset"] = round(f0)      # always start the turn from the wide-open rest, so the angle is repeatable
    if rot:
        target = f0 + SLACK + PER_DEG * rot; f1 = bs.move_fingers(rig, target, cap=0.45); out["fingers_after"] = round(f1); out["fingers_target"] = round(target)
    rig.C.cap = 0.3; reached = 0.0
    for d in range(60, int(depth) + 1, 60):
        p, stalled, peak = rig.C.drive(top + d, timeout=4); rig.C.coast(); time.sleep(0.2); p = rig.C.pos(); out["steps"].append((d, round(p - top), bool(stalled), round(peak, 2)))
        reached = p - top
        if stalled or abs(p - (top + d)) > 20: break
    if force > 0.3 and reached < depth - 20:                                    # resting on the handle: now push it down with more power
        rig.C.cap = force; p, stalled, peak = rig.C.drive(top + depth, timeout=5); time.sleep(0.4); rig.C.coast(); time.sleep(0.2); p = rig.C.pos()
        out["contact"] = round(reached); out["push"] = (round(p - top), bool(stalled), round(peak, 2)); reached = p - top
    out["lowest"] = round(reached); time.sleep(1.5)
    rig.cam.set_zoom(1.0); f, w, dd = rig.cam.grab_stable(thr=2.0); cv2.imwrite("frames/press_down.jpg", f, [cv2.IMWRITE_JPEG_QUALITY, 90]); rig.cam.set_zoom(csicam.ZOOM)
    if "stay" in sys.argv: out["stays_down"] = True
    else: rig.C.cap = 0.6; p, stalled, peak = rig.C.drive(top, timeout=8); rig.C.coast(); out["back_up"] = round(rig.C.pos() - top)
    print(json.dumps(out), flush=True)
except Exception:
    import traceback; traceback.print_exc(); print(json.dumps(out)); code = 1
    try: rig.C.coast(); rig.D.coast()
    except Exception: pass
finally: rig.close()
os._exit(code)
