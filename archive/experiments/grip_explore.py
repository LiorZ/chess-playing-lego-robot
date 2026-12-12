"""grip_explore.py TAG cmd cmd ...   cmds: goto:STOPKEY | A+30 | B-20 | C+40 | D+50 (gentle, stops at resistance) | snap
Small pictures go to frames/TAG_NN.jpg (640x360)."""
import sys, os, json, time, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs
tag = sys.argv[1]; rig = bs.Rig(); cal = bs.load_cal(); n = 0; code = 0
CAPS = {"C": (0.6, 0.3), "D": (0.4, 0.4)}          # (minus direction, plus direction)
try:
    if cal: bs.set_limits(rig, cal)
    for cmd in sys.argv[2:]:
        if cmd == "snap":
            f, w, d = rig.cam.grab_stable(thr=2.0); cv2.imwrite("frames/%s_%02d.jpg" % (tag, n), cv2.resize(f, (640, 360), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 80])
            print("snap %02d  A %d B %d C %d D %d" % (n, rig.A.pos(), rig.B.pos(), rig.C.pos(), rig.D.pos()), flush=True); n += 1
        elif cmd.startswith("goto:"):
            a, b = cal["stops"][cmd[5:]]; rig.goto("B", b); rig.goto("A", a); print("at stop", cmd[5:], rig.A.pos(), rig.B.pos(), flush=True)
        else:
            name = cmd[0]; delta = float(cmd[1:]); ax = getattr(rig, name)
            if name in "AB": rig.goto(name, ax.pos() + delta); print(cmd, "->", ax.pos(), flush=True)
            else:
                ax.cap = CAPS[name][0 if delta < 0 else 1]; p0 = ax.pos(); p, stalled, peak = ax.drive(p0 + delta, timeout=6); ax.coast()
                print("%s: %d -> %d  %s  peak power %.2f" % (cmd, p0, p, "STALLED" if stalled else "ok", peak), flush=True)
                if stalled: print("stopping the sequence here", flush=True); break
except Exception as e:
    import traceback; traceback.print_exc(); code = 1
finally:
    rig.close()
os._exit(code)
