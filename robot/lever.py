"""lever.py: the turn lever (handle) behind the h8 corner of the board. No model, no guessing: plain picture arithmetic.

Handle UP   = the robot's turn.  Handle DOWN = the human's turn.
The robot ends its turn by pressing the handle down with the gripper (press), then watches it once a second (wait_for_turn) until the
human lifts it again.

Watching position: carriage at its end on the h-file side, bridge a calibrated distance (WATCH_A) behind the back stop, camera turned toward the basket, whole
field of view (zoom 1). In that picture (top = toward the board, as in all pictures) the handle, when DOWN, lies over the dark
brown plate at the bottom left: a grey arm with a small red end. When UP, the arm has come toward the camera and its red piece fills
the bottom edge of the picture. Anything else (plate not in view, no red at all, red in between) reads "unclear" and changes nothing.
Stored examples: frames/lever_new_down.jpg and frames/lever_new_up.jpg.

  python3 lever.py classify FILE...   what the rule says about stored pictures
  python3 lever.py state              one picture from where the camera stands, and what it shows
  python3 lever.py press              press the handle down (gantry must stand in the corner, gripper up, fingers folded back)
  python3 lever.py wait [seconds]     watch once a second until the handle is up (default: no time limit)
  python3 lever.py turn [seconds]     press, then wait
  python3 lever.py home               arm to the watching position from anywhere, with or without a calibration (used at power-up)
"""
import sys, os, json, time, cv2, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import boardscan as bs                # (no camera or motor board is opened by this: that happens when a Rig is made)

ROI = (280, 480, 620, 720)           # x0, y0, x1, y1 in the 1280 x 720 whole-view picture: where the handle's red piece shows (camera as mounted on 2026-12-11)
PLATE = (480, 345, 900, 490)         # the dark brown plate next to it: must look like the plate, else the camera is not looking at this corner (or something is in the way)
UP_ROW = 655                         # handle UP: the arm comes toward the camera and its red piece fills the bottom edge of the picture, below this row (about 11000 red pixels there; none when down)
UP_RED = 1500                        # at least this many red pixels below UP_ROW = up
DOWN_RED, DOWN_ROW = 500, 640        # handle DOWN: the small red end of the lying arm, 1300 to 1500 red pixels around row 563: at least DOWN_RED of them, mean row above DOWN_ROW, and none at the bottom edge
GREY = (480, 200, 900, 310)          # the light grey strip between the board and that plate: the yardstick for "dark" (a fixed brightness limit failed as soon as a lamp was switched on, 2026-12-11)
PLATE_DARK = 0.75                    # share of the plate area that must be darker than 0.7 x the grey strip (0.97 to 1.0 when the camera is in the watching position, in lamp light and without; 0.13 one bridge step away)
WATCH_A = -230.0                    # the watching position of the bridge, in motor degrees from the calibrated back stop (the end of the rail is at about -239 to -249: never go there by pushing)
WATCH_ROW = 334                      # where the grey strip behind the board must end in the whole-view picture (see strip_row) for the gripper to come down on the right part of the handle. 328 is the very end of the rail (never aim there); the press still worked at 341 and failed at 354 (2026-12-11)
NEAR_B = 12.0                        # the quick run of the carriage ends this many motor degrees before its end stop known from the calibration (a gentle run from further away stalls on the stiff spots of the carriage drive)
PAWN_DEPTH = 400.0                   # motor C degrees below the raised position: about pawn height (6 degrees per mm)
PRESS_RIGHT_MM = 5.0                 # the gripper comes down this far toward the a-file from the carriage end stop: on the tip of the handle, where it has the most leverage (at the end stop itself the press "barely made it", 2026-12-11). It was 8 until 2026-12-12: that landed too far toward the king side, and the first press of a turn often did not take (the second one did). With 6 every first press took (three of three) but the gripper "almost missed" the handle: 5 since then, 1 mm further toward the lever
SHIFT_MM = 15.0                      # after pressing, the carriage moves this far toward the a-file before the gripper goes up, so it does not catch under the handle (10 until 2026-12-11: the gripper still brushed the handle on its way up)

def measure(frame):
    """-> (red pixels in ROI, their mean row or None, dark share of the plate area, red pixels at the bottom edge)"""
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV); h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    x0, y0, x1, y1 = ROI; red = (((h < 8) | (h > 172)) & (s > 120) & (v > 90))[y0:y1, x0:x1]; n = int(red.sum())
    row = round(float(np.nonzero(red)[0].mean()) + y0, 1) if n else None
    px0, py0, px1, py1 = PLATE; gx0, gy0, gx1, gy1 = GREY; grey = float(np.median(v[gy0:gy1, gx0:gx1]))
    dark = float((v[py0:py1, px0:px1] < 0.7 * grey).mean()) if grey > 60 else 0.0
    return n, row, round(dark, 2), int(red[max(0, UP_ROW - y0):].sum())

def classify(frame):
    """-> ("down" | "up" | "unclear" | "dark", red pixels, their mean row, dark share of the plate). "dark": the room is too dark to see anything"""
    red, row, dark, low = measure(frame)
    if float(np.percentile(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), 90)) < 45: return "dark", red, row, dark
    if dark < PLATE_DARK: state = "unclear"
    elif low >= UP_RED: state = "up"
    elif red >= DOWN_RED and row <= DOWN_ROW and low < 200: state = "down"
    else: state = "unclear"
    return state, red, row, dark

def log(msg): print(time.strftime("%H:%M:%S"), msg, flush=True)

def strip_row(frame):
    """the picture row where the light grey strip behind the board ends and the dark brown plate begins (whole-view picture, columns
    620 to 900, right of the handle), or None when no such step is in view. It tells how far back the bridge stands, to a pixel."""
    v = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)[:, 620:900].astype(np.float32); prof = cv2.GaussianBlur(np.median(v, axis=1).reshape(-1, 1), (1, 9), 0).ravel()
    d = prof[12:] - prof[:-12]; lo, hi = 230, 520; i = int(np.argmin(d[lo:hi])) + lo
    return (i + 6) if d[i] < -45 else None

def edge_col(frame):
    """the picture column where the bright beam left of the brown plate ends and the plate begins (whole-view picture, rows 400 to 480),
    or None. It tells where the carriage stands sideways, to a pixel (6 px = 1 mm): at its end stop this edge shows at the same column
    every time. Only logged so far (press_history.jsonl), to find out whether the carriage always reaches the stop before a press."""
    v = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)[400:480, :].astype(np.float32); prof = cv2.GaussianBlur(np.median(v, axis=0).reshape(1, -1), (9, 1), 0).ravel()
    d = prof[8:] - prof[:-8]; lo, hi = 380, 520; i = int(np.argmin(d[lo:hi])) + lo
    return (i + 4) if d[i] < -40 else None

def settle(rig, base=None):
    """Bring the bridge to the pressing spot by camera: small moves until the grey strip ends at picture row WATCH_ROW. The motor numbers
    alone are not exact enough for this (after a few moves the calibration can be 4 mm out, and 4 mm forward the gripper comes down on
    the wrong part of the handle). Never more than 6 mm in all from where the numbers put it, and a move that does not go through
    ends it: nothing is pushed. Returns the row reached (None = strip not in view, nothing moved). base: the position the numbers give,
    when the bridge may already have been moved away from it (a second settling while waiting)."""
    start = rig.A.pos() if base is None else base; row = None
    for k in range(4):
        rig.cam.set_zoom(1.0); frame, w, d = rig.cam.grab_stable(thr=2.0); row = strip_row(frame)
        if row is None or abs(row - WATCH_ROW) <= 3: break
        step = float(np.clip(-(row - WATCH_ROW) / 0.888, -30.0, 30.0)); target = rig.A.pos() + step       # 0.888 picture rows per motor degree at whole view; + = bridge toward the board
        if abs(target - start) > 42: break
        p0 = rig.A.pos(); rig.A.drive(target, tol=2, timeout=3); rig.A.coast(); time.sleep(0.2)
        if abs(rig.A.pos() - p0) < 0.3 * abs(step): break
    log("  pressing spot: strip ends at row %s (wanted %d), bridge moved %+.0f deg from the calibrated position" % (row, WATCH_ROW, rig.A.pos() - start)); return row

EDGE_AT_STOP = 441                   # picture column of edge_col() with the carriage on its end stop (437 to 445 in ten presses, 2026-12-12); 6 px = 1 mm
def to_stop(rig, cal):
    """Make sure the carriage really stands on its end stop. The soft steps of to_corner end when one of them does not go through,
    and that can be a stiff spot of the carriage drive short of the stop: on 2026-12-12 16:20 the carriage stood 21 motor degrees
    (3 mm) short, the camera showed the same 3 mm (edge at column 424), the gripper came down that much toward the king side and
    the press missed the handle. This is what made a first press fail and its repeat work. The camera decides (the count is
    used when the picture cannot be read): while the carriage is more than about 1 mm short, it is pushed on in small steps
    with more power, at most six times."""
    from motion import fast_move
    def short():
        rig.cam.set_zoom(1.0); e = edge_col(rig.cam.grab(settle=0.15))
        return (EDGE_AT_STOP - e, "camera") if e is not None else ((rig.B.pos() - cal["B_stop"]) * 0.76, "count")      # in picture columns: 0.76 per motor degree
    gap, by = short(); first = gap; n = 0
    while gap > 7 and n < 6:
        p0 = rig.B.pos(); fast_move(rig.B, p0 - 28.0, cap=0.7, vmax=200, tol=5); rig.B.coast(); time.sleep(0.3); n += 1; gap, by = short()
    if n: log("  carriage stood %.1f mm short of its end stop (by %s): pushed on %d time(s), now %.1f mm" % (first / 6.0, by, n, gap / 6.0))

def to_corner(rig, cal=None):
    """To the watching position: carriage at its end on the h-file side, bridge WATCH_A motor degrees behind the calibrated back stop.
    The carriage end is a real stop and is met softly, in small steps, until a step does not go through. The bridge has NO stop at
    the back any more: pushed against the end of its rail it twists and can come off (seen 2026-12-11, and the motor count slips),
    so it only ever goes to the calibrated position, never by feel. Without a calibration the bridge is not moved at all."""
    from motion import fast_move
    if cal:
        keep = rig.limits; rig.limits = {}
        try:
            target = cal["A_back"] + WATCH_A
            if rig.B.pos() > cal["B_stop"] + NEAR_B:                # carriage first, and not along the back of the board: the way there leads past the basket (see boardscan.cross_to). Until 2026-12-12 the bridge went back first and the carriage then crossed right over the basket
                bs.cross_to(rig, cal, max(rig.A.pos(), cal["A_back"]) if rig.B.pos() > cal["B_left"] + 150 else rig.A.pos(), cal["B_stop"] + NEAR_B)
            if abs(rig.A.pos() - target) > 3:
                rig.goto("A", target)
                if abs(rig.A.pos() - target) > 3: rig.A.drive(target, tol=3, timeout=3); rig.A.coast()
        finally: rig.limits = keep
    for k in range(12):
        p0 = rig.B.pos(); pos, ok, secs, top = fast_move(rig.B, p0 - 28.0, cap=0.5, vmax=200, tol=5); rig.B.coast(); time.sleep(0.3)
        if not ok or abs(rig.B.pos() - p0) < 10: break
    if cal: settle(rig); to_stop(rig, cal)
    return round(rig.A.pos()), round(rig.B.pos())

def lift(rig):
    """Gripper up until it meets its top stop, then parked just below it. The motor count is not trusted: the lift drive slips when the
    gripper is held back (pressing the handle, brushing it on the way up), so after every press the top is found again. The stop
    itself is repeatable: found four times in a row from 2.5 cm below, at working power and gently, it was within 3 motor degrees
    (lifttest.py, 2026-12-11)."""
    import boardscan as bs
    c0 = rig.C.pos(); rig.C.cap = 0.6; p, stalled, peak = rig.C.drive(c0 - 1100, timeout=14); rig.C.coast(); time.sleep(0.3); c1 = rig.C.pos()
    if not stalled: raise RuntimeError("the gripper did not meet its top stop (motor turned %d degrees)" % (c0 - c1))
    json.dump(dict(boot=bs.boot_id(), C_stop=c1), open(bs.GRIP_REF_FILE, "w")); rig.C.drive(c1 + bs.C_CLEAR, timeout=4); rig.C.coast(); return c0 - c1

def supply_volts():
    """Voltage at the Build HAT's power input, or None. Logged at every press: motor power is set as a share of this voltage."""
    try:
        from buildhat.devices import Device
        from concurrent.futures import Future
        ftr = Future(); Device._instance.vinftr.append(ftr); Device._instance.write(b"vin\r"); return float(ftr.result(timeout=2))
    except Exception: return None

LAST_PRESS = {}                      # what the last press measured, for press_history.jsonl

def press(rig, cal=None):
    """Press the handle down. Start: gripper up, fingers folded back. Ends in the watching position."""
    import boardscan as bs
    from motion import fast_move
    LAST_PRESS.clear(); f = bs.finger_pos(rig)[0]
    if abs(f - bs.D_WIDE) > 40: raise RuntimeError("fingers are not folded back (at %d)" % f)
    to_corner(rig, cal)
    v = supply_volts()
    if v is not None: log("  motor supply %.2f V" % v)
    log("  carriage at %d before the press (end stop by the calibration: %s)" % (rig.B.pos(), cal and cal.get("B_stop")))
    try: LAST_PRESS.update(B=round(rig.B.pos()), B_stop=cal and cal.get("B_stop"), C=round(rig.C.pos()), edge_x=edge_col(rig.cam.grab(settle=0.0)), volts=v)
    except Exception: pass
    if PRESS_RIGHT_MM:
        b0 = rig.B.pos(); fast_move(rig.B, b0 + PRESS_RIGHT_MM * 7.0, cap=0.5, vmax=150, tol=4); rig.B.coast(); time.sleep(0.3)
    c0 = rig.C.pos(); rig.C.cap = 0.3; p, stalled, peak = rig.C.drive(c0 + PAWN_DEPTH, timeout=10); rig.C.coast(); time.sleep(0.3); first = rig.C.pos() - c0
    if first < PAWN_DEPTH - 40:                               # the handle did not give way to the gentle push (seen 2026-12-11: stopped at 313 and 329 of 400): once more, firmly
        rig.C.cap = 0.55; p, stalled, peak = rig.C.drive(c0 + PAWN_DEPTH, timeout=6); rig.C.coast(); log("  the gentle push stopped at %d of %d: pushed firmly, now at %d" % (first, PAWN_DEPTH, rig.C.pos() - c0))
    time.sleep(0.4); down = rig.C.pos() - c0
    b0 = rig.B.pos(); pos, ok, secs, top = fast_move(rig.B, b0 + SHIFT_MM * 7.0, cap=0.5, vmax=150, tol=4); rig.B.coast(); time.sleep(0.3); moved = rig.B.pos() - b0
    if moved < SHIFT_MM * 7.0 - 15:                           # held back while the gripper still bears on the handle (2026-12-11 21:14: 29 and 60 of 105 degrees): once more with more power
        first_shift = moved; pos, ok, secs, top = fast_move(rig.B, b0 + SHIFT_MM * 7.0, cap=0.7, vmax=150, tol=4); rig.B.coast(); time.sleep(0.3); moved = rig.B.pos() - b0
        log("  the carriage stopped %d of %d degrees clear of the handle: pushed on with more power, now %d (top speed %d deg/s, %.1f s)" % (first_shift, SHIFT_MM * 7.0, moved, top, secs))
    rose = lift(rig); to_corner(rig, cal)                         # back to the end on the h-file side: the watching position
    log("pressed: gripper down %d, carriage right %d, gripper up %d (motor degrees)" % (down, moved, rose))
    LAST_PRESS.update(gentle=round(first), down=round(down), shift=round(moved), up=round(rose))
    if moved < SHIFT_MM * 7.0 - 15: log("  WARNING: the carriage moved only %d of %d degrees clear of the handle before the gripper went up; whether the press worked is decided by the camera" % (moved, SHIFT_MM * 7.0))
    return dict(down=round(down), shift=round(moved), up=round(rose))

def wait_for_turn(cam, limit=None, period=1.0, need=2, resettle=None):
    """Look once a second. Returns "up" as soon as the handle is seen up in `need` pictures in a row; None when the time limit runs out.
    resettle: called when the handle reads neither up nor down for five looks in a row in a lit picture (and once a minute while that
    lasts): the bridge may stand a few millimetres off, which shifts the handle in the picture. Seen 2026-12-12: after a press in the
    dark the bridge could not be set by camera, and next day the handle, down, read "unclear" until the bridge was set again."""
    t0 = time.time(); run = 0; last = None; n = 0; unclear = 0
    while limit is None or time.time() - t0 < limit:
        t = time.time(); frame = cam.grab(settle=0.0); state, red, row, dark = classify(frame); n += 1
        if state != last or n % 30 == 0: log("handle %s (red %d, row %s, plate %.2f)" % (state, red, row, dark))
        last = state; run = run + 1 if state == "up" else 0
        if run >= need: return "up"
        unclear = unclear + 1 if state == "unclear" else 0
        if resettle and unclear % 60 == 5: resettle(frame)
        time.sleep(max(0.0, period - (time.time() - t)))
    return None

def home(rig):
    """Arm to the watching position, from wherever it stands. Gripper up first (to its top stop when the top is not known yet), fingers
    folded back. Then, in this order, as far as needed:
      1. look: if the camera already shows the handle corner (the robot rests there), nothing moves;
      2. with a calibration from this power-up: go there by its numbers and look again;
      3. find the board by camera (boardscan.calibrate, which never runs against an end) and go by the new numbers.
    The bridge is never pushed against the back end of its rail. Returns what the camera makes of the handle ("up", "down", "unclear")."""
    import boardscan as bs, csicam
    from motion import fast_move
    ref = None
    try: ref = json.load(open(bs.GRIP_REF_FILE)); ref = ref if ref.get("boot") == bs.boot_id() else None
    except Exception: pass
    if ref is None: lift(rig)
    bs.clear_view(rig)
    def look():
        rig.cam.set_zoom(1.0); frame, w, d = rig.cam.grab_stable(thr=2.0); cv2.imwrite(os.path.join(HERE, "frames", "lever_home.jpg"), frame); return classify(frame)
    res = look()
    if res[0] in ("up", "down"): log("home: already at the handle"); return res
    cal = bs.load_cal()
    if cal:
        to_corner(rig, cal); res = look()
        if res[0] in ("up", "down"): return res
        log("home: the stored calibration does not lead to the handle (%s): finding the board again" % (res,))
    rig.cam.set_zoom(csicam.ZOOM); frame, fit = rig.see()
    if not bs.board_seen(fit):                                # not over the board (for example a little short of the handle corner): toward the middle of the board, which is always a safe direction from the back left
        for ax, d in ((rig.A, 450.0), (rig.B, 450.0)): p0 = ax.pos(); fast_move(ax, p0 + d, cap=0.7, vmax=400); ax.coast(); time.sleep(0.2)
    cal = bs.calibrate(rig); to_corner(rig, cal); return look()

def cli(argv, rig=None):
    """The command line: classify FILE... | state | corner [name] | home | press | wait [seconds] [stay] | turn [seconds].
    With a Rig handed in (robot_worker.py) that one is used and left open. Returns the exit code:
    0 done (home: handle read as up or down; wait: handle up), 2 press not confirmed, 4 wait: time limit reached, 5 home: handle not readable, 1 error."""
    cmd = argv[0] if argv else "state"; code = 0; own = rig is None
    if cmd == "classify":
        for f in argv[1:]: print(f, classify(cv2.imread(f)))
        return 0
    import boardscan as bs, csicam
    try:
        if cmd == "state" and own:                               # camera only, nothing else is started
            cam = csicam.Cam(zoom=1.0); frame, w, d = cam.grab_stable(thr=2.0); cam.close(); cv2.imwrite(os.path.join(HERE, "frames", "lever_state.jpg"), frame); print(json.dumps(classify(frame)), flush=True); return 0
        if own: rig = bs.Rig()
        if cmd == "state":
            rig.cam.set_zoom(1.0); frame, w, d = rig.cam.grab_stable(thr=2.0); print(json.dumps(classify(frame)), flush=True)
        elif cmd == "home":
            res = home(rig); log("home: handle %s (red %d, row %s, plate %.2f)" % res); print(json.dumps(res), flush=True); code = 0 if res[0] in ("up", "down") else 5
        elif cmd == "corner":                                    # gantry to the watching position (gripper must be up), one picture
            cal = bs.load_cal(); bs.clear_view(rig); print("corner at", to_corner(rig, cal), "calibration", cal and (cal["A_back"], cal["B_left"]), flush=True); rig.cam.set_zoom(1.0); frame, w, d = rig.cam.grab_stable(thr=2.0)
            cv2.imwrite(os.path.join(HERE, "frames", (argv[1] if len(argv) > 1 else "lever_corner") + ".jpg"), frame); print(json.dumps(classify(frame)), flush=True)
        else:
            limit = float(argv[1]) if len(argv) > 1 else None
            rig.cam.set_zoom(1.0); rig.cam.low_light(True)
            if cmd in ("press", "turn"):
                cal = bs.load_cal(); bs.clear_view(rig); rig.cam.set_zoom(1.0); to_corner(rig, cal)
                first = rig.cam.grab(); before = classify(first); fb = os.path.join(HERE, "frames", "lever_before_press.jpg")
                if os.path.exists(fb): os.replace(fb, fb.replace(".jpg", "_prev.jpg"))       # the two last "before" pictures are kept: a first press and its repeat can be compared
                cv2.imwrite(fb, first); log("before pressing: handle %s (red %d, row %s, plate %.2f)" % before); hist = dict(when=time.strftime("%Y-%m-%d %H:%M:%S"), before=before[0], right_mm=PRESS_RIGHT_MM, edge_x_arrival=edge_col(first), after=None)
                try: press(rig, cal)
                finally:
                    hist.update(LAST_PRESS)
                    try: frame, w, d = rig.cam.grab_stable(thr=2.0); after = classify(frame); hist["after"] = after[0]; hist["edge_x_after"] = edge_col(frame)
                    except Exception: pass
                    try: open(os.path.join(HERE, "press_history.jsonl"), "a").write(json.dumps(hist) + "\n")       # one line per press: a first press that did not take can be compared with the repeat that did
                    except Exception: pass
                cv2.imwrite(os.path.join(HERE, "frames", "lever_after_press.jpg"), frame); log("after pressing: handle %s (red %d, row %s, plate %.2f)" % after)
                if after[0] == "dark": log("too dark to see whether the handle went down: taking it as pressed")
                elif after[0] != "down": log("PRESS NOT CONFIRMED: the handle does not show as down"); code = 2
            if cmd in ("wait", "turn") and code == 0:
                wcal = bs.load_cal()
                def resettle(frame):
                    row = strip_row(frame)
                    if wcal and row is not None and abs(row - WATCH_ROW) > 8:
                        log("  the view stands %+d rows off: setting the bridge again by camera" % (row - WATCH_ROW)); settle(rig, base=wcal["A_back"] + WATCH_A); rig.cam.set_zoom(1.0)
                got = wait_for_turn(rig.cam, limit, resettle=resettle); log("ROBOT'S TURN: the handle is up" if got else "time limit reached, the handle is still not up"); code = 0 if got else 4
                cal = bs.load_cal()
                if got and cal and "stay" not in argv:           # to the first stop of the scan that follows (03, the one next to the handle). Bridge first: away from the raised handle. (Until 2026-12-12 the gantry went to the far back corner here, and the scan then came all the way back.)
                    a3, b3 = cal["stops"]["03"]; rig.cam.low_light(False); rig.cam.set_zoom(csicam.ZOOM); rig.goto("A", a3); rig.goto("B", b3)
    except Exception:
        import traceback; traceback.print_exc(); code = 1
        if rig is not None:
            for m in (rig.A, rig.B, rig.C):
                try: m.coast()
                except Exception: pass
    finally:
        if own and rig is not None: rig.close()
    return code

if __name__ == "__main__": os._exit(cli(sys.argv[1:]))
