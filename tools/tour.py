"""tour.py PIECE R C [R C ...]: for every listed square in turn, take the piece standing there to the middle square (e4, or TOUR_TO) and bring it back,
measuring where it lands each time. Stops at the first move that fails. Log: tour.log; pictures: frames/tour_RC_{grip,land}{1,2}.jpg"""
import sys, os, subprocess, shutil, time
piece = sys.argv[1]; v = [int(x) for x in sys.argv[2:]]; squares = [(v[i], v[i + 1]) for i in range(0, len(v), 2)]; E4 = tuple(int(x) for x in os.environ.get("TOUR_TO", "3 3").split())      # the middle square the pieces are taken to: e4 unless TOUR_TO says otherwise ("4 4" = d5 for the black pieces: a white square, where the camera can see them)
log = open("tour.log", "a"); log.write("--- %s  %s %s\n" % (time.strftime("%H:%M:%S"), piece, squares)); log.flush(); ok = True
for sq in squares:
    for n, (a, b) in enumerate(((sq, E4), (E4, sq)), 1):
        for attempt in range(2):                              # exit code 3: the move never started (motor board or camera did not come up) and nothing was moved: once more
            r = subprocess.run(["python3", "mover.py", str(a[0]), str(a[1]), str(b[0]), str(b[1]), piece], capture_output=True, text=True, timeout=260)
            if r.returncode != 3: break
            log.write("%s %s -> %s  did not start, trying again\n" % (time.strftime("%H:%M:%S"), a, b)); log.flush(); time.sleep(3)
        tag = "%d%d" % sq; open("tour_%s_%d.out" % (tag, n), "w").write(r.stdout + r.stderr)
        try: shutil.copy("frames/grip_last.jpg", "frames/tour_%s_grip%d.jpg" % (tag, n))
        except Exception: pass
        keep = [l for l in r.stdout.splitlines() if "fingers held" in l or "ERROR" in l or "beyond" in l or "busy" in l]
        log.write("%s %s -> %s  %s\n" % (time.strftime("%H:%M:%S"), a, b, " | ".join(k[9:150] for k in keep))); log.flush()
        if r.returncode != 0: log.write("  FAILED\n" + r.stderr[-300:] + "\n"); ok = False; break
        q = subprocess.run(["python3", "peek.py", str(b[0]), str(b[1]), "tour_%s_land%d" % (tag, n)], capture_output=True, text=True, timeout=90)
        log.write("    " + ([l for l in q.stdout.splitlines() if "piece" in l] or ["(no measurement)"])[-1] + "\n"); log.flush()
    if not ok: break
log.write("%s %s\n" % (time.strftime("%H:%M:%S"), "ALL DONE" if ok else "STOPPED")); log.close(); sys.exit(0 if ok else 1)
