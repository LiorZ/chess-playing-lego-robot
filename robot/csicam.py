"""Camera Module 3 (imx708) on the ribbon connector, looking straight down from the gantry. Frames as OpenCV BGR arrays, 1280 x 720.
Same interface as usbcam.Cam (the USB webcam it replaced on 2026-12-04). The sensor sees more than the webcam did, so only the
middle part of its picture is used (ZOOM), which gives the same picture scale as before: one board square is about 295 px."""
import time, cv2, numpy as np
from picamera2 import Picamera2

SENSOR = (4608, 2592)
VIEW_SHIFT = 1.0         # since 2026-12-11. The turned camera does not look straight down: it is tilted about 10 degrees toward the basket (that is what lets it see the turn lever), so the point straight below the lens lies well above the middle of what the sensor sees. At normal zoom only part of the sensor picture is used anyway: with 1.0 that part is taken from the edge nearest to "straight below" instead of from the middle (0 = middle). The point straight below the lens then shows about 85 px above the middle of the picture (see NADIR in mover.py) instead of 255 px. At zoom 1 (whole sensor) there is nothing to shift.
TURNED = True            # since 2026-12-05 the camera is mounted turned half round (lens toward the basket side of the carriage, so it also sees the turn lever). Every frame is turned back here, so pictures read as before: top = front of the board, left = the h-file side
ZOOM = 1.475             # the middle 1/ZOOM of the sensor picture is used, in both directions
LENS = 5.0               # fixed focus (dioptres = 1 / distance in metres): sharpest on the board at this setting (the board is about 16 cm below the lens). Fixed, so the scale never changes

def crop_for(z):
    """the part of the sensor picture used at zoom z: (x, y, width, height) in sensor pixels"""
    cw, ch = int(SENSOR[0] / z), int(SENSOR[1] / z); free = SENSOR[1] - ch
    y = int(round(free * (0.5 + 0.5 * VIEW_SHIFT * (1 if TURNED else -1))))      # the sensor picture is upside down when TURNED: the top of the turned picture is the bottom of the sensor
    return ((SENSOR[0] - cw) // 2, min(max(y, 0), free), cw, ch)
def principal_point(z=None, h=720):
    """where the lens axis shows in the (turned) picture at zoom z: the middle, moved down by the view shift"""
    z = float(z or ZOOM); ch = int(SENSOR[1] / z); free = SENSOR[1] - ch; return 640.0, h / 2.0 + (0.5 * VIEW_SHIFT * free) / ch * h

class Cam:
    def __init__(self, w=1280, h=720, zoom=None, lens=None, warmup=1.2, **_ignored):
        self.zoom = float(zoom or ZOOM); self.low = False; self.crop = crop_for(self.zoom)
        self.p = Picamera2()
        cfg = self.p.create_video_configuration(main={"size": (w, h), "format": "RGB888"}, sensor={"output_size": (2304, 1296), "bit_depth": 10}, buffer_count=2,
                                                controls={"ScalerCrop": self.crop, "AfMode": 0, "LensPosition": float(LENS if lens is None else lens), "FrameRate": 30})
        self.p.configure(cfg); self.p.start(); time.sleep(warmup)            # let the exposure settle
    def set_zoom(self, z):
        """change how much of the sensor picture is used (1 = everything the lens sees), for looking around; the scale changes with it"""
        if abs(float(z) - self.zoom) < 1e-6: return             # already there (the long-running worker sets it at the start of every step)
        self.zoom = float(z); self.crop = crop_for(self.zoom); self.p.set_controls({"ScalerCrop": self.crop}); time.sleep(0.5)
    def low_light(self, on=True):
        """let the exposure run up to a fifth of a second (for watching the handle in a dim room; too slow for looking at the board between moves)"""
        if bool(on) == self.low: return
        self.low = bool(on); self.p.set_controls({"FrameDurationLimits": (33333, 200000) if on else (33333, 33333)}); time.sleep(0.8)
    def set_lens(self, lens): self.p.set_controls({"AfMode": 0, "LensPosition": float(lens)}); time.sleep(0.6)
    def _frame(self):
        f = self.p.capture_array("main"); return f[::-1, ::-1] if TURNED else f
    def grab(self, settle=0.3):
        time.sleep(settle); self.p.capture_array("main"); return self._frame().copy()
    def grab_stable(self, max_wait=1.5, thr=0.9):
        """Wait until two consecutive frames match (gantry stopped shaking), then return (frame, waited_s, diff)."""
        t0 = time.time(); self.p.capture_array("main")
        prev = self._frame(); ps = cv2.resize(cv2.cvtColor(prev, cv2.COLOR_BGR2GRAY), (160, 90)).astype(np.float32)
        while True:
            cur = self._frame(); cs = cv2.resize(cv2.cvtColor(cur, cv2.COLOR_BGR2GRAY), (160, 90)).astype(np.float32)
            d = float(np.abs(cs - ps).mean())
            if d < thr or time.time() - t0 > max_wait: return cur.copy(), round(time.time() - t0, 2), round(d, 2)
            ps = cs
    def close(self):
        try: self.p.stop(); self.p.close()
        except Exception: pass
