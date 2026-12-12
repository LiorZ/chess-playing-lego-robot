#!/usr/bin/env python3
"""capture.py - take a captured piece off the board and drop it into the basket behind black's back rank.

    python3 capture.py ROW COL KIND           do it (the position, with the captured piece still on its square, comes in MOVER_FEN)
    python3 capture.py plan ROW COL KIND      only say what would be done

The usual grab cannot reach the basket: its grip point ends about 2 cm behind the board, the inside of the basket starts at about
5 cm. The reverse grab (revgrab.py: fingers swung round to point toward the basket, gripper body in front of the piece) reaches about
8 cm behind the board, the middle of the basket. So a captured piece goes to the basket in the reverse grab:

  1. If the piece has room around it where it stands (nothing on the three squares in front of it, nothing beside it; b to g
     files, rows 3 to 6), it is reverse-grabbed right there. Otherwise it is first carried, with the usual grab, to the nearest
     square that has such room.
  2. Held in the reverse grab it slides sideways along its row, over empty squares, to a file that is free behind (only pawns, and
     an empty square on black's back rank), goes back along that file to the bridge's back position, and then sideways behind
     the board (it hangs higher than the basket wall) until it is well inside the basket. Part of the way down, let go.

If no such square exists (early in the game black's back rank is still full), nothing is moved and the program ends with exit
code 4: the game then asks the human to take the piece off."""
import os, sys, json, time
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import boardscan as bs, mover, revgrab
from boardscan import ScanError, log

STAGE_COLS = (1, 2, 3, 4, 5, 6) # files a piece may be reverse-grabbed on and carried back along (not the two edge files, where the fingers cannot swing). From the e, d and c files (3, 4, 5) the straight run back ends inside the basket; from the others the piece is taken sideways behind the board, above the basket wall, until it is inside
STAGE_ROWS = (2, 3, 4, 5)      # rows a piece may be reverse-grabbed on (further forward the bridge would have to leave its tested range)
BASKET_X = (3.3, 5.0)          # where a piece may be let go, in squares from the h-file edge of the board (the inside of the basket spans about 2.55 to 5.75)
DROP_DOWN = 0.15               # the gripper comes down this share of the piece's grip depth (about 1 cm) before it lets go. It was 0.45 (3 cm) until 2026-12-11: coming back up from there the gripper was held back by something in or on the basket, the lift drive slipped, and the gripper then travelled 18 mm lower than the software believed and ran into the king

class NoRoute(Exception): pass
HAND_ONLY = ("queen",)     # pieces the robot does not take to the basket itself yet: the human is asked to take them off, as when there is no free way. The queen: on 2026-12-12 the reversed fingers failed three times to take the white queen from d3, with the common opening, with a 100 degrees wider one, and 4 mm deeper between the fingers. Each time they met her (88 to 102 motor degrees before the point where they meet when empty), then closed on past that point, and she was not lifted but pushed about 5 mm toward the a-file. So one finger reaches her and the other does not: the reverse grip point, set by eye with pawns held low, is probably off sideways for a piece held 23 mm higher. Needs a tuning session with someone watching (the camera does not see the reverse grip: it looks 6 cm further forward)

def plan(board, sq):
    """How to get the piece standing on sq into the basket. board = {(row, col): kind} with the piece on it.
    Returns dict(stage (the square of the reverse grab), path (the way there with the usual grab; None when the piece is grabbed where
    it stands), exit (the file it is carried back along), cost) or None.
    The reverse grab needs the square in front of the piece empty (the gripper body comes down there) and no tall piece right
    beside it (the fingers come down there). Held in the reverse grab the piece may first slide sideways along its row over empty
    squares to another file, and is then carried back along that file over empty squares and pawns; the back-rank square of that
    file must be empty."""
    kind = board[sq]; rest = {k: v for k, v in board.items() if k != sq}; best = None
    for c0 in STAGE_COLS:
        for r in STAGE_ROWS:
            st = (r, c0)
            if st in rest: continue
            if rest.get((r - 1, c0)): continue                                                                              # the gripper body comes down on the square in front of the piece: that one must be empty
            if st == sq:                                       # where the piece stands: beside it pawns may stand (the fingers come down between pieces as in the usual grab), and the two squares diagonally in front may hold anything (seen 2026-12-11: the pawn on d4 could have been taken with a knight on c3)
                if any(rest.get(n) not in (None, "pawn") for n in ((r, c0 - 1), (r, c0 + 1))): continue
            elif any(rest.get(n) for n in ((r - 1, c0 - 1), (r - 1, c0 + 1), (r, c0 - 1), (r, c0 + 1))): continue          # a square chosen to put the piece down on first: with room all round
            if st == sq: path = None; cost = 0.0
            else:
                path = mover.plan_path(rest, sq, st, kind)
                if path is None: continue
                cost = 3.0 + float(len(path))                  # a second pick-up and put-down costs about a minute: grab the piece where it stands whenever that works
            for c in STAGE_COLS:
                between = [(r, k) for k in range(min(c0, c), max(c0, c) + 1) if k != c0]
                if any(rest.get(n) for n in between): continue                                                               # sideways on the board: over empty squares only
                behind = [rest.get((rr, c)) for rr in range(r + 1, 8)]
                if any(k not in (None, "pawn") for k in behind) or rest.get((7, c)) is not None: continue                   # back along the file: over empty squares and pawns, and the back-rank square must be empty
                total = cost + abs(c - c0) + 0.5 * sum(1 for k in behind if k) + 2.0 * mover.danger(rest, st) + 1.5 * abs(float(np.clip(c + 0.5, BASKET_X[0], BASKET_X[1])) - (c + 0.5))
                if best is None or total < best["cost"]: best = dict(stage=st, path=path, exit=c, cost=round(total, 2))
    return best

def to_basket(rig, sq, kind, board):
    out = dict(square=list(sq), piece=kind, ok=False); t0 = time.time(); pl = plan(board, sq)
    if pl is None: raise NoRoute()
    st = pl["stage"]; ex = pl["exit"]; out["stage"] = list(st); out["staged"] = st != sq; out["exit_file"] = ex
    log("captured %s on (%d, %d): %s%s, then back along that file into the basket" % (kind, sq[0], sq[1], "reverse grab where it stands" if st == sq else "first to (%d, %d), reverse grab there" % st, "" if ex == st[1] else ", sideways to file %d" % ex))
    if st != sq:
        res = mover.move_piece(sq, st, kind, rig=rig, board=dict(board)); out["stage_move"] = dict(ok=res.get("ok"), seconds=res.get("seconds"))
        if not res.get("ok"): raise ScanError("the piece did not get to the staging square")
    cal = bs.ready(rig); rig.limits = mover.reach(cal); ref = bs.load_ref(); drc = revgrab.rev_closed()
    p = dict(mover.PIECES[kind]); hand = mover.Hand(rig, p); deeper = p.get("deeper", 0.0); seen = {}
    a, b = mover.over_square(rig, cal, st[0], st[1], ref, info=seen); a = a - mover.GRIP_DA + revgrab.GRIP_DA_REV - deeper; b += revgrab.GRIP_DB_REV     # look first; reversed, "deeper between the fingers" is toward the basket
    revgrab.prepare_rev(rig, drc, revgrab.rev_approach(kind))   # fingers to the reverse opening for this kind of piece (gripper raised; the staging square has room all round)
    mover.goto_precise(rig, "B", mover.grip_b(rig, b)); mover.goto_precise(rig, "A", a); out["down_pick"] = hand.down()
    if out["down_pick"] < p["c_down"] - 30:
        hand.up(); bs.move_fingers(rig, bs.D_WIDE, cap=0.45); raise ScanError("the gripper could not come down over (%d, %d): it stopped %d of %d down" % (st[0], st[1], out["down_pick"], p["c_down"]))
    out["grip"], how, out["touch"] = revgrab.close_rev(rig, p["push"], p["hold"], limit=drc - 60)
    if how != "contact" or out["touch"] < drc + 20:
        bs.move_fingers(rig, drc + revgrab.REV_RELEASE, cap=0.45); hand.up(); bs.move_fingers(rig, bs.D_WIDE, cap=0.45)
        raise ScanError("the fingers closed on nothing at (%d, %d) (met at %d; empty they meet at %d)" % (st[0], st[1], out["touch"], drc))
    if out["grip"] < drc - 40:                                  # they went on closing well past the point where they meet with nothing between them: whatever slowed them first, they are not holding the piece (the white queen on d3, 2026-12-12: met at -494, closed to -691, empty they meet at -582; the empty gripper then went to the basket and back)
        bs.move_fingers(rig, drc + revgrab.REV_RELEASE, cap=0.45); hand.up(); bs.move_fingers(rig, bs.D_WIDE, cap=0.45)
        raise ScanError("the fingers closed past the piece on (%d, %d) without holding it (met at %d, closed to %d; empty they meet at %d); it was not lifted" % (st[0], st[1], out["touch"], out["grip"], drc))
    hand.up(); rig.gentle = True; log("  reverse: fingers held the piece at %d, squeezed to %d (empty they meet at %d; gripper %d down)" % (out["touch"], out["grip"], drc, out["down_pick"]))
    per = (cal["stops"]["13"][1] - cal["stops"]["03"][1]) / 4.0     # motor B degrees per square
    if ex != st[1]: rig.goto("B", b + (ex - st[1]) * per)       # sideways along the row, over empty squares, to the file with a free way back
    rig.goto("A", rig.limits["A"][0])                           # back along that file, over the back rank, as far as the bridge may go: level with the middle of the basket
    x = float(np.clip(ex + 0.5, BASKET_X[0], BASKET_X[1]))
    if abs(x - (ex + 0.5)) > 0.02: rig.goto("B", b + (x - (st[1] + 0.5)) * per)         # sideways behind the board (the piece hangs higher than the basket wall) until it is well inside the basket
    out["drop_at"] = [round(rig.A.pos()), round(rig.B.pos())]
    rig.C.cap = 0.3; pd, stalled, peak = rig.C.drive(hand.top + DROP_DOWN * p["c_down"], timeout=8); rig.C.coast(); out["down_drop"] = round(pd - hand.top)
    q = bs.move_fingers(rig, drc + revgrab.REV_RELEASE, cap=0.45); time.sleep(0.5)
    import lever; rose = lever.lift(rig); out["rose_after_drop"] = round(rose); rig.gentle = False       # up until the top stop is met again: the motor count alone is not trusted here (see DROP_DOWN)
    log("  let go over the basket (fingers opened to %d); gripper rose %d to its top stop (it had come down %d)" % (q, rose, out["down_drop"]))
    bs.move_fingers(rig, bs.D_WIDE, cap=0.45)
    after = {}; state = mover.square_state(rig, cal, ref, st[0], st[1], info=after); out["stage_reads"] = state
    park = cal.get("park")
    if park: rig.goto("B", park[1]); rig.goto("A", park[0])
    gone = state == "empty" or (seen.get("blob", 0.0) >= 0.05 and after.get("blob", 1.0) < 0.4 * seen["blob"])
    if not gone: raise ScanError("after the drop the camera does not see (%d, %d) empty (it reads %s)" % (st[0], st[1], state))
    out["ok"] = True; out["seconds"] = round(time.time() - t0, 1); return out

def cli(argv, rig=None):
    """The command line: [plan] ROW COL KIND, the position in the environment variable MOVER_FEN. With a Rig handed in
    (robot_worker.py) that one is used and left open. Returns the exit code: 0 done, 4 no free way to the basket (nothing was
    moved), 2 CAPTURE ERROR, 3 the motor board or the camera did not start (nothing was moved), 1 other error."""
    code = 0; own = rig is None; args = list(argv); only_plan = bool(args) and args[0] == "plan"
    if only_plan: args = args[1:]
    r, c, kind = int(args[0]), int(args[1]), args[2]; board = mover.board_from_fen(os.environ["MOVER_FEN"])
    if board.get((r, c)) != kind: print("CAPTURE ERROR: the position has %s on (%d, %d), not a %s" % (board.get((r, c)), r, c, kind), flush=True); return 2
    if only_plan: print(json.dumps(plan(board, (r, c))), flush=True); return 0
    if kind in HAND_ONLY: print("NO ROUTE: the robot does not take a %s to the basket itself yet; nothing was moved" % kind, flush=True); return 4
    if plan(board, (r, c)) is None: print("NO ROUTE: no free way to the basket for the piece on (%d, %d); nothing was moved" % (r, c), flush=True); return 4
    try:
        if own:
            import threading
            def late(): print("START ERROR: the motor board or the camera did not start within 45 s; nothing was moved", flush=True); os._exit(3)
            watch = threading.Timer(45.0, late); watch.daemon = True; watch.start(); rig = bs.Rig(); watch.cancel()
        print(json.dumps(to_basket(rig, (r, c), kind, board)), flush=True)
    except NoRoute: print("NO ROUTE", flush=True); code = 4
    except ScanError as e: print("CAPTURE ERROR:", e, flush=True); code = 2
    except BaseException:
        import traceback; traceback.print_exc(); sys.stderr.flush(); code = 1
    if own and rig is not None: rig.close()
    return code

if __name__ == "__main__": os._exit(cli(sys.argv[1:]))
