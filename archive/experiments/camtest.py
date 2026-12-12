import sys, os, json, cv2, time, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import grid
from csicam import Cam
cam = Cam(zoom=float(sys.argv[1]) if len(sys.argv) > 1 else None)
for lens in (4.5, 5.5, 6.0, 6.5, 7.0, 8.0):
    cam.set_lens(lens); f, w, d = cam.grab_stable(thr=2.0); g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
    print("lens %.1f sharp %.0f" % (lens, cv2.Laplacian(g, cv2.CV_32F).var()), flush=True)
cam.set_lens(6.5); f, w, d = cam.grab_stable(thr=2.0); cv2.imwrite("frames/camtest.jpg", f)
fit = grid.find_board(f, prior=False)
print(dict(refined=bool(fit["refined"]), rms=fit["rms"], Ploc=fit.get("Ploc"), centre=fit.get("centre"), shape=f.shape), flush=True)
cam.close(); os._exit(0)
