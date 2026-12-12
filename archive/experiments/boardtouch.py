"""boardtouch.py ROW COL: how far is it from the gripper's parked height down to the board? Over an EMPTY square: fingers to the
approach opening, gripper down gently until it rests on the board, read the travel, back up. (Pawn grip depth 400 was tuned as "the
lowest the fingers go without rubbing on the board", so the board should be met a little below 400.)"""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs, mover
row, col = int(sys.argv[1]), int(sys.argv[2]); rig = bs.Rig(); code = 0
try:
    cal = bs.ready(rig); rig.limits = mover.reach(cal); hand = mover.Hand(rig, dict(c_down=400.0))
    a, b = mover.over_square(rig, cal, row, col, None); mover.goto_precise(rig, "B", mover.grip_b(rig, b)); mover.goto_precise(rig, "A", a)
    hand.approach(); top = hand.top; rig.C.cap = 0.25; steps = []
    while rig.C.pos() - top < 560:
        c0 = rig.C.pos(); p, stalled, peak = rig.C.drive(c0 + 25, timeout=3); rig.C.coast(); time.sleep(0.15); steps.append(round(rig.C.pos() - top))
        if stalled or rig.C.pos() - c0 < 10: break
    out = dict(square=(row, col), top=round(top), board_at=round(rig.C.pos() - top), steps=steps[-4:])
    hand.up(); mover.fingers_out(rig, col); out["back_up"] = round(rig.C.pos() - top); print(json.dumps(out), flush=True)
    park = cal["park"]; rig.goto("B", park[1]); rig.goto("A", park[0])
except Exception:
    import traceback; traceback.print_exc(); code = 1
finally: rig.close()
os._exit(code)
