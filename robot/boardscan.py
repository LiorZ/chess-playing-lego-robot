#!/usr/bin/env python3
"""boardscan.py - sweep the gantry camera over the whole chessboard and report what is on every square.

    from boardscan import scan_board
    result = scan_board()
    result["squares"][row][col]     ->  "empty", "white" or "black"
    result["text"]                  ->  the same as 8 lines of text ('.', 'w', 'b')

Board frame (the robot's own, as the camera sees it):
    row 0 = the front edge of the board (far from the basket) ... row 7 = the edge next to the basket
    col 0 = the side where motor B has its end stop           ... col 7 = the other side
    The picture scan_last.jpg is drawn the same way: row 0 on top, col 0 on the left.

How it works: the camera sees about 4.3 x 2.4 squares, so the board is covered in 8 stops (2 across, 4 along),
4 x 2 whole squares per stop. At every stop the lines between the squares are found in the picture, so the squares
are cut out exactly even if the gantry stopped a little off or the camera is not perfectly square to the board.
Each square is then compared with a picture of the same square taken on the empty board (python3 boardscan.py reference).

Command line:   python3 boardscan.py calibrate | reference | where
                python3 boardscan.py scan [end=lever] [only=03,13,...] [fresh]
                    end=lever   finish at the stop next to the turn handle (the sweep then runs 13 ... 03)
                    only=...    look at these stops only; the other squares come back as None ("?" in the text)
                    fresh       do not use the stored calibration: find the board again first
"""
import os, sys, json, time, math
import numpy as np, cv2
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import grid
from grid import XC, YC

P = grid.P_NOM                         # one square in the picture, px (nominal: it is 290 to 310 depending on where the camera is)
PXDEG = {"A": 1.31, "B": 1.33}         # how far the picture moves per motor degree. +A: picture content moves down. +B: content moves left.
TOL = 28.0                             # px: a stop is good enough when the middle grid crossing is this close to its planned place
TRUST = 45.0                           # px: a stored calibration is believed when the first picture shows the grid this close to where it puts it
N = 64                                 # every square is stored as an N x N picture
FINGER = (1280, 720)                   # the open gripper finger showed in the USB webcam's picture right of / below (985, 525), which was never compared. The ribbon camera does not see the raised, wide-open fingers at all: nothing is left out
B_STOP_EDGE_X = (100, 900)             # where the left edge of the board shows in the picture (px) when motor B is on its end stop
B_STOP_TO_LEFT = 338.0                 # motor B degrees from its end stop to the left camera stop (measured 2026-12-11 with the camera turned round: the carriage meets its end 338 to 339 degrees left of the left camera stop; it was 400 with the camera the other way round, and 242 before that)
STEP_SEEK = 150.0                      # motor A degrees per step when looking for the back edge (deliberately not a whole square)
Y_MID = 330.0                          # since 2026-12-11 (tilted camera): the two rows of a stop lie either side of the picture row straight below the lens (about 260), not either side of the middle of the picture, so that pieces lean little. (300 at first: the upper row then began 4 px below the top of the picture, a stop 25 px off cut it, and the cut edge made the empty square d7 read as occupied. 330 leaves 34 px)
TY = {3: Y_MID, 2: Y_MID, 1: Y_MID, 0: Y_MID + 15}       # planned height of the middle crossing per row block: the two end blocks show a bit more of what is beyond the board
CAL_FILE = os.path.join(HERE, "scan_cal.json"); REF_FILE = os.path.join(HERE, "scan_ref.npz"); GRIP_REF_FILE = os.path.join(HERE, "gripper_ref.json")
FINGER_FILE = os.path.join(HERE, "fingers.json")
D_WIDE = -175.0                        # fingers swung wide open, out of the camera's view. Only ever used with the gripper fully raised
D_IN_VIEW = 300.0                      # from about here on (closing) the fingers show in the picture
C_CLEAR = 10.0                         # the raised gripper parks this many motor degrees below its top stop: as high as it goes without pressing on the stop (lower, it catches the king)
LAST_JSON = os.path.join(HERE, "scan_last.json"); LAST_JPG = os.path.join(HERE, "scan_last.jpg"); FRAME_DIR = os.path.join(HERE, "frames")
ORDER = [(0, 3), (0, 2), (0, 1), (0, 0), (1, 0), (1, 1), (1, 2), (1, 3)]      # (column block, row block) in sweep order; row block 3 = next to the basket
THR = dict(gl=0.35, lap=0.70, dark=0.06, bright=0.15)      # decision thresholds, see classify_square. lap was 0.45 until 2026-12-11: the empty square e2, in the shadows of the pieces around it, then scored 0.46 and read as occupied. Empty squares otherwise stay below 0.2; a light piece on a light square (the case this figure decides) scores 1.2 or more

class ScanError(RuntimeError): pass

def wrap(v, period=P): return ((v + period / 2.0) % period) - period / 2.0
def boot_id():
    """a number that stays the same from power-up to power-down. (Until 2026-12-11 this was the kernel's boot time, but the Pi has no
    clock of its own: that time jumps by some seconds when the network sets the clock after start-up.)"""
    try: return int(open("/proc/sys/kernel/random/boot_id").read().strip().replace("-", "")[:12], 16)
    except Exception: pass
    try:
        for line in open("/proc/stat"):
            if line.startswith("btime"): return int(line.split()[1])
    except Exception: pass
    return 0
def log(*a): print(time.strftime("%H:%M:%S"), *a, flush=True)

# ----------------------------------------------------------------------------------------------------- the machine
class Rig:
    """The four motors and the camera."""
    def __init__(self):
        from motion import Axis
        from csicam import Cam
        _glitch_proof_buildhat()
        for attempt in range(4):                              # now and then the Build HAT does not answer a program that starts right after another one has ended ("HAT not found", seen 2026-12-05): wait and ask again
            try: self.A = Axis("A", cap=0.6, vmax=200); break
            except Exception as e:
                if "HAT not found" not in str(e) or attempt == 3: raise
                log("  the Build HAT did not answer, trying again"); time.sleep(2.5)
        self.B = Axis("B", cap=0.5, vmax=200)                 # these caps are for the gentle moves only
        self.C = Axis("C", cap=0.6, vmax=150); self.D = Axis("D", cap=0.3, vmax=150)
        self.cam = Cam(); self.limits = {}
    def reset(self):
        """Back to what a freshly started program has: the long-running worker (robot_worker.py) keeps one Rig for all steps, and a
        step must not inherit the limits, motor power caps or camera mode of the step before it."""
        import csicam
        self.limits = {}; self.gentle = False; self.__dict__.pop("c_top", None)
        for ax, cap, vmax in ((self.A, 0.6, 200), (self.B, 0.5, 200), (self.C, 0.6, 150), (self.D, 0.3, 150)): ax.cap = cap; ax.vmax = vmax; ax.runaway = False
        self.cam.set_zoom(csicam.ZOOM); self.cam.low_light(False)
    def close(self):
        for ax in (self.A, self.B, self.C, self.D):
            try: ax.coast()
            except Exception: pass
        try: self.cam.close()
        except Exception: pass
    def goto(self, name, target):
        """Quick move of A or B to an encoder value, refused outside the calibrated working range."""
        from motion import fast_move
        ax = getattr(self, name); lim = self.limits.get(name)
        if lim and not (lim[0] <= target <= lim[1]): raise ScanError("refusing to move %s to %.0f: outside the board range %s" % (name, target, [round(v) for v in lim]))
        if abs(ax.pos() - target) <= 12: return ax.pos()
        cap, vmax = (0.7, 300) if getattr(self, "gentle", False) else (0.9, 700)      # gentle: slower, softer moves while a piece is in the gripper
        start = ax.pos(); pos, ok, secs, top = fast_move(ax, target, cap=cap, vmax=vmax)
        if not ok and abs(pos - start) < 8:                   # did not get going at all (a sticky spot in the drive; fast_move gives up after 0.3 s without movement): one more try
            log("  motor %s did not start moving at %.0f, trying once more" % (name, pos)); time.sleep(0.3); pos, ok, secs, top = fast_move(ax, target, cap=cap, vmax=vmax)
        if not ok and abs(pos - target) > 25:                 # (stopping a few millimetres short is left to the slow final approach, or is close enough)
            ax.coast(); raise ScanError("motor %s did not reach %.0f (stopped at %.0f): something is blocking it" % (name, target, pos))
        return pos
    def see(self, prior=False):
        """One steady picture and the board grid in it. prior=True: expect the grid about where a planned stop puts it (this keeps the
        edges of pieces from being taken for grid lines). If the grid is not found one way, the other way is tried on the same picture."""
        for attempt in range(3):                              # a picture taken while the gantry still shakes can be unreadable: look again
            frame, waited, diff = self.cam.grab_stable(thr=2.0)
            fit = grid.find_board(frame, prior=prior)
            if not board_seen(fit):
                alt = grid.find_board(frame, prior=False if prior else True)
                if board_seen(alt): fit = alt
            if board_seen(fit): break
            time.sleep(0.5)
        return frame, fit
    def prepare_gripper(self):
        """Gripper up, so it cannot touch a piece while the gantry moves. The top stop is only touched once per power-up, to learn where
        it is; after that the gripper parks C_CLEAR degrees below it. (Pressing against the top stop pushes on the camera mount and
        shifts the picture by up to a quarter of a square, differently every time.) The fingers (motor D) are left as they are."""
        ref = None
        try:
            ref = json.load(open(GRIP_REF_FILE)); ref = ref if ref.get("boot") == boot_id() else None
        except Exception: pass
        self.C.cap = 0.6
        if ref is None:
            p, stalled, peak = self.C.drive(self.C.pos() - 700, timeout=8)
            if not stalled: raise ScanError("the gripper did not find its top stop")
            ref = dict(boot=boot_id(), C_stop=self.C.pos()); json.dump(ref, open(GRIP_REF_FILE, "w"))
        self.c_top = ref["C_stop"] + C_CLEAR
        if abs(self.C.pos() - self.c_top) > 6: self.C.drive(self.c_top, timeout=8)
        self.C.coast()

def _glitch_proof_buildhat():
    """The Build HAT library's listening thread dies on a single corrupted line from the HAT (seen on this robot: '\x00-108'), after which
    motor positions freeze and the program hangs. Make it skip such a line and keep listening. Must run before the first motor is created."""
    import buildhat.serinterface as si
    if getattr(si.BuildHAT, "_glitch_proof", False): return
    orig = si.BuildHAT.loop
    def loop(self, *args):                                  # args: (cond, uselist, q, ...) - after a bad line, carry on in normal (not start-up) mode
        while self.running:
            try: return orig(self, *args)
            except (ValueError, IndexError): args = (args[0], False) + tuple(args[2:])
    orig_cb = si.BuildHAT.callbackloop
    def callbackloop(self, *args):                          # the same for the thread that hands motor data to the library
        while self.running:
            try: return orig_cb(self, *args)
            except (ValueError, IndexError, TypeError): continue
    si.BuildHAT.callbackloop = callbackloop
    si.BuildHAT.loop = loop; si.BuildHAT._glitch_proof = True

def finger_pos(rig):
    """Where the fingers are (motor D), on a scale that survives a restart of the Pi: the motor counts from 0 at every power-up, so the
    last known position is kept in a file and counting carries on from there (the finger drive does not turn by itself)."""
    try: st = json.load(open(FINGER_FILE))
    except Exception: st = dict(boot=boot_id(), zero=0.0, last=None)
    if st.get("boot") != boot_id(): st = dict(boot=boot_id(), zero=float(st.get("last") or 0.0), last=st.get("last"))
    return rig.D.pos() + st["zero"], st

def move_fingers(rig, target, cap=0.4, timeout=14):
    """Drive the fingers to a position on the finger_pos scale, gently (stops when they meet resistance). Returns where they stopped."""
    p, st = finger_pos(rig); rig.D.cap = cap; rig.D.vmax = 500
    rig.D.drive(target - st["zero"], timeout=timeout); rig.D.coast()
    p = rig.D.pos() + st["zero"]; st["last"] = p; json.dump(st, open(FINGER_FILE, "w")); return p

def clear_view(rig):
    """The camera needs the fingers out of its picture. They are swung wide open only with the gripper fully raised, above the pieces."""
    rig.prepare_gripper()
    if finger_pos(rig)[0] > D_IN_VIEW:
        p = move_fingers(rig, D_WIDE, cap=0.45)
        if p > D_IN_VIEW: raise ScanError("the gripper fingers did not open out of the camera's view (at %d)" % p)

def board_seen(fit): return bool(fit["refined"]) and fit["rms"] is not None and fit["rms"] <= 4.0      # the grid lines themselves were found and fit a chessboard

def rows_seen(frame, fit, gray=None):
    """per row of squares m in view: dict(vis, board). board is True on the chessboard and False beside it (see grid.row_check)"""
    return grid.rows_check(frame, fit["H"], gray)

def is_plate(frame, fit, m, gray=None):
    """the strip just below row line m is the grey plate around the board (not squares, not pieces)"""
    return bool(grid.plate_strip(frame, fit["H"], m, gray)[0])

def row_on_board(frame, fit, rows, m, gray=None):
    """Row m must be chessboard. The pattern test (grid.row_check) can fail on a real row when black pieces stand on its white squares:
    seen 2026-12-11 at stop 12 after ...a6, where the pawn on a6 and the knight on c6 left one of its three places readable. Such a row
    still counts as board when it is clearly not the plate (see grid.row_grey)."""
    q = rows.get(m)
    if not q: return False
    if q["board"]: return True
    g = grid.row_grey(frame, fit["H"], m, gray)
    if g is not None and q["vis"] >= 0.5 and g[0] <= 0.60: q["covered"] = True; return True
    return False

def row_past_board(frame, fit, rows, m, gray=None):
    """Row m must NOT be chessboard (it lies beyond the first or the last row). A thin visible strip of plate has passed the pattern test
    by chance (2026-12-11 17:06, stop 13); plate that is nearly all mid-grey is plate whatever the pattern test says."""
    q = rows.get(m)
    if not q or not q["board"]: return True
    g = grid.row_grey(frame, fit["H"], m, gray)
    if g is not None and g[0] >= 0.85: q["board"] = False; return True
    return False

def left_margin(gray, fit):
    """How plate-like the strip of picture left of the board's left edge is (the edge = the column line two squares left of the middle
    crossing, at a stop on the h-file side): share of mid-grey pixels, or None when less than 12 px of it are in view. The plate
    scores 0.69 to 0.93 at the four h-file stops (0.69 at stop 03, in the corner by the turn handle); with the grid a whole square off, squares and
    pieces show there instead: 0.25 to 0.49 (measured on the pictures of one scan, 2026-12-12). Below 0.45 counts as "not the plate"."""
    h, w = gray.shape; white = float(np.percentile(gray, 95)); vals = []
    for v in np.linspace(-0.9, 0.9, 40):
        x, y = grid.to_img(fit["H"], -2, v); x1 = int(x) - 6
        if 2 <= y < h - 2 and x1 >= 14: vals.append(gray[int(y), 2:x1])
    if len(vals) < 20: return None
    vals = np.concatenate(vals); return round(float(((vals > 0.22 * white) & (vals < 0.80 * white)).mean()), 2)

def rows_text(rows): return " ".join("%d:%s(%.1f)" % (m, "board" if r["board"] else "covered" if r.get("covered") else "off", r["vis"]) for m, r in sorted(rows.items()))

# ----------------------------------------------------------------------------------------------------- calibration
def load_cal():
    try: cal = json.load(open(CAL_FILE))
    except Exception: return None
    return cal if cal.get("boot") == boot_id() else None

def save_cal(cal): json.dump(cal, open(CAL_FILE, "w"), indent=1)

def set_limits(rig, cal):
    rig.limits = {"A": (cal["A_back"] - 55, cal["A_back"] + 6 * 225 + 100), "B": (cal["B_stop"] - 30, cal["B_left"] + 4 * 225 + 90)}

def calibrate(rig):
    """Find where the board is in motor degrees. Needs the camera to start somewhere over the board.
    B: run gently onto its end stop. A: step toward the basket, checking the picture after every step, until the grey plate behind
    the board comes into view. The camera never goes further back than that, and never forward beyond the front row."""
    from motion import fast_move
    log("calibrating"); rig.limits = {}
    prev = load_cal()
    if prev:                                                   # the board was already found since power-up: start looking at its back left corner, where it was
        fast_move(rig.B, prev["B_left"] - 150, cap=0.9, vmax=700); fast_move(rig.A, prev["A_back"] + 680, cap=0.9, vmax=700)       # (beside the middle rows, which are mostly empty. Until 2026-12-11 this was beside the back rank, where the h-file pieces hide the board pattern: the edge was not found three times in one game)
    frame, fit = rig.see()
    if not board_seen(fit): raise ScanError("the camera does not see the board. Move the gantry by hand so the camera is over the board, then try again")
    def left_edge(frame, fit):
        """x of the board's left edge in the picture and how far (motor B degrees) the left camera stop is from here: a column of
        board squares with the plain grey plate to its left. None when that is not in view."""
        if not board_seen(fit): return None
        ks = [k for k in (-2, -1, 0, 1) if grid.col_check(frame, fit["H"], k)]
        if not ks or grid.col_check(frame, fit["H"], ks[0] - 1) is not False: return None
        if not grid.plate_col(frame, fit["H"], ks[0])[0]: return None          # a column full of pieces does not show the board pattern either: beside the real edge lies the grey plate
        return grid.to_img(fit["H"], ks[0], 0)[0], (grid.to_img(fit["H"], ks[0] + 2, 0)[0] - XC) / PXDEG["B"]
    found = None; blocked = False                              # B: toward the end-stop side until the board's left edge is in the picture. The end stop
    for step in range(9):                                      # itself is not used any more: the carriage drive has stiff spots that stall a gentle run long before it
        found = left_edge(frame, fit)
        if found: break
        pos, ok, secs, top = fast_move(rig.B, rig.B.pos() - 280, cap=0.9, vmax=700); frame, fit = rig.see()
        if not ok:
            rig.B.coast()
            if blocked: raise ScanError("motor B is blocked on the way to its end-stop side (at %.0f) and the board's left edge is not in view" % pos)
            blocked = True
    if not found: raise ScanError("did not find the left edge of the board")
    edge, to_left = found; log("board's left edge at x = %.0f with B at %d: the left camera stop is %.0f deg from here" % (edge, rig.B.pos(), to_left))
    fast_move(rig.B, rig.B.pos() + to_left - 150, cap=0.9, vmax=700); frame, fit = rig.see(); again = left_edge(frame, fit)      # look again from nearer: the edge must be where the first look said
    if not again or abs(again[1] - 150) > 45: raise ScanError("the board's left edge is not where the first look put it (%s): calibration not trusted" % (again and round(again[1])))
    fast_move(rig.B, rig.B.pos() + again[1], cap=0.9, vmax=700)
    frame, fit = rig.see()
    if not board_seen(fit): raise ScanError("no board in view at the left stop")
    ex = fit["centre"][0] - XC
    if abs(ex) > TOL: fast_move(rig.B, rig.B.pos() + ex / PXDEG["B"], cap=0.9, vmax=700); frame, fit = rig.see(); ex = fit["centre"][0] - XC
    b_left = rig.B.pos() + ex / PXDEG["B"]; log("B left stop at %.0f (grid off by %.0f px)" % (b_left, ex))
    y_edge = None; blocked = False                             # A: toward the basket until the plate shows below the board
    for step in range(16):
        rows = rows_seen(frame, fit); board = [m for m, r in rows.items() if r["board"]]; off = [m for m, r in rows.items() if not r["board"] and r["vis"] >= 0.3]
        log("  A %5.0f  rows %s" % (rig.A.pos(), rows_text(rows)))
        if not board: raise ScanError("the camera is not over the board: move the bridge by hand toward the middle of the board")
        below = [m for m in off if m > max(board) and is_plate(frame, fit, m)]             # no board pattern AND plain grey: really the plate
        if below: y_edge = grid.to_img(fit["H"], 0, min(below))[1]; break
        a0 = rig.A.pos(); y0 = fit["centre"][1]
        near = any(not r["board"] and m > max(board) for m, r in rows.items())          # something that is not board already shows below it: the edge is close, small steps (the bridge travel ends just behind it)
        pos, ok, secs, top = fast_move(rig.A, a0 - (50.0 if near else STEP_SEEK), cap=0.9, vmax=700)
        if not ok:                                             # the bridge is at the end of its travel: the back edge may already be in view from here
            rig.A.coast()
            if blocked or abs(pos - a0) < 20: raise ScanError("motor A is blocked on the way to the basket side (at %.0f)" % pos)
            blocked = True; log("  A stopped at %.0f, short of the step: the end of the bridge travel. Looking from here" % pos)
        frame, fit = rig.see()
        if not board_seen(fit): raise ScanError("lost sight of the board while moving toward the basket")
        moved = wrap(fit["centre"][1] - y0 - (pos - a0) * PXDEG["A"], fit["Ploc"])
        if abs(moved) > 70: raise ScanError("the picture did not follow motor A (off by %.0f px): the bridge may be slipping" % moved)
    if y_edge is None: raise ScanError("did not find the back edge of the board")
    # put the back edge one square below the planned middle crossing of the back stop
    fast_move(rig.A, rig.A.pos() + (TY[3] + fit["Ploc"] - y_edge) / PXDEG["A"], cap=0.9, vmax=700)
    frame, fit = rig.see(); ey = fit["centre"][1] - TY[3]
    if abs(ey) > 100: raise ScanError("back edge ended up %.0f px from where it should be" % ey)
    if abs(ey) > TOL: fast_move(rig.A, rig.A.pos() - ey / PXDEG["A"], cap=0.9, vmax=700); frame, fit = rig.see(); ey = fit["centre"][1] - TY[3]
    rows = rows_seen(frame, fit)
    if not (rows.get(0, {}).get("board") or rows.get(-1, {}).get("board")) or rows.get(1, {}).get("board") or not is_plate(frame, fit, 1): raise ScanError("back edge check failed: " + rows_text(rows))      # one of the two back rows must show the board pattern (a fallen piece can hide it in the other), then the plate
    a_back = rig.A.pos() - ey / PXDEG["A"]; log("A back stop at %.0f (grid off by %.0f px)" % (a_back, ey))
    b_stop = round(b_left - B_STOP_TO_LEFT)                    # where the end stop is, by its measured distance from the left camera stop
    cal = dict(boot=boot_id(), when=time.strftime("%Y-%m-%d %H:%M:%S"), B_stop=b_stop, B_left=round(b_left, 1), A_back=round(a_back, 1), stops={})
    for g, r in ORDER: cal["stops"]["%d%d" % (g, r)] = [round(a_back + ((3 - r) * 2 * P + TY[r] - TY[3]) / PXDEG["A"], 1), round(b_left + g * 4 * P / PXDEG["B"], 1)]
    cal["park"] = [rig.A.pos(), rig.B.pos()]
    save_cal(cal); set_limits(rig, cal); return cal

CROSS = 300.0                          # motor A degrees in front of the back stop: from this line forward the gripper is clear of the basket and of what stands in it
def cross_to(rig, cal, a, b):
    """Go to (a, b) without carrying the gripper sideways over the basket. The basket stands behind the board between the two
    back stops, and captured pieces stand up in it higher than the raised gripper passes (and one lay beside it): on 2026-12-11
    and again on 2026-12-12 the carriage was stopped dead there on its way along the back of the board. So when the carriage
    has to travel sideways and the bridge stands further back than the line CROSS, the bridge comes forward to that line first,
    then the carriage travels, then the bridge goes to where it is wanted. Near the turn handle (left of the basket) and for a
    carriage that hardly moves, nothing changes."""
    if abs(rig.B.pos() - b) > 60 and rig.A.pos() < cal["A_back"] + CROSS - 20 and max(rig.B.pos(), b) > cal["B_left"] + 150:
        rig.goto("A", cal["A_back"] + CROSS)
    rig.goto("B", b); rig.goto("A", a)

def where(rig, cal):
    """Does the picture agree with where the motors say the camera is? Returns (ok, dx, dy) in px."""
    frame, fit = rig.see(prior=(XC, TY[3]))
    if not board_seen(fit): return False, None, None
    px = wrap(fit["centre"][0] - (XC - (rig.B.pos() - cal["B_left"]) * PXDEG["B"]), fit["Ploc"]); py = wrap(fit["centre"][1] - (TY[3] + (rig.A.pos() - cal["A_back"]) * PXDEG["A"]), fit["Ploc"])
    rows = rows_seen(frame, fit)                              # parked next to the basket: two board rows, then the plate
    edge_ok = bool(rows.get(-1, {}).get("board") or rows.get(0, {}).get("board")) and not rows.get(1, {}).get("board") and bool(is_plate(frame, fit, 1))
    return (abs(px) < 45 and abs(py) < 45 and edge_ok), round(px), round(py)

# ----------------------------------------------------------------------------------------------------- squares
RING = np.zeros((N, N), bool); RING[4:10, 4:-4] = True; RING[-10:-4, 4:-4] = True; RING[4:-4, 4:10] = True; RING[4:-4, -10:-4] = True
INNER = np.zeros((N, N), bool); INNER[7:-7, 7:-7] = True
WHITE_PARITY = [0]          # (row + col) % 2 of the white squares

def _detail(p, m):
    """how much fine structure a square picture has: 90th percentile of the gradient of log-brightness (works in the dark), mean Laplacian"""
    a = cv2.GaussianBlur(p, (3, 3), 0); lg = np.log(a + 0.04)
    gl = np.hypot(cv2.Sobel(lg, cv2.CV_32F, 1, 0), cv2.Sobel(lg, cv2.CV_32F, 0, 1))
    return a, float(np.percentile(gl[m], 90)), float(np.abs(cv2.Laplacian(a, cv2.CV_32F))[m].mean()) * 100

def classify_square(now, ref, ok, white_square):
    """now, ref: the square as it is / as it was when empty, both scaled so that a white square is about 1.0.
    Occupied = the square has clearly more fine structure (edges, highlights) than when it was empty. Plain brightness is not used for
    this, because pieces throw soft shadows on the squares next to them. Colour of the piece: on a white square a black piece shows as
    a patch of very dark pixels; on a black square a white piece shows as a patch of bright ones."""
    m = cv2.erode(ok.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool) & INNER      # 4 px in from wherever the camera picture ends: the cut edge itself is not "fine structure"
    if m.sum() < 400: return "empty", dict(gl=0, lap=0, dark=0, bright=0, note="hardly visible")
    a, gl_now, lap_now = _detail(now, m); _, gl_ref, lap_ref = _detail(ref, m)
    gl = gl_now - gl_ref; lap = lap_now - lap_ref; v = a[m]; dark = float((v < 0.15).mean()); bright = float((v > 0.35).mean())
    if gl > THR["gl"] or lap > THR["lap"]:
        if white_square: state = "black" if dark > THR["dark"] else "white"
        else: state = "white" if bright > THR["bright"] else "black"
    else: state = "empty"
    return state, dict(gl=round(gl, 2), lap=round(lap, 2), dark=round(dark, 2), bright=round(bright, 2))

def read_stop(frame, fit, g, r, ref, gray=None):
    """Cut the 8 squares of one stop out of the picture. Returns [(row, col, picture scaled to white = 1, usable mask)] and the white level."""
    gray = grid.gray_of(frame) if gray is None else gray; raw = []
    for cj in range(2):
        for ci in range(4):
            patch, ok = grid.cut_cell(gray, fit["H"], ci - 2, cj - 1, N, FINGER); raw.append((2 * r + cj, 4 * g + ci, patch, ok))
    ratios = []                                             # brightness of this picture: the rims of the white squares, which a piece does not cover
    for row, col, patch, ok in raw:
        if (row + col) % 2 != WHITE_PARITY[0]: continue
        mk = RING & ok
        if mk.sum() < 100: continue
        if ref is None: ratios.append(float(np.median(patch[mk])))
        else: ratios.append(float(np.median(patch[mk])) / max(float(np.median(ref[row, col][mk])), 0.2))
    white = float(np.median(ratios)) if ratios else 200.0
    return [(row, col, patch / max(white, 1.0), ok) for row, col, patch, ok in raw], white

def find_white_parity(frame, fit, g, r):
    cells = grid.look_at_cells(frame, fit["H"], N, FINGER); votes = [0.0, 0.0]
    for cj in range(2):
        for ci in range(4):
            c = cells.get((ci - 2, cj - 1))
            if c: votes[(2 * r + cj + 4 * g + ci) % 2] += c["mean"] - 110
    return 0 if votes[0] > votes[1] else 1

# ----------------------------------------------------------------------------------------------------- the sweep
def load_ref():
    try: z = np.load(REF_FILE); return z["ref"], z["mask"], int(z["parity"])
    except Exception: return None

class FirstStop(ScanError):
    """the first picture of a sweep does not show what the stored calibration says it should: the board has to be found again"""

def sweep_order(rig, cal, end=None):
    """The stops in the order they are visited: ORDER (03 ... 13) or the same backwards. end="lever": finish at stop 03, next to the
    turn handle, for a scan that is followed by a press. Otherwise start at whichever end is nearer to where the gantry stands
    (after the human's turn it comes from the handle, so that is 03)."""
    if end == "lever": return ORDER[::-1]
    def far(key): a, b = cal["stops"][key]; return abs(rig.A.pos() - a) + abs(rig.B.pos() - b)
    return list(ORDER) if far("03") <= far("13") else ORDER[::-1]

def sweep(rig, cal, ref, keep_frames=True, order=None, only=None, verified=True):
    """Visit the stops (all 8, or those named in `only`) in the given order. Returns (pictures[8][8], masks[8][8], stop log, warnings).
    verified=False: the calibration comes from a file and nothing has checked it since the gantry last moved. The first picture then
    decides: the grid must show within TRUST px of where the calibration puts it, with the board and the plate where they belong.
    If not, FirstStop is raised before anything is read. (Until 2026-12-12 a separate look at the parking place did this, and a
    gantry that was not parked there meant finding the board again, 18 s.)"""
    patches = np.zeros((8, 8, N, N), np.float32); masks = np.zeros((8, 8, N, N), bool); stops = []; warnings = []; first = True
    for g, r in (order or ORDER):
        key = "%d%d" % (g, r); a_t, b_t = cal["stops"][key]; t0 = time.time(); check = first and not verified
        if only and key not in only: continue
        rig.goto("B", b_t); rig.goto("A", a_t)
        for attempt in range(3):
            frame, fit = rig.see(prior=(XC, TY[r]))
            if not board_seen(fit): frame, fit = rig.see()                      # further off than expected: look again without assumptions
            if not board_seen(fit): raise (FirstStop if check else ScanError)("no board in view at stop %s" % key)
            ex = fit["centre"][0] - XC; ey = fit["centre"][1] - TY[r]
            if check and attempt == 0 and (abs(ex) > TRUST or abs(ey) > TRUST): raise FirstStop("at stop %s the grid shows %.0f, %.0f px from where the stored calibration puts it" % (key, ex, ey))
            if (abs(ex) <= TOL and abs(ey) <= TOL) or attempt == 2: break
            if abs(ex) > TOL: rig.goto("B", rig.B.pos() + ex / PXDEG["B"])
            if abs(ey) > TOL: rig.goto("A", rig.A.pos() - ey / PXDEG["A"])
        if abs(ex) > TOL + 12 or abs(ey) > TOL + 12: warnings.append("stop %s: grid still %.0f, %.0f px off after corrections" % (key, ex, ey))
        cal["stops"][key] = [round(rig.A.pos() - 0.7 * ey / PXDEG["A"], 1), round(rig.B.pos() + 0.7 * ex / PXDEG["B"], 1)]     # land closer next time
        if first: WHITE_PARITY[0] = ref[2] if ref else find_white_parity(frame, fit, g, r)
        gray = grid.gray_of(frame)                           # made once, used by all the checks and by the cutting-out below
        rows = rows_seen(frame, fit, gray)                   # the two rows must be board; at the two ends of the board the strip beyond them must not be
        if not row_on_board(frame, fit, rows, -1, gray) or not row_on_board(frame, fit, rows, 0, gray) or (r == 3 and (not row_past_board(frame, fit, rows, 1, gray) or not is_plate(frame, fit, 1, gray))) or (r == 0 and not row_past_board(frame, fit, rows, -2, gray)):
            cv2.imwrite(os.path.join(FRAME_DIR, "scan_abort_%s.jpg" % key), frame)
            raise (FirstStop if check else ScanError)("stop %s: the board is not where it should be in the picture (%s). Stopped here; nothing further was moved" % (key, rows_text(rows)))
        if check and g == 0:                                 # sideways the grid fixes the position only to within a whole square: at the h-file stops the grey plate beside the board must show left of the fourth column line
            side = left_margin(gray, fit)
            if side is not None and side < 0.45: raise FirstStop("stop %s: left of the board's edge the picture shows squares, not the plate (%.2f plate-grey): the carriage is not where the calibration says" % (key, side))
        first = False
        squares, white = read_stop(frame, fit, g, r, ref[0] if ref else None, gray)
        for row, col, patch, ok in squares: patches[row, col] = patch; masks[row, col] = ok
        if keep_frames: cv2.imwrite(os.path.join(FRAME_DIR, "scan_%s.jpg" % key), frame, [cv2.IMWRITE_JPEG_QUALITY, 88])
        stops.append(dict(stop=key, g=g, r=r, A=rig.A.pos(), B=rig.B.pos(), off_px=[round(ex, 1), round(ey, 1)], tilt=fit["theta"], square_px=round(fit["Ploc"], 1), fit_rms=fit["rms"], white=round(white, 1), tries=attempt + 1, secs=round(time.time() - t0, 2)))
        log("  stop %s  A %5d  B %5d  off %5.1f %5.1f px  square %.0f px  fit %.1f px  %d look(s)  %.1fs" % (key, rig.A.pos(), rig.B.pos(), ex, ey, fit["Ploc"], fit["rms"], attempt + 1, time.time() - t0))
    cal["park"] = [rig.A.pos(), rig.B.pos()]; save_cal(cal)
    return patches, masks, stops, warnings

def ready(rig):
    """Make sure the motor positions can be trusted and the gripper is out of the way. Returns the calibration.
    The stored calibration is only used when it is from this power-up and the picture at the parking place (the back stop where the
    last sweep ended) shows what it should: grid in place, two board rows, then the plate. Otherwise the board is found again, step
    by step and by camera (calibrate). Used before a move; a scan checks the calibration on its own first picture (scan_board)."""
    cal = load_cal(); clear_view(rig)
    if cal:
        park = cal.get("park"); ok, dx, dy = False, None, None
        if park is not None:
            if abs(rig.A.pos() - park[0]) > 30 or abs(rig.B.pos() - park[1]) > 30:      # somewhere else (a move that ended early, a step that was stopped): go to the parking place by the stored numbers and let the picture there decide. (Until 2026-12-12 this alone meant finding the board again.)
                set_limits(rig, cal); log("gantry is not where the last run left it: going there to check the stored calibration"); cross_to(rig, cal, park[0], park[1])
            ok, dx, dy = where(rig, cal)
        if ok: set_limits(rig, cal)
        else: log("stored calibration not trusted (%s): finding the board again" % ("no parking place on record" if park is None else "picture off by %s, %s px or back edge not seen" % (dx, dy))); cal = None
    return cal or calibrate(rig)

def save_reference(rig=None):
    """Sweep the EMPTY board and keep the pictures of all 64 squares as the reference for later scans."""
    own = rig is None; rig = rig or Rig()
    try:
        cal = ready(rig); patches, masks, stops, warnings = sweep(rig, cal, None)
        np.savez_compressed(REF_FILE, ref=patches, mask=masks, parity=WHITE_PARITY[0])
        draw(patches, None, None, LAST_JPG); log("reference saved", "warnings: %s" % warnings if warnings else "")
        return dict(ok=not warnings, warnings=warnings, stops=stops)
    finally:
        if own: rig.close()

def scan_board(rig=None, end=None, only=None, fresh=False):
    """Sweep of the board. Returns a dict: squares (8 x 8 of "empty" / "white" / "black"), text, details, stops, warnings, seconds.
    end, only: see sweep_order and sweep; with `only`, the squares of the stops that were not visited are None ("?" in the text).
    fresh: find the board again first. Otherwise the stored calibration of this power-up is used, and the first picture of the sweep
    checks it; if that picture disagrees, the board is found again and the whole board is swept."""
    own = rig is None; rig = rig or Rig(); t0 = time.time()
    try:
        ref = load_ref()
        if ref is None: raise ScanError("no empty-board reference yet: clear the board and run  python3 boardscan.py reference")
        clear_view(rig); cal = None if fresh else load_cal(); verified = cal is None
        if cal is None: cal = calibrate(rig)
        else:
            set_limits(rig, cal)
            if rig.A.pos() < cal["A_back"] - 60: rig.goto("A", cal["A_back"])      # standing at the turn handle, behind the board: the bridge comes forward first, away from the raised handle, before the carriage moves
        try: patches, masks, stops, warnings = sweep(rig, cal, ref, order=sweep_order(rig, cal, end), only=only, verified=verified)
        except FirstStop as e:
            log("stored calibration not trusted (%s): finding the board again" % e); cal = calibrate(rig)
            patches, masks, stops, warnings = sweep(rig, cal, ref, order=sweep_order(rig, cal, end))
        seen = {(2 * st["r"] + j, 4 * st["g"] + i) for st in stops for j in range(2) for i in range(4)}
        squares = [[None] * 8 for _ in range(8)]; details = [[None] * 8 for _ in range(8)]
        for row in range(8):
            for col in range(8):
                if (row, col) in seen: squares[row][col], details[row][col] = classify_square(patches[row, col], ref[0][row, col], masks[row, col] & ref[1][row, col], (row + col) % 2 == ref[2])
        text = ["".join({"empty": ".", "white": "w", "black": "b", None: "?"}[s] for s in rw) for rw in squares]
        result = dict(ok=not warnings, squares=squares, text=text, details=details, stops=stops, warnings=warnings, seconds=round(time.time() - t0, 1), when=time.strftime("%Y-%m-%d %H:%M:%S"))
        json.dump(result, open(LAST_JSON, "w")); draw(patches, squares, details, LAST_JPG)
        return result
    finally:
        if own: rig.close()

def draw(patches, squares, details, path):
    """one picture of the whole board made of the 64 squares as scanned, with the verdict written on every square"""
    k = 96; img = np.zeros((8 * k, 8 * k, 3), np.uint8)
    for row in range(8):
        for col in range(8):
            t = cv2.resize(np.clip(patches[row, col] * 215, 0, 255).astype(np.uint8), (k, k), interpolation=cv2.INTER_LINEAR); t = cv2.cvtColor(t, cv2.COLOR_GRAY2BGR)
            if squares is not None and squares[row][col] is not None:
                s = squares[row][col]; d = details[row][col]
                if s != "empty": cv2.rectangle(t, (2, 2), (k - 3, k - 3), (0, 200, 255) if s == "white" else (255, 80, 0), 3); cv2.putText(t, s[0].upper(), (8, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 255), 2)
                cv2.putText(t, "%.2f %.2f" % (d["gl"], d["lap"]), (6, k - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 0, 255), 1)
            img[row * k:(row + 1) * k, col * k:(col + 1) * k] = t
    cv2.imwrite(path, img, [cv2.IMWRITE_JPEG_QUALITY, 90])

def cli(argv, rig=None):
    """The command line. With a Rig handed in (robot_worker.py) that one is used and left open. Returns the exit code."""
    cmd = argv[0] if argv else "scan"; code = 0; own = rig is None
    try:
        if own: rig = Rig()
        if cmd == "calibrate":
            clear_view(rig); cal = calibrate(rig); print(json.dumps(cal), flush=True)
        elif cmd == "where":
            cal = load_cal(); print("calibration:", cal and {k: cal[k] for k in ("when", "B_stop", "B_left", "A_back")}, "| A %d B %d" % (rig.A.pos(), rig.B.pos()), "| picture agrees:", where(rig, cal) if cal else None, flush=True)
        elif cmd == "reference":
            print(json.dumps(save_reference(rig)), flush=True)
        else:
            opt = dict(a.split("=", 1) for a in argv[1:] if "=" in a)
            res = scan_board(rig, end=opt.get("end"), only=set(opt["only"].split(",")) if opt.get("only") else None, fresh="fresh" in argv[1:])
            print("\n".join("  row %d  %s" % (i, " ".join(t)) for i, t in enumerate(res["text"]))); print("        (col 0 on the left)   %.1f s   warnings: %s" % (res["seconds"], res["warnings"] or "none"), flush=True)
    except ScanError as e:
        print("SCAN ERROR:", e, flush=True); code = 2
    except BaseException:
        import traceback; traceback.print_exc(); sys.stderr.flush(); code = 1
    finally:
        if own and rig is not None: rig.close()             # motors are always released, whatever happened
    return code

if __name__ == "__main__": os._exit(cli(sys.argv[1:]))
