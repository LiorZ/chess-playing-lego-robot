"""snap.py [name] [zoom]: one picture from where the camera is, nothing moves."""
import sys, os, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from csicam import Cam
name = sys.argv[1] if len(sys.argv) > 1 else "snap"; zoom = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0
cam = Cam(zoom=zoom); f, w, d = cam.grab_stable(thr=2.0); cam.close(); cv2.imwrite(os.path.expanduser("~/chessbot/frames/%s.jpg" % name), f, [cv2.IMWRITE_JPEG_QUALITY, 90]); print("saved", name, w, d)
os._exit(0)
