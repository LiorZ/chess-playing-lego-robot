"""trials.py PIECE R C R C R C ... : move one piece along a chain of squares, measuring where it stands after every move. Log: trials.log"""
import sys, subprocess
piece = sys.argv[1]; sq = [int(v) for v in sys.argv[2:]]; pts = [(sq[i], sq[i + 1]) for i in range(0, len(sq), 2)]
log = open("trials.log", "w")
for n, (a, b) in enumerate(zip(pts[:-1], pts[1:]), 1):
    r = subprocess.run(["python3", "mover.py", str(a[0]), str(a[1]), str(b[0]), str(b[1]), piece], capture_output=True, text=True, timeout=150)
    open("trial_%d.out" % n, "w").write(r.stdout + r.stderr)
    keep = [l for l in r.stdout.splitlines() if "fingers" in l or "let go" in l or "ERROR" in l or "seconds" in l]
    log.write("trial %d  %s -> %s\n  %s\n" % (n, a, b, "\n  ".join(k[:200] for k in keep))); log.flush()
    if r.returncode != 0: log.write("  STOPPED: move failed\n" + r.stderr[-400:]); break
    q = subprocess.run(["python3", "peek.py", str(b[0]), str(b[1]), "trial%d" % n], capture_output=True, text=True, timeout=60)
    log.write("  " + (q.stdout.strip().splitlines() or ["(no measurement)"])[-1] + "\n"); log.flush()
log.write("done\n"); log.close()
