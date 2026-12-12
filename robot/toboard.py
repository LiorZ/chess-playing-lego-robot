"""toboard.py [a_deg] [b_deg] [nolift]: from the corner behind h8 onto the board, without a calibration: gripper up to its top stop
first, then the bridge forward and the carriage toward the a-file by the given motor degrees (soft moves that stop when blocked)."""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs, lever
from motion import fast_move

def cli(argv, rig=None):
    """With a Rig handed in (robot_worker.py) that one is used and left open. Returns the exit code: 0 done, 1 blocked or other error."""
    nums = [a for a in argv if a != "nolift"]; da = float(nums[0]) if len(nums) > 0 else 900.0; db = float(nums[1]) if len(nums) > 1 else 700.0
    code = 0; own = rig is None
    try:
        if own: rig = bs.Rig()
        rose = lever.lift(rig) if "nolift" not in argv else 0; out = dict(lift=round(rose), start=(round(rig.A.pos()), round(rig.B.pos())))
        for ax, d in ((rig.A, da), (rig.B, db)):
            p0 = ax.pos(); tries = []
            for attempt in range(3):                              # a sticky start (the bridge sits pressed against its end): try again, as Rig.goto does
                pos, ok, secs, top = fast_move(ax, p0 + d, cap=0.9, vmax=400); ax.coast(); time.sleep(0.3); tries.append(round(ax.pos() - p0))
                if ok or abs(ax.pos() - (p0 + d)) <= 25: break
            out.setdefault("tries", []).append(tries)
            if not ok and abs(ax.pos() - (p0 + d)) > 25: raise RuntimeError("blocked at %d of %d" % (ax.pos() - p0, d))
        out["end"] = (round(rig.A.pos()), round(rig.B.pos())); print(json.dumps(out), flush=True)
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
