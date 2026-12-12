#!/usr/bin/env python3
"""mover.py - pick a piece up from one square and put it down on another.

    from mover import move_piece
    move_piece((3, 2), (3, 4))          # (row, col) -> (row, col), same board frame as boardscan (row 0 = front, col 0 = motor B's end stop)

Command line:   python3 mover.py R1 C1 R2 C2 [pawn|rook|...]

How it works: the camera is brought over the square (from the scan calibration), the grid in the picture tells how far off the square
centre really is, and the gantry then moves on by the fixed distance between the camera axis and the grip point (GRIP_DA, GRIP_DB,
measured by gripping a pawn and then finding it with the camera). The gripper goes down until just above the board, closes gently until
it meets resistance, and goes back to the top before the gantry moves again.
"""
import os, sys, json, time
import numpy as np, cv2
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import grid, boardscan as bs
from boardscan import ScanError, log, PXDEG, TY, XC, YC

GRIP_DA, GRIP_DB = 65.0, 98.0        # motor degrees from "the spot shows in the MIDDLE of the picture" to "gripper over that spot". Measured 2026-12-11 for the turned, tilted camera with the shifted view (csicam.VIEW_SHIFT), from a picture of the closed fingertips just above the board (gripfind.py): their midpoint shows at (443, 515), which is (458, 495) at board level seen from the point straight below the lens (NADIR) if the fingertips are 12 mm above the board. Front to back that gave 103, and a pawn carried e2 - e4 - e2 then landed 5.3 and 5.6 mm toward the front of the square centre both times: 38 less. Sideways the old tuning is kept (the gripper is aimed 38 degrees toward the end-stop side of the fingertip midpoint, as tuned on the queen on 2026-12-05). Before the camera was turned: motor degrees from "camera straight over a spot" to "gripper over that spot": the grip point is about 19 mm toward the basket and 5 mm to the end-stop side of the lens axis. Measured 2026-12-04 for the ribbon camera, from a picture of the closed fingertips just above the board (it was 89, 31 with the USB webcam). GRIP_DB was then set from where put-down pieces land centred: 2. (With 16 for picking and a put-down trim of -14, a finger came down on the rim of the queen's crown: the gripper stood 2 mm to the queen's side of where it puts pieces down centred)
C_DOWN = 400.0                       # degrees below the parked (raised) position for gripping: fingers about 3 mm clear of the board (lower, they rub on it and the finger motor stalls)
D_APPROACH = 1140.0                  # fingers open just enough to come down around a piece: the gap is about one square (32 mm). Also the release opening
GRIP_PUSH, GRIP_HOLD = 0.6, 0.20     # once the piece is held: squeeze at this power for this many seconds, then stop (more = firmer grip)
HOLD_SHIFT = 135.0                   # motor A degrees (0.6 square) the camera steps toward the basket to look at a square past a held piece
HELD_ZONE_Y = 400                    # below this picture row a piece held in the raised gripper covers the board
RELEASE_OPEN = 350.0                 # motor degrees the fingers open from the holding position to let a piece go (about 20 mm more gap; with 150 the pawn was pulled over)
D_CLOSE_MAX = 1500.0                 # never close further than this; a pawn is held at about 1300
# Every kind of piece has its own grip. c_down: how far the gripper comes down from its raised position (smaller = grips higher on
# the piece; 400 is about 14 mm above the board, 6 degrees is about 1 mm). approach: finger opening for coming down around the piece.
# push, hold: the squeeze once the piece is held (power, seconds). release: degrees the fingers open from the first-hold position.
# deeper (optional): motor A degrees the gripper goes further over the piece, so it sits deeper between the fingers (7 degrees = 1 mm).
TALL_PICK = 30.0                     # every piece but the pawn is gripped this many motor degrees (5.4 mm) further forward than the pawn-tuned camera-to-gripper distance gives. Since that distance was re-tuned on pawn landings (2026-12-11, GRIP_DA 103 -> 65) the fingers closed on the knight, the bishop and the queen almost at their tips (they ran on to within 20 degrees of their empty-closed position), and the queen slipped out when picked up on d8. Knight put-down: on 2026-12-11 knights landed about 3 to 4 mm too far forward (seen by the user, and measured on g1 - e4 - g1 before this deeper grip existed). The deeper grip should take up part of that; the knight put-down trim went from -5 to -13 for the rest (an estimate, to be checked on the next knight move). (38 at first, the whole of the re-tuning: but that deep the fingers only meet the queen when they are almost closed, at 1450 of 1500, and one pick-up on d5 was then taken for "closed on nothing". 20 since 14:30.)
PIECES = {
    "pawn": dict(c_down=400.0, approach=1140.0, push=0.6, hold=0.20, release=350.0, deeper=62.0, place_trim=(-17.0, 0.0)),   # deeper: the rubber last link, not the hard tip, holds the piece (6 mm further over it). place_trim: motor A, B degrees added when putting down, so it lands centred (it landed 4 mm forward, 1.5 mm right without)      # tuned on the white pawn, 2026-11-21      # place_trim A -17 since 2026-12-05: in 12 measured trips (depthtest.py) the pawn landed 2.4 mm forward on average with -5
    "rook": dict(c_down=385.0, approach=1140.0, push=0.7, hold=0.25, release=350.0, deeper=62.0, place_trim=(-5.0, 0.0),
                 front_row=dict(c_down=355.0)),   # on the first rank: 5 mm above its normal grip, over the pawn behind it (at the king height, 265, the fingers slid off its top)      # a little higher than the pawn, firmer squeeze (0.6 for 0.2 s was borderline)
    "bishop": dict(c_down=400.0, approach=1140.0, push=0.7, hold=0.25, release=350.0, deeper=62.0, place_trim=(-5.0, 0.0),
                   ),   # low on its wide body, at the pawn's grip height (the lowest the fingers go without rubbing on the board). It was 325 with the USB webcam's shallower grip; on 2026-12-05, at 295, the fingertips met in front of its thin upper body and it was not lifted
       # about 1 cm higher than the rook
    "queen": dict(c_down=265.0, approach=1140.0, push=0.8, hold=0.30, release=350.0, deeper=62.0, place_trim=(-5.0, 0.0), pick_trim=(0.0, -21.0)),   # pick_trim: motor A, B degrees added when picking up. 3 mm toward the king's side, asked for by eye on 2026-12-05 (a finger kept coming down on that edge of her crown)
        # about 1 cm higher than the bishop (1 cm lower was tried and was worse), firm squeeze
    "knight": dict(c_down=370.0, approach=1140.0, push=0.8, hold=0.30, release=350.0, deeper=87.0, place_trim=(-13.0, 0.0),
                   front_row=dict(deeper=62.0)),   # body height. The knight needs to sit deeper between the fingers than the other pieces (at the fingertips it twists out): 87 = 12 mm behind the tips, with a 0.8 squeeze, is what took both white knights off the first rank and back (there the first-rank extra of 25 is added to the 62). With 62 and a 0.9 squeeze the black g8 knight slipped out (2026-12-05)
    "king": dict(c_down=265.0, approach=1090.0, push=0.8, hold=0.30, release=350.0, deeper=62.0, place_trim=(-5.0, 0.0)),      # as the queen, but the fingers come down a little wider open (1090, not 1140: about 2.5 mm more on each side): on 2026-12-11 they bumped into both sides of the king on e8 on their way down
}
FRONT_PICK_DEEPER = 25.0             # motor A degrees (3.5 mm) further over a piece that is picked from the first rank: there the rooks ended up 3 to 4 mm nearer the fingertips than mid-board (seen in where they then landed, 2026-12-04). Cause not known
TALL_BEHIND_DEEPER = 46.0            # motor A degrees (6.5 mm) further toward the front when the gripper comes down over a square with a piece on the square behind it (toward the basket): the gripper's body hangs over that square. Found by eye on 2026-12-05 with black's pawns: with 3 mm it still caught on the king, the bishop and the knight behind them, so it is the same for every piece behind
TALL_BEHIND_KQ = 0.0                 # (was: a further shift for the tallest pieces only; now included above for all)
TALL_BEHIND_KQ_COLS = ()
TALL_BEHIND_ROW = 6                  # for now this is simply black's pawn row, with black's pieces behind it. Once the playing program knows the position, it should be: any square with a tall piece on the square behind it
SHORT_DEG = 15.0                     # when the bridge stops more than this many motor degrees (2 mm) before the camera is over a piece, the piece is taken as seen from the front (see piece_offset)
NADIR = (627.0, 264.0)               # the picture point straight below the lens (nadir.py, 2026-12-11). The turned camera is tilted about 11 degrees toward the basket, so this is NOT the middle of the picture (640, 360). A piece standing at this point is seen from straight above; anywhere else its top leans away from this point
RELOOK_PX = 12.0                     # a piece seen further than this (about 1.3 mm) from the point straight below the lens gets a second look from straight above
FRONT_RELEASE_TO = 965.0             # release opening on the first rank: about 5 mm narrower than elsewhere, so the fingertips stay clear of the neighbours' rims (at 930 one caught under the h1 rook and the gripper could not rise)
RELEASE_TO = 930.0                   # finger position for letting a piece go: a fixed opening, the one that released cleanly in the trials. (Counting back from the first-hold position made the release too narrow whenever that position was read late.)
HIGH_C_DOWN = 265.0                  # grip height that clears a pawn standing under the fingers (the king and queen height: measured clean)
MIN_ROW, MAX_ROW, MIN_COL, MAX_COL = 0, 7, 0, 7      # squares the gripper may go to (see reach()). The two edge columns became reachable on 2026-12-04, when the carriage travel was lengthened
A_REACH = (-230.0, 1760.0)           # motor A degrees from the calibrated back stop (where the camera sees the back edge of the board at its planned place) to the two ends the bridge may go to. Measured 2026-12-11 (turned, tilted camera, shifted view): the bridge meets its back end at about -239; the front figure is the range tested with the old camera (A_back + 1750 then) in the new terms
B_REACH = 1655.0                     # motor B degrees from its end stop to the furthest point the carriage may go (it meets a solid stop at 1661, measured 2026-12-04; the gripper is over the last column at about 1650)

def cam_over(cal, row, col):
    """motor positions that put the camera straight over the centre of a square, from the scan stops"""
    g = 0 if col < 4 else 1; P = 290.0
    ys = [2 * r + 1 + (YC - TY[r]) / P for r in range(4)]; As = [cal["stops"]["%d%d" % (g, r)][0] for r in range(4)]
    y = row + 0.5; i = int(np.clip(np.searchsorted(ys, y) - 1, 0, 2)); a = As[i] + (y - ys[i]) * (As[i + 1] - As[i]) / (ys[i + 1] - ys[i])
    r = int(np.clip(row // 2, 0, 3)); b0 = cal["stops"]["0%d" % r][1]; b1 = cal["stops"]["1%d" % r][1]
    return a, b0 + (col + 0.5 - 2.0) * (b1 - b0) / 4.0

def fingers_out(rig, col):
    """swing the raised, empty fingers wide open (out of the camera's picture). At the two ends of the carriage travel they cannot swing
    (they hit the end of the bridge), so the carriage first moves a good square inboard."""
    if col in (MIN_COL, MAX_COL): rig.goto("B", rig.B.pos() + (300.0 if col == MIN_COL else -300.0))
    bs.clear_view(rig)

def view_of(rig, cal, row, col, back=0.0):
    """Where the camera stops to look at a square from straight above. Returns (a0, b0, a, b, at): the motor positions that would put the
    square centre in the MIDDLE of the picture (the gripper distances GRIP_DA, GRIP_DB count from there); the positions the camera
    goes to, which put the square straight below the lens (kept inside the travel, and `back` motor degrees toward the basket when a
    held piece is in the way); and the picture point where the square centre then shows."""
    a0, b0 = cam_over(cal, row, col); a_n = a0 + (NADIR[1] - YC) / PXDEG["A"]; b_n = b0 - (NADIR[0] - XC) / PXDEG["B"]
    a = cam_a(rig, a_n - back); b = cam_b(rig, b_n)
    return a0, b0, a, b, (NADIR[0] - (b - b_n) * PXDEG["B"], NADIR[1] + (a - a_n) * PXDEG["A"])

def reach(cal):
    """the motor range the gripper may use: inside the travel that the scan and the gripper tests have already covered"""
    return {"A": (cal["A_back"] + A_REACH[0], cal["A_back"] + A_REACH[1]), "B": (cal["B_stop"] + 8, cal["B_stop"] + B_REACH)}

def goto_precise(rig, name, target):
    """quick move, then a slow final approach to within 3 motor degrees (about half a millimetre)"""
    rig.goto(name, target); ax = getattr(rig, name)
    if abs(ax.pos() - target) > 3: ax.drive(target, tol=3, timeout=3); ax.coast()
    return ax.pos()

def cam_a(rig, a):
    """the same along the board: the bridge travel ends before the camera is straight over the row next to the basket"""
    lim = rig.limits.get("A"); return float(np.clip(a, lim[0] + 3, lim[1])) if lim else a

def cam_b(rig, b):
    """the camera cannot always get straight over an edge column (the lens sits a little inboard of the gripper): as near as the carriage goes"""
    lim = rig.limits.get("B"); return float(np.clip(b, lim[0], lim[1])) if lim else b

def grip_b(rig, b):
    """the last column is right at the end of the carriage travel: a target a few millimetres beyond it becomes the end of the travel"""
    lim = rig.limits.get("B")
    if lim and not (lim[0] <= b <= lim[1]) and min(abs(b - lim[0]), abs(b - lim[1])) <= 30:
        c = float(np.clip(b, lim[0], lim[1])); log("  gripper target %.0f is %.0f deg (%.1f mm) beyond the carriage travel: going to its end" % (b, abs(b - c), abs(b - c) / 7.0)); return c
    return b

def centre_error(frame, fit, at=None):
    """how far (px) the centre of the square under the picture point `at` (default: the picture centre) is from the picture centre"""
    x0, y0 = at if at is not None else (XC, YC)
    G = np.linalg.inv(fit["H"]); q = G @ np.array([x0, y0, 1.0]); u, v = q[0] / q[2], q[1] / q[2]
    x, y = grid.to_img(fit["H"], np.floor(u) + 0.5, np.floor(v) + 0.5); return x - XC, y - YC

def square_patch(frame, fit, keep_out=None, at=None):
    """the square under the picture centre (or under the picture point `at`) as an N x N picture scaled so that white = 1, and its usable-pixel mask"""
    gray = cv2.GaussianBlur(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (0, 0), 1.8).astype(np.float32)
    x0, y0 = at if at is not None else (XC, YC)
    G = np.linalg.inv(fit["H"]); q = G @ np.array([x0, y0, 1.0]); k0, m0 = int(np.floor(q[0] / q[2])), int(np.floor(q[1] / q[2]))
    patch, ok = grid.cut_cell(gray, fit["H"], k0, m0, bs.N, keep_out); return patch / max(float(np.percentile(gray, 95)), 1.0), ok

def piece_blob(frame, fit, ref, row, col, at=None, keep_out=None):
    """The piece itself on the square under the picture point `at`, as far as it can be told from the square: the light wooden pieces by
    their colour (on any square), a dark piece on a white square, a light piece on a black one. A dark piece on a black square is not seen.
    Returns (its area as a fraction of the square, x, y of its middle in the N x N square picture, its box (left, top, width, height)),
    or (0, None, None, None)."""
    patch, ok = square_patch(frame, fit, keep_out, at); white_sq = (row + col) % 2 == ref[2]; x0, y0 = at if at is not None else (XC, YC)
    hsv = cv2.cvtColor(cv2.GaussianBlur(frame, (0, 0), 1.8), cv2.COLOR_BGR2HSV)
    G = np.linalg.inv(fit["H"]); q = G @ np.array([x0, y0, 1.0]); k0, m0 = int(np.floor(q[0] / q[2])), int(np.floor(q[1] / q[2]))
    sat, _ = grid.cut_cell(hsv[:, :, 1].astype(np.float32), fit["H"], k0, m0, bs.N, None); val, _ = grid.cut_cell(hsv[:, :, 2].astype(np.float32), fit["H"], k0, m0, bs.N, None)
    wood = (sat > 60) & (val > 90)
    mask = ((((patch < 0.2) if white_sq else (patch > 0.4)) | wood) & ok).astype(np.uint8); mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, lab, st, cen = cv2.connectedComponentsWithStats(mask)
    if n < 2: return 0.0, None, None, None
    i = 1 + int(np.argmax(st[1:, 4])); return st[i, 4] / float(bs.N * bs.N), float(cen[i][0]), float(cen[i][1]), tuple(int(v) for v in st[i, :4])

def piece_offset(frame, fit, ref, row, col, at=None, from_front=False):
    """Where the piece stands relative to the centre of its square, px (right, toward the basket), seen from straight above.
    (0, 0) = aim at the centre, when the piece cannot be told from its square.
    from_front: the camera stands in front of the piece, not over it (the row next to the basket is out of its reach). The piece then
    leans away in the picture, a tall one by several millimetres, and the middle of what is seen is not where it stands. Its foot does
    not lean: the edge nearest the camera is the front edge of the foot, and the foot is as deep as the piece is wide. So front to back
    the piece stands half its width behind that edge."""
    area, cx, cy, box = piece_blob(frame, fit, ref, row, col, at)
    if not (0.03 <= area <= 0.6): return 0.0, 0.0
    if from_front: cy = box[1] - 0.5 + box[2] / 2.0
    s = fit["Ploc"] / bs.N; lim = 0.4 * fit["Ploc"]
    return float(np.clip((cx - (bs.N - 1) / 2.0) * s, -lim, lim)), float(np.clip((cy - (bs.N - 1) / 2.0) * s, -lim, lim))

def over_square(rig, cal, row, col, ref=None, a_first=False, info=None):
    """Bring the camera over the square, read the grid, and return the motor positions that put the GRIPPER over the square centre.
    With ref (the empty-board reference) the gripper is aimed at the piece itself where it can be seen, not at the square centre."""
    if not (MIN_ROW <= row <= MAX_ROW and MIN_COL <= col <= MAX_COL): raise ScanError("square (%d, %d) is outside the area the gripper is allowed to use so far" % (row, col))
    a, b, ac, bc, at = view_of(rig, cal, row, col)             # the square is looked at from straight above: `at` is where its centre shows in the picture then
    a_want = a + (NADIR[1] - YC) / PXDEG["A"]
    if a_first: rig.goto("A", ac); rig.goto("B", bc)          # carrying a piece: first along the column (over one pawn at most), then sideways
    else: rig.goto("B", bc); rig.goto("A", ac)
    frame, fit = rig.see(prior=False)
    if not bs.board_seen(fit):                                # pieces and the gripper can hide too much of the grid: go by the planned position
        log("  over (%d, %d): grid not readable here, using the planned position" % (row, col)); return rig.A.pos() + (a - ac) + GRIP_DA, rig.B.pos() + (b - bc) + GRIP_DB
    ex, ey = centre_error(frame, fit, at)
    if abs(ex - (at[0] - XC)) > 110 or abs(ey - (at[1] - YC)) > 110: raise ScanError("camera is %.0f, %.0f px from the centre of square (%d, %d): position not trusted" % (ex - (at[0] - XC), ey - (at[1] - YC), row, col))
    short = ac - a_want > SHORT_DEG                           # the camera cannot get over this row (next to the basket) and sees the piece from the front (the king on e8 then seemed to stand 5 mm further back than it did, was gripped at the fingertips and fell over on d5)
    px, py = piece_offset(frame, fit, ref, row, col, at) if ref is not None else (0.0, 0.0)
    if short: py = 0.0                                        # front to back, go by the square centre there. (piece_offset has a from_front way of placing the piece by the front edge of its foot, but it is NOT checked yet: the one test, on a king standing across two squares, could not show whether it is right)
    if info is not None and ref is not None: info["blob"] = piece_blob(frame, fit, ref, row, col, at)[0]
    a_c = rig.A.pos() - (ey + py) / PXDEG["A"]; b_c = rig.B.pos() + (ex + px) / PXDEG["B"]
    log("  over (%d, %d): camera off by %.0f, %.0f px%s" % (row, col, ex, ey, "; piece stands %.0f, %.0f px off centre" % (px, py) if (px or py) else ""))
    nx, ny = NADIR[0] - XC, NADIR[1] - YC
    if (px or py) and np.hypot(ex + px - nx, ey + py - ny) > RELOOK_PX:
        # A piece that is not straight under the lens is seen from the side, and a tall one then seems to stand further out than it
        # does (its top leans away from the middle of the picture; the queen was missed by 3 mm this way). So: put the camera straight
        # over where the piece seems to be and look once more. From straight above, the middle of the piece is where it stands.
        a1, b1 = rig.A.pos(), rig.B.pos(); la = rig.limits.get("A"); a2w = a_c + ny / PXDEG["A"]; a2 = float(np.clip(a2w, la[0], la[1])) if la else a2w; b2 = cam_b(rig, b_c - nx / PXDEG["B"])      # the piece itself straight below the lens
        rig.goto("B", b2); rig.goto("A", a2); frame, fit = rig.see(prior=False)
        if bs.board_seen(fit):
            at2 = (XC + ex - (rig.B.pos() - b1) * PXDEG["B"], YC + ey + (rig.A.pos() - a1) * PXDEG["A"])      # where the square centre shows now
            ex2, ey2 = centre_error(frame, fit, at2); px2, py2 = piece_offset(frame, fit, ref, row, col, at2)
            if a2 - a2w > SHORT_DEG: py2 = 0.0
            if (px2 or py2) and abs(ex2 - (at2[0] - XC)) < 110 and abs(ey2 - (at2[1] - YC)) < 110:
                a_n = rig.A.pos() - (ey2 + py2) / PXDEG["A"]; b_n = rig.B.pos() + (ex2 + px2) / PXDEG["B"]
                log("  second look from straight above: aim moved %+.1f mm sideways, %+.1f mm front to back" % ((b_n - b_c) / 7.0, (a_n - a_c) / 7.0))
                if info is not None: info["relook"] = [round(b_n - b_c, 1), round(a_n - a_c, 1)]
                a_c, b_c = a_n, b_n
    return a_c + GRIP_DA, b_c + GRIP_DB

def square_state(rig, cal, ref, row, col, holding=False, info=None):
    """Look down at one square and say what is on it: "empty", "white", "black" (None if the grid cannot be seen).
    holding=True: a piece is in the raised gripper. It and the fingers fill the lower middle of the picture, so the camera is put a
    little toward the basket, which brings the square into the clear upper part of the picture."""
    a, b, ac, bc, at = view_of(rig, cal, row, col, HOLD_SHIFT if holding else 0.0); rig.goto("B", bc); rig.goto("A", ac)      # from straight above, so that no neighbour leans into the square
    frame, fit = rig.see(prior=False)
    if not bs.board_seen(fit) and not holding:               # next to the basket the view from straight above shows little of the board (c8 could not be read after ...Be6, 2026-12-11): look again with the square in the middle of the picture
        a_n = a + (NADIR[1] - YC) / PXDEG["A"]; ac = cam_a(rig, a); rig.goto("A", ac); at = (at[0], NADIR[1] + (ac - a_n) * PXDEG["A"]); frame, fit = rig.see(prior=False)
    if not bs.board_seen(fit): return None
    keep = (-1, HELD_ZONE_Y) if holding else None; patch, ok = square_patch(frame, fit, keep, at)
    if info is not None: info["blob"] = piece_blob(frame, fit, ref, row, col, at, keep)[0]
    return bs.classify_square(patch, ref[0][row, col], ok & ref[1][row, col], (row + col) % 2 == ref[2])[0]

class Hand:
    """the gripper: up / down (motor C) and open / close (motor D). Near the board the fingers never open wider than D_APPROACH, so they
    cannot sweep into the neighbouring pieces."""
    def __init__(self, rig, p=None):
        self.rig = rig; self.p = dict(PIECES["pawn"], **(p or {})); rig.prepare_gripper(); self.top = rig.c_top
    def up(self, free=False):
        """free=True: the fingers hold nothing (a piece was just put down). If the gripper then catches on its way up, a fingertip is
        under the rim of a neighbouring piece (seen 2026-12-04 on g1, between the rook and the bishop): go back down, bring the
        fingertips in beside the piece that was just put down, and go up again."""
        self.rig.C.cap = 0.6; p, stalled, peak = self.rig.C.drive(self.top, timeout=8); self.rig.C.coast()
        if free and abs(p - self.top) > 25:
            log("  gripper caught on its way up (at %d): back down, fingertips in, up again" % p)
            self.rig.C.cap = 0.3; self.rig.C.drive(p + 60, timeout=4); self.rig.C.coast()
            f = bs.finger_pos(self.rig)[0]; t = getattr(self, "last_touch", None); bs.move_fingers(self.rig, min(f + 290, t - 40) if t else f + 290, cap=0.4)
            self.rig.C.cap = 0.6; p, stalled, peak = self.rig.C.drive(self.top, timeout=8); self.rig.C.coast()
        if abs(p - self.top) > 25: raise ScanError("gripper did not come back up (at %d, top is %d)" % (p, self.top))
    def down(self):
        self.rig.C.cap = 0.3; p, stalled, peak = self.rig.C.drive(self.top + self.p["c_down"], timeout=10); self.rig.C.coast(); return p - self.top
    def approach(self):
        """fingers to the just-wide-enough opening (used raised before going down, and down at the board to let go of a piece)"""
        p = bs.move_fingers(self.rig, self.p["approach"], cap=0.45)
        if abs(p - self.p["approach"]) > 40: raise ScanError("fingers did not reach the approach opening (at %d)" % p)
    def release(self, grip):
        """let go of a piece: open only a little, RELEASE_OPEN motor degrees from where the fingers held it"""
        target = min(self.p["approach"], self.p.get("release_to", RELEASE_TO)); p = bs.move_fingers(self.rig, target, cap=0.45); time.sleep(0.3)
        if p > grip - 80: raise ScanError("fingers did not open to let the piece go (at %d, held at %d)" % (p, grip))
    def close(self):
        """Close on a piece with as little force as possible: run the fingers in at steady low power and stop the moment they slow
        down, which is when they touch the piece. (Squeezing until the motor stalls pops a round pawn out of the grip.)
        Returns (position where they stopped, "contact" or "nothing", position where they first held the piece). "nothing" means they closed
        all the way without meeting a piece. The release opening is counted from the first-hold position, so a firmer squeeze (which
        carries the fingers further in) does not make the release any narrower."""
        rig = self.rig; p, st = bs.finger_pos(rig); zero = st["zero"]; mot = rig.D.m
        t0 = last_t = time.time(); last_p = mot.get_position(); top = 0.0; slow = 0; how = "nothing"; touch = None
        import motion; motion.catch_up(mot); last_t = t0 = time.time(); last_p = mot.get_position()      # never close on old readings (see motion.py)
        mot.pwm(0.4 * rig.D.pol)
        try:
            while time.time() - t0 < 8:
                time.sleep(0.04); q = mot.get_position(); now = time.time(); v = abs(q - last_p) / max(now - last_t, 1e-3); last_p, last_t = q, now
                top = max(top, v)
                if q + zero >= D_CLOSE_MAX: break
                slow = slow + 1 if (now - t0 > 0.4 and v < 0.2 * top) else 0        # nearly stopped: the piece is held between both fingers
                if slow >= 2:                                                         # (a piece being pushed by one finger only slows them a little)
                    how = "contact"; touch = q + zero; mot.pwm(self.p["push"] * rig.D.pol); time.sleep(self.p["hold"]); break    # short firm squeeze so the piece cannot work loose
        finally:
            mot.coast()
        time.sleep(0.2); p = mot.get_position() + zero; st["last"] = p; json.dump(st, open(bs.FINGER_FILE, "w")); self.last_touch = touch if touch is not None else p
        return p, how, self.last_touch

def tall_behind(sq, board=None):
    """extra motor A degrees toward the front when the gripper comes down over a square with a piece (not a pawn) on the square behind it
    (toward the basket), where the gripper's body hangs. board: the position, {(row, col): kind}; without it, black's pawn row with
    black's pieces at home is assumed.
    It is applied only at that square, not at the other end of the move: the piece does not sit any deeper between the fingers for it
    (pawns taken from d7 and c7 with the shift landed 4.5 mm forward on d5), so on that square the piece is put down that much forward."""
    if board is not None: return TALL_BEHIND_DEEPER if board.get((sq[0] + 1, sq[1]), "pawn") != "pawn" else 0.0
    return TALL_BEHIND_DEEPER if sq[0] == TALL_BEHIND_ROW else 0.0

# ------------------------------------------------------------------------------------------- the position, and a way through it
def board_from_fen(fen):
    """{(row, col): kind} from the piece-placement part of a FEN string, e.g. "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR".
    FEN starts with rank 8, which is row 7 here, and with file a, which is col 7 here."""
    kinds = dict(p="pawn", r="rook", n="knight", b="bishop", q="queen", k="king"); board = {}
    for i, rank in enumerate(fen.split()[0].split("/")):
        j = 0
        for ch in rank:
            if ch.isdigit(): j += int(ch)
            else: board[(7 - i, 7 - j)] = kinds[ch.lower()]; j += 1
    return board

CARRY_OVER = ("pawn",)               # the only pieces a carried piece may pass over: it has been seen to clear pawns many times, and to hit a queen (2026-12-05). Rooks, knights and bishops have not been tried, so they count as in the way
TALL = dict(king=3.0, queen=3.0, bishop=2.0, knight=2.0, rook=1.5)      # how much each kind of piece is to be kept away from while carrying (pawns: 0)
NEAR = {1: 1.0, 2: 0.5, 4: 0.15}     # ... and how much of that counts on a square beside it (squared distance 1), diagonally next to it (2), and two squares away in a line (4)
KEEP_AWAY = 2.0                      # one point of nearness to a tall piece is worth a detour of this many squares
PAWN_UNDER = dict(queen=6.0, king=6.0)      # extra squares a route may take to avoid flying over a pawn: 2 for most pieces; the queen and the king are held high on the body, so their foot hangs lowest and only just clears a pawn

def danger(board, sq):
    """how close a square is to tall pieces (0 = none within two squares)"""
    d = 0.0
    for (r, c), kind in board.items():
        w = TALL.get(kind)
        if w: d += w * NEAR.get((r - sq[0]) ** 2 + (c - sq[1]) ** 2, 0.0)
    return d

def plan_path(board, src, dst, kind="pawn"):
    """The squares a carried piece passes over from src to dst, both included: straight runs along rows and columns, over empty squares
    and pawns only, and as far from tall pieces as it can be without a long detour. Counted in squares: every step 1, a corner 0.5,
    flying over a pawn 2 (6 for a carried queen or king), and every square near a tall piece KEEP_AWAY times its nearness (see danger).
    The cheapest way wins. None if there is no way at all. board must not contain the piece that is being moved."""
    import heapq
    ok = lambda sq: sq == dst or board.get(sq) is None or board[sq] in CARRY_OVER
    over = PAWN_UNDER.get(kind, 2.0); heap = [(0.0, 0, src, None, [src])]; done = {}; n = 0
    while heap:
        cost, _, sq, d, path = heapq.heappop(heap)
        if sq == dst: return path
        if done.get((sq, d), 1e9) <= cost: continue
        done[(sq, d)] = cost
        for nd in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx = (sq[0] + nd[0], sq[1] + nd[1])
            if not (0 <= nx[0] <= 7 and 0 <= nx[1] <= 7) or not ok(nx): continue
            step = 1.0 + (0.5 if (d is not None and nd != d) else 0.0)
            if nx != dst: step += (over if board.get(nx) is not None else 0.0) + KEEP_AWAY * danger(board, nx)      # the target square is what it is
            n += 1; heapq.heappush(heap, (cost + step, n, nx, nd, path + [nx]))
    return None

def straight_path(src, dst):
    """without a known position: along the column first, then along the row (what every move did until 2026-12-05)"""
    path = [tuple(src)]; r, c = src
    while r != dst[0]: r += 1 if dst[0] > r else -1; path.append((r, c))
    while c != dst[1]: c += 1 if dst[1] > c else -1; path.append((r, c))
    return path

def carry(rig, cal, path, extra_a, target):
    """Take the held piece along the planned squares, one straight run at a time, and end exactly on target = (A, B). The corners are
    square centres from the calibration; no camera look on the way (a look puts the piece 3 cm behind the square the camera is over)."""
    ends = [path[i] for i in range(1, len(path) - 1) if (path[i][0] - path[i - 1][0], path[i][1] - path[i - 1][1]) != (path[i + 1][0] - path[i][0], path[i + 1][1] - path[i][1])] + [path[-1]]
    prev = path[0]
    for k, sq in enumerate(ends):
        last = k == len(ends) - 1; ca, cb = cam_over(cal, sq[0], sq[1])
        if sq[0] != prev[0]: rig.goto("A", target[0] if last else ca + GRIP_DA + extra_a)       # a run along a column
        else: rig.goto("B", target[1] if last else grip_b(rig, cb + GRIP_DB))                       # a run along a row
        prev = sq
    return [goto_precise(rig, "B", target[1]) - target[1], goto_precise(rig, "A", target[0]) - target[0]][::-1]

def move_piece(src, dst, piece="pawn", rig=None, held=False, board=None, params=None):
    """Pick the piece on square src = (row, col) and put it on dst. piece: which kind it is ("pawn", "rook", ...: see PIECES), because
    every kind is gripped at its own height and with its own squeeze. board: the position before the move, {(row, col): kind} (or the
    environment variable MOVER_FEN); with it the piece is carried only over empty squares and pawns. Returns a dict with what happened."""
    src, dst = tuple(src), tuple(dst)
    if board is None and os.environ.get("MOVER_FEN"): board = board_from_fen(os.environ["MOVER_FEN"])
    if board is not None: board = {k: v for k, v in board.items() if k not in (src, dst)}       # everything that stands still during this move
    if piece not in PIECES: raise ScanError("no grip settings for a %s yet (have: %s)" % (piece, ", ".join(sorted(PIECES))))
    own = rig is None; rig = rig or bs.Rig(); t0 = time.time(); out = dict(src=list(src), dst=list(dst), piece=piece, ok=False)
    try:
        cal = bs.load_cal() if held else bs.ready(rig)           # held: the piece is already in the raised gripper (a move that was stopped half-way): only put it down
        if cal is None: raise ScanError("no calibration to go by")
        rig.limits = reach(cal); ref = bs.load_ref(); p = dict(PIECES[piece]); p.update(params or {})      # params: settings to try out in place of the piece's own (see depthtest.py)
        front = 0 in (src[0], dst[0])                               # taken from or put down on the front row, where a pawn stands right in front of the piece
        if front and "front_row" in p: p.update(p["front_row"]); out["front_row_grip"] = True      # this piece has its own way out of the front row
        elif front and p["c_down"] > HIGH_C_DOWN:            # front row: the fingers hang over the pawn standing in front of the piece,
            p["c_down"] = HIGH_C_DOWN; out["high_grip"] = True     # so hold the piece above pawn height (the same height is used to put it down)
        if dst[0] == 0: p.setdefault("release_to", FRONT_RELEASE_TO)       # put down between the pieces of the first rank: open less
        hand = Hand(rig, p); deeper = p.get("deeper", 0.0); seen = {}; after = {}; ta, tb = p.get("place_trim", (0.0, 0.0))
        high = PIECES[piece]["c_down"] <= 300.0                # the queen and the king are held 2 cm higher than the other pieces: the gripper body then stands that much higher too and needs no forward shift to clear a piece behind. (With the shift the queen was put down on d7, in front of the rook, on the line between d7 and d6: 2026-12-11)
        if held:
            out["touch"] = out["grip"] = bs.finger_pos(rig)[0]; rig.gentle = True
            a, b = over_square(rig, cal, dst[0], dst[1], None, True); a += deeper + (0.0 if high else tall_behind(dst, board)) + ta; b = grip_b(rig, b + tb); out["place_at"] = [goto_precise(rig, "A", a) - a, goto_precise(rig, "B", b) - b]
        else:
            path = plan_path(board, src, dst, piece) if board is not None else straight_path(src, dst)
            if path is None: raise ScanError("there is no way from (%d, %d) to (%d, %d) that keeps the carried piece clear of the other pieces" % (src + dst))
            out["path"] = path
            a_d, b_d = over_square(rig, cal, dst[0], dst[1], None); a_d += p.get("place_deeper", deeper) + (0.0 if high else tall_behind(dst, board)) + ta; b_d = grip_b(rig, b_d + tb)      # both looks come first, with the gripper empty: the target square ...
            a, b = over_square(rig, cal, src[0], src[1], ref, info=seen); a += deeper + max(0.0 if high else tall_behind(src, board), TALL_PICK if piece != "pawn" else 0.0) + (FRONT_PICK_DEEPER if src[0] == 0 else 0.0) + p.get("pick_trim", (0.0, 0.0))[0]; b += p.get("pick_trim", (0.0, 0.0))[1]      # (the two forward shifts are not added up: together they put the queen on d7, in front of the rook, 21 mm deep between 25 mm fingers, and they could not hold it)      # look first, while the fingers are still out of the picture
            if src[1] in (MIN_COL, MAX_COL):                  # at the two ends of the carriage travel the wide-open fingers cannot swing in (they hit the end of the bridge): bring them to the approach opening a good square inboard
                rig.goto("B", rig.B.pos() + (300.0 if src[1] == MIN_COL else -300.0))
            hand.approach(); goto_precise(rig, "B", grip_b(rig, b)); goto_precise(rig, "A", a)
            out["down_pick"] = hand.down()
            if out["down_pick"] < p["c_down"] - 30:               # it met something on the way down (a piece under a finger, the edge of the basket): do not close on that
                hand.up(); raise ScanError("the gripper could not come down over (%d, %d): it stopped %d of %d down" % (src[0], src[1], out["down_pick"], p["c_down"]))
            out["grip"], how, out["touch"] = hand.close()
            try: cv2.imwrite(os.path.join(bs.FRAME_DIR, "grip_last.jpg"), cv2.resize(rig.cam.grab(0.1), (960, 540)))      # how the piece sits between the fingers, for looking at afterwards
            except Exception: pass
            if how != "contact":
                hand.approach(); hand.up(); raise ScanError("the fingers closed on nothing at (%d, %d): no piece was picked up" % tuple(src))
            hand.up(); rig.gentle = True; log("  fingers held the piece at %d, squeezed to %d (gripper %d down)" % (out["touch"], out["grip"], out["down_pick"]))      # from here the gantry moves slowly: jolts shake a piece loose
            # (Until 2026-12-05 the camera looked back at the source square here. For that the gantry backs up 5 cm toward the basket, which
            # carried the held piece over whatever stands behind it: a pawn lifted from d7 brushed the head of the queen on d8. Both
            # squares are now checked at the end of the move instead, when the gripper is empty.)
            out["place_at"] = carry(rig, cal, path, deeper, (a_d, b_d))
        out["down_place"] = hand.down(); hand.release(out["touch"]); hand.up(free=True); rig.gentle = False; log("  let go (motors within %.0f, %.0f deg of the spot)" % tuple(out["place_at"]))
        fingers_out(rig, dst[1])                              # since the camera was turned round the raised fingers show in the middle of its picture unless they are swung wide: out of the way before the squares are looked at
        if ref is not None:                                   # look at both squares: the piece must be on the target, and gone from where it was
            def read(sq, info=None):
                s = square_state(rig, cal, ref, sq[0], sq[1], info=info)
                return s if s is not None else square_state(rig, cal, ref, sq[0], sq[1], info=info)      # grid not readable: look once more
            s_dst = read(dst); out["dst_reads"] = s_dst
            if s_dst in (None, "empty"): raise ScanError("the piece is not on (%d, %d) after the move (the camera %s): it may still be in the gripper, or was never picked up" % (dst[0], dst[1], "cannot read that square" if s_dst is None else "sees it empty"))
            if not held:
                s_src = read(src, after); out["src_reads"] = s_src
                gone = s_src == "empty" or (seen.get("blob", 0.0) >= 0.05 and after.get("blob", 1.0) < 0.4 * seen["blob"])      # (hard shadows of the neighbours can make an empty square look busy: where the piece itself could be seen before, go by that)
                if not gone: raise ScanError("after the move the camera does not see (%d, %d) empty (it reads %s): the piece may not have been moved" % (src[0], src[1], s_src))
        park = cal.get("park")
        if park: rig.goto("B", park[1]); rig.goto("A", park[0])       # back to where the scan expects to find the gantry
        bs.clear_view(rig)                                            # fingers out of the camera's picture again (gripper is fully raised here)
        out["ok"] = True; out["seconds"] = round(time.time() - t0, 1); return out
    finally:
        if own: rig.close()

def cli(argv, rig=None):
    """The command line: R1 C1 R2 C2 [KIND] [held]. With a Rig handed in (robot_worker.py) that one is used and left open.
    Returns the exit code: 0 moved, 2 MOVE ERROR, 3 the motor board or the camera did not start (nothing was moved), 1 other error."""
    code = 0; own = rig is None
    try:
        if own:
            import threading                                  # once (2026-12-05) a move hung for over three minutes before anything moved, while the motor board and the camera were being started: give that 45 s, then give up cleanly (exit code 3 = nothing was moved, it is safe to simply try again)
            def late(): print("START ERROR: the motor board or the camera did not start within 45 s; nothing was moved", flush=True); os._exit(3)
            watch = threading.Timer(45.0, late); watch.daemon = True; watch.start(); rig = bs.Rig(); watch.cancel()
        r1, c1, r2, c2 = [int(v) for v in argv[0:4]]; kind = argv[4] if len(argv) > 4 else "pawn"; print(json.dumps(move_piece((r1, c1), (r2, c2), kind, rig=rig, held="held" in argv[5:])), flush=True)
    except ScanError as e:
        print("MOVE ERROR:", e, flush=True); code = 2
    except BaseException:
        import traceback; traceback.print_exc(); sys.stderr.flush(); code = 1
    if own and rig is not None: rig.close()                 # motors released, whatever happened
    return code

if __name__ == "__main__": os._exit(cli(sys.argv[1:]))
