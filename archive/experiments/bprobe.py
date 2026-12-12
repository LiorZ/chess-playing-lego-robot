"""bprobe.py END [STEP]: creep motor B from the right camera stop toward its far end, up to END degrees from the end stop, in small
steps. After every step the picture must have moved as far as the motor says; if not (gear off the rack, slipping) or the motor stalls, stop."""
import sys, os, json, time, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs, grid
END = float(sys.argv[1]); STEP = float(sys.argv[2]) if len(sys.argv) > 2 else 50.0; rig = bs.Rig(); code = 0
try:
    cal = bs.load_cal(); bs.set_limits(rig, cal); bs.clear_view(rig); a, b = cal["stops"]["11"]; rig.goto("B", b); rig.goto("A", a)
    frame, fit = rig.see(prior=True); x0 = fit["centre"][0]; b0 = rig.B.pos(); print("start B %d (%.0f from stop), grid x %.0f, seen %s" % (b0, b0 - cal["B_stop"], x0, bs.board_seen(fit)), flush=True)
    rig.B.cap = 0.5; good = b0
    while rig.B.pos() - cal["B_stop"] < END - 5:
        target = min(rig.B.pos() + STEP, cal["B_stop"] + END); p, stalled, peak = rig.B.drive(target, timeout=5); rig.B.coast(); time.sleep(0.2)
        frame, fit = rig.see(prior=False); seen = bs.board_seen(fit); x = fit["centre"][0]; P = fit["Ploc"]
        off = bs.wrap(x - x0 + (rig.B.pos() - b0) * bs.PXDEG["B"], P) if seen else None
        edge = None
        if seen:
            for k in (3, 2, 1, 0, -1):
                if grid.col_check(frame, fit["H"], k): edge = grid.to_img(fit["H"], k + 1, 0)[0]; break
        print("B %d (%.0f from stop) %s peak %.2f | grid %s, picture vs motor %s px, board right edge at x %s" % (rig.B.pos(), rig.B.pos() - cal["B_stop"], "STALLED" if stalled else "ok", peak, "seen" if seen else "NOT seen", None if off is None else round(off), None if edge is None else round(edge)), flush=True)
        cv2.imwrite("frames/bprobe.jpg", cv2.resize(frame, (640, 360)))
        if stalled or (off is not None and abs(off) > 40): print("stopping here", flush=True); break
        if seen: good = rig.B.pos(); x0 = x; b0 = rig.B.pos()
    print("furthest good position: %d = %.0f from the end stop" % (good, good - cal["B_stop"]), flush=True)
    rig.B.drive(cal["stops"]["11"][1], timeout=8); rig.B.coast(); park = cal["park"]; rig.goto("B", park[1]); rig.goto("A", park[0])
except Exception as e:
    import traceback; traceback.print_exc(); code = 1
finally: rig.close()
os._exit(code)
