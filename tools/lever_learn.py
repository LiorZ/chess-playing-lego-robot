"""lever_learn.py [minutes]: the gantry stands in the watching position with the handle DOWN (frames/lever_new_down.jpg was taken there).
Looks once a second; when the handle area has changed and then holds still for three pictures, that picture is saved as
frames/lever_new_up.jpg (the handle lifted by the human). Nothing moves."""
import sys, os, time, cv2, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from csicam import Cam
AREA = (250, 400, 640, 715)          # x0, y0, x1, y1 around the handle in the whole-view picture
limit = float(sys.argv[1]) * 60 if len(sys.argv) > 1 else 1200.0
def part(f): x0, y0, x1, y1 = AREA; return cv2.GaussianBlur(cv2.cvtColor(f[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY), (0, 0), 2).astype(np.float32)
cam = Cam(zoom=1.0); ref = part(cam.grab(0.5)); cv2.imwrite("frames/lever_learn_start.jpg", cam.grab(0.1)); prev = ref; still = 0; t0 = time.time(); n = 0
print(time.strftime("%H:%M:%S"), "watching for the handle to be lifted", flush=True)
while time.time() - t0 < limit:
    t = time.time(); f = cam.grab(0.0); p = part(f); d_ref = float(np.abs(p - ref).mean()); d_prev = float(np.abs(p - prev).mean()); prev = p; n += 1
    still = still + 1 if (d_ref > 10.0 and d_prev < 2.5) else 0
    if n % 20 == 0 or d_ref > 10.0: print(time.strftime("%H:%M:%S"), "change from start %.1f, from last picture %.1f" % (d_ref, d_prev), flush=True)
    if still >= 3:
        cv2.imwrite("frames/lever_new_up.jpg", f, [cv2.IMWRITE_JPEG_QUALITY, 92]); print(time.strftime("%H:%M:%S"), "SAVED frames/lever_new_up.jpg", flush=True); break
    time.sleep(max(0.0, 1.0 - (time.time() - t)))
else: print(time.strftime("%H:%M:%S"), "time limit reached, nothing saved", flush=True)
cam.close(); os._exit(0)
