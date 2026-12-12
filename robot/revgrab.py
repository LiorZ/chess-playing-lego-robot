"""revgrab.py - TRIAL of the reverse grab (2026-12-05): the fingers are swung round to point toward the basket, so the gripper's body
stands on the FRONT side of the piece instead of hanging over the square behind it. Not yet part of mover.move_piece.

    revgrab.py find                       in the air over the middle of the board: find where the fingers meet on the far side
    revgrab.py move R1 C1 R2 C2 [piece]   reverse-grab the piece on (R1, C1) and put it down on (R2, C2), also reversed

The camera cannot see the reverse grip point (it lies about 5 cm toward the basket from the normal one, below the picture), so the
distance GRIP_DA_REV comes from the finger length in the model and is then corrected from where pieces land."""
import os, sys, json, time
import numpy as np, cv2
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import boardscan as bs, mover, motion
from boardscan import ScanError, log
REV_FILE = os.path.join(HERE, "reverse.json")
GRIP_DA_REV = 491.0        # (always mover.GRIP_DA + 426: it was 560 with the camera the other way round, when GRIP_DA was 134)        # motor A degrees from "camera over a spot" to "reverse fingertips over that spot": the normal 134 plus twice the finger length (2 x 25.3 mm = 356 degrees), plus 70 (twice 5 mm) after the first two tries reached the queen behind the d7 pawn
GRIP_DB_REV = -70.0        # motor B degrees: the reverse grip point lies 1 cm to the king's side (toward motor B's end stop) of the normal one, seen by eye on the third try. That fits the fingers standing about 10 degrees askew to the board, which the grip pictures also show
REV_APPROACH = 280.0       # finger motor degrees from "tips meet on the far side" back to the opening for coming down around a piece (the same 280 as on the normal side: 1420 - 1140)
REV_APPROACH_TALL = 380.0  # ... for the queen and the king: 100 degrees wider (about 5 mm more on each side). With 280 the fingers did not get around the white queen on d3 and she stayed on her square (2026-12-12). With 380 and the usual high grip (265 down) she was lifted and held in two watched tries; gripping her lower (325, 385, 445, 471 down) let her slip. These two are held above pawn height, so the wider fingers stay clear of pawns next to them, and the capture plan allows no tall piece right beside. Note for reading the numbers: on a good queen grip the fingers first meet her about 90 degrees before the point where they meet when empty and then squeeze on to about 110 degrees PAST that point (they close under her crown). So "closed past the empty point" does not mean an empty grip; a check that took it for one refused two good grips
REV_RELEASE = 490.0        # ... and to the opening for letting a piece go (normal side: 1420 - 930)
REV_SWING = 300.0          # how far past the approach opening the fingers are first opened, so that the approach opening is always reached while closing (the drive has about 250 degrees of slack)

def close_rev(rig, push=None, hold=0.0, limit=None, travel=900.0):
    """run the fingers toward each other on the far side (motor D negative) at low power until they slow down. Returns (position, "contact" / "nothing", first-contact position)"""
    pos, st = bs.finger_pos(rig); zero = st["zero"]; mot = rig.D.m; motion.catch_up(mot)
    t0 = last_t = time.time(); last_p = start = mot.get_position(); top = 0.0; slow = 0; how = "nothing"; touch = None
    mot.pwm(-0.4 * rig.D.pol)
    try:
        while time.time() - t0 < 8:
            time.sleep(0.04); q = mot.get_position(); now = time.time(); v = abs(q - last_p) / max(now - last_t, 1e-3); last_p, last_t = q, now; top = max(top, v)
            if (limit is not None and q + zero <= limit) or abs(q - start) > travel: break
            slow = slow + 1 if (now - t0 > 0.4 and v < 0.2 * top) else 0
            if slow >= 2:
                how = "contact"; touch = q + zero
                if push: mot.pwm(-push * rig.D.pol); time.sleep(hold)
                break
    finally: mot.coast()
    time.sleep(0.2); p = mot.get_position() + zero; st["last"] = p; json.dump(st, open(bs.FINGER_FILE, "w")); return p, how, (touch if touch is not None else p)

def rev_closed():
    try: return float(json.load(open(REV_FILE))["closed"])
    except Exception: raise ScanError("run 'revgrab.py find' first")

def rev_approach(kind):
    """the reverse approach opening for this kind of piece, in finger motor degrees back from "tips meet on the far side" """
    return REV_APPROACH_TALL if kind in ("queen", "king") else REV_APPROACH

def prepare_rev(rig, drc, opening=REV_APPROACH):
    """fingers to the reverse approach opening; only ever with the gripper fully raised"""
    bs.move_fingers(rig, drc + opening + REV_SWING, cap=0.45); p = bs.move_fingers(rig, drc + opening, cap=0.45)
    if abs(p - (drc + opening)) > 40: raise ScanError("fingers did not reach the reverse approach opening (at %d)" % p)
    return p

def find(rig):
    cal = bs.ready(rig); rig.limits = mover.reach(cal); a, b = mover.cam_over(cal, 3, 3); rig.goto("B", b); rig.goto("A", a); rig.prepare_gripper()
    log("fingers parked at %d" % bs.finger_pos(rig)[0]); p, how, touch = close_rev(rig)
    log("closing on the far side: %s at %d (stopped at %d)" % (how, touch, p))
    if how != "contact": raise ScanError("the fingers did not meet on the far side within the allowed travel")
    json.dump(dict(closed=touch, when=time.strftime("%Y-%m-%d %H:%M:%S")), open(REV_FILE, "w")); q = prepare_rev(rig, touch); log("reverse approach opening reached at %d" % q)
    p2, how2, touch2 = close_rev(rig); log("closing again from the approach opening: %s at %d" % (how2, touch2))
    bs.move_fingers(rig, bs.D_WIDE, cap=0.45); park = cal["park"]; rig.goto("B", park[1]); rig.goto("A", park[0]); return dict(closed=touch, again=touch2)

def move(rig, src, dst, piece="pawn"):
    out = dict(src=list(src), dst=list(dst), piece=piece, reverse=True, ok=False); t0 = time.time(); drc = rev_closed()
    cal = bs.ready(rig); rig.limits = mover.reach(cal); ref = bs.load_ref(); p = dict(mover.PIECES[piece]); hand = mover.Hand(rig, p); deeper = p.get("deeper", 0.0); seen = {}
    a, b = mover.over_square(rig, cal, src[0], src[1], ref, info=seen); a = a - mover.GRIP_DA + GRIP_DA_REV - deeper; b += GRIP_DB_REV      # look first; reversed, "deeper between the fingers" is toward the basket
    mid = mover.cam_over(cal, 3, src[1]); rig.goto("A", mid[0]); prepare_rev(rig, drc)                                  # swing the fingers over the empty middle of the board, not over the pieces
    mover.goto_precise(rig, "B", mover.grip_b(rig, b)); mover.goto_precise(rig, "A", a); out["down_pick"] = hand.down()
    if out["down_pick"] < p["c_down"] - 30: hand.up(); raise ScanError("the gripper could not come down over (%d, %d): it stopped %d of %d down" % (src[0], src[1], out["down_pick"], p["c_down"]))
    out["grip"], how, out["touch"] = close_rev(rig, p["push"], p["hold"], limit=drc - 60)
    if how != "contact" or out["touch"] < drc + 20:
        bs.move_fingers(rig, drc + REV_RELEASE, cap=0.45); hand.up(); raise ScanError("the fingers closed on nothing at (%d, %d) (met at %d; empty they meet at %d)" % (src[0], src[1], out["touch"], drc))
    hand.up(); rig.gentle = True; log("  reverse: fingers held the piece at %d, squeezed to %d (empty they meet at %d; gripper %d down)" % (out["touch"], out["grip"], drc, out["down_pick"]))
    after = {}; state = mover.square_state(rig, cal, ref, src[0], src[1], info=after); log("  source square now reads %s (piece seen: %.2f of the square before, %.2f now)" % (state, seen.get("blob", 0.0), after.get("blob", 0.0)))
    if state not in ("empty",) and not (seen.get("blob", 0.0) >= 0.05 and after.get("blob", 0.0) < 0.4 * seen["blob"]):
        raise ScanError("the piece is still on (%d, %d), or the camera cannot tell: stopped with the fingers closed and raised" % tuple(src))
    a, b = mover.over_square(rig, cal, dst[0], dst[1], None, True); a = a - mover.GRIP_DA + GRIP_DA_REV - deeper; b += GRIP_DB_REV
    out["place_at"] = [mover.goto_precise(rig, "A", a) - a, mover.goto_precise(rig, "B", mover.grip_b(rig, b)) - b]
    out["down_place"] = hand.down(); q = bs.move_fingers(rig, drc + REV_RELEASE, cap=0.45); time.sleep(0.3); hand.up(); rig.gentle = False; log("  let go (fingers opened to %d)" % q)
    bs.move_fingers(rig, bs.D_WIDE, cap=0.45)
    after = {}; state = mover.square_state(rig, cal, ref, dst[0], dst[1], info=after); out["dst_reads"] = state; out["dst_piece_seen"] = round(after.get("blob", 0.0), 2)
    park = cal.get("park")
    if park: rig.goto("B", park[1]); rig.goto("A", park[0])
    out["ok"] = state not in ("empty", None); out["seconds"] = round(time.time() - t0, 1); return out

if __name__ == "__main__":
    code = 0; rig = None
    try:
        rig = bs.Rig()
        if sys.argv[1] == "find": print(json.dumps(find(rig)), flush=True)
        else:
            r1, c1, r2, c2 = [int(v) for v in sys.argv[2:6]]; print(json.dumps(move(rig, (r1, c1), (r2, c2), sys.argv[6] if len(sys.argv) > 6 else "pawn")), flush=True)
    except ScanError as e: print("REVERSE ERROR:", e, flush=True); code = 2
    except BaseException:
        import traceback; traceback.print_exc(); sys.stderr.flush(); code = 1
    finally:
        if rig is not None: rig.close()
    os._exit(code)
