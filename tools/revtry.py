"""revtry.py ROW COL KIND [key=value ...]: one slow, watched try at the reverse grab (the grip used for taking a piece to the basket),
for tuning it by eye. The piece is NOT carried away: the gripper comes down around it, waits, closes, waits, lifts it, waits, puts it
back on its square, lets go and goes up. Stop the service first (sudo systemctl stop chess-robot).

    da=..     motor A degrees added to where the gripper comes down: + = toward the front of the board (white's side), 7 per mm
    db=..     motor B degrees added: + = toward the a-file, 7 per mm
    open=..   finger opening for coming down, in motor degrees back from "fingertips meet" (280 = the common one, 380 = queen and king)
    down=..   how far the gripper comes down, in motor degrees from its raised position (6 per mm; the piece's own setting by default)
    push=.. hold=..   power and seconds of the squeeze after the fingers first meet the piece (the piece's own by default)
    pause=..  seconds to wait at each stage (default 5)
    lift=0    do not lift, only close and open again
Prints one line per stage and a summary. Row 0 = white's first rank, column 0 = the h-file."""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs, mover, revgrab
from boardscan import log

def cli(argv, rig=None):
    r, c, kind = int(argv[0]), int(argv[1]), argv[2]; opt = dict(a.split("=", 1) for a in argv[3:] if "=" in a)
    da = float(opt.get("da", 0)); db = float(opt.get("db", 0)); opening = float(opt.get("open", revgrab.rev_approach(kind))); pause = float(opt.get("pause", 5)); lift = opt.get("lift", "1") != "0"
    own = rig is None; code = 0; out = dict(square=[r, c], piece=kind, da=da, db=db, open=opening)
    try:
        if own: rig = bs.Rig()
        cal = bs.ready(rig); rig.limits = mover.reach(cal); ref = bs.load_ref(); drc = revgrab.rev_closed()
        p = dict(mover.PIECES[kind])
        for k in ("down", "push", "hold"):
            if k in opt: p["c_down" if k == "down" else k] = float(opt[k])
        hand = mover.Hand(rig, p); deeper = p.get("deeper", 0.0); seen = {}
        a, b = mover.over_square(rig, cal, r, c, ref, info=seen); a = a - mover.GRIP_DA + revgrab.GRIP_DA_REV - deeper + da; b += revgrab.GRIP_DB_REV + db
        revgrab.prepare_rev(rig, drc, opening)
        mover.goto_precise(rig, "B", mover.grip_b(rig, b)); mover.goto_precise(rig, "A", a); out["down"] = round(hand.down())
        log("STAGE 1: down around the piece, fingers open (%d of %d down). Waiting %d s" % (out["down"], p["c_down"], pause)); time.sleep(pause)
        out["grip"], how, out["touch"] = revgrab.close_rev(rig, p["push"], p["hold"], limit=drc - 60); out["closed_empty"] = drc
        log("STAGE 2: closed: %s, first met at %d, squeezed to %d (empty they meet at %d). Waiting %d s" % (how, out["touch"], out["grip"], drc, pause)); time.sleep(pause)
        if lift:
            rig.gentle = True; hand.up(); log("STAGE 3: lifted. Waiting %d s" % pause); time.sleep(pause)
            out["down_again"] = round(hand.down()); log("STAGE 4: down again")
        bs.move_fingers(rig, drc + revgrab.REV_RELEASE, cap=0.45); time.sleep(0.5); rig.gentle = False
        import lever; out["rose"] = round(lever.lift(rig)); bs.move_fingers(rig, bs.D_WIDE, cap=0.45); log("STAGE 5: let go, gripper up, fingers wide")
        print(json.dumps(out), flush=True)
    except Exception as e:
        import traceback; traceback.print_exc(); code = 1
        try:                                                  # whatever happened: fingers open, gripper up
            bs.move_fingers(rig, revgrab.rev_closed() + revgrab.REV_RELEASE, cap=0.45); import lever; lever.lift(rig); bs.move_fingers(rig, bs.D_WIDE, cap=0.45)
        except Exception: pass
    finally:
        if own and rig is not None: rig.close()
    return code

if __name__ == "__main__": os._exit(cli(sys.argv[1:]))
