"""bend.py A1 A2 ...: for each bridge position, run the carriage gently toward motor B's end stop and report where it stalls (relative to the left camera stop)."""
import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs
rig = bs.Rig(); code = 0
try:
    cal = bs.load_cal(); bs.set_limits(rig, cal); bs.clear_view(rig)
    for a in [float(v) for v in sys.argv[1:]]:
        rig.goto("B", cal["B_left"]); rig.goto("A", a); rig.B.cap = 0.5
        for _ in range(4):
            p, stalled, peak = rig.B.drive(rig.B.pos() - 400, timeout=5)
            if stalled: break
        rig.B.coast(); time.sleep(0.2); print("A %5.0f: B stalls at %d = %.0f deg below the left camera stop (peak %.2f)" % (rig.A.pos(), rig.B.pos(), cal["B_left"] - rig.B.pos(), peak), flush=True)
    park = cal["park"]; rig.goto("B", park[1]); rig.goto("A", park[0])
except Exception as e:
    import traceback; traceback.print_exc(); code = 1
finally: rig.close()
os._exit(code)
