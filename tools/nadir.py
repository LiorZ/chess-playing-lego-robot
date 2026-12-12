"""nadir.py FILE...: where is "straight below the lens" in the camera's picture? From the board grid in a stored 1280 x 720 picture
(normal zoom) and the lens focal length: camera tilt, height above the board, and the picture point straight below the lens."""
import sys, os, json, cv2, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import grid, boardscan as bs
F = 4.74 / 0.0014 * 1280.0 / (4608.0 / 1.475)        # focal length in picture px: 4.74 mm lens, 1.4 um sensor pixels, the middle 1/1.475 of 4608 px shown as 1280 px
import csicam
PX, PY = csicam.principal_point()
K = np.array([[F, 0, PX], [0, F, PY], [0, 0, 1.0]])
def pose(H):
    M = np.linalg.inv(K) @ H; lam = 2.0 / (np.linalg.norm(M[:, 0]) + np.linalg.norm(M[:, 1])); r1, r2, t = lam * M[:, 0], lam * M[:, 1], lam * M[:, 2]
    if t[2] < 0: r1, r2, t = -r1, -r2, -t
    r3 = np.cross(r1, r2); C = -np.array([r1 @ t, r2 @ t, r3 @ t]); q = H @ np.array([C[0], C[1], 1.0]); n = q[:2] / q[2]
    return dict(nadir_px=[round(float(n[0]), 1), round(float(n[1]), 1)], height_mm=round(abs(float(C[2])) * 32.0, 1), tilt_deg=round(float(np.degrees(np.arccos(min(1.0, abs(r3[2]))))), 2), ratio=round(float(np.linalg.norm(M[:, 0]) / np.linalg.norm(M[:, 1])), 3), ortho=round(float(r1 @ r2), 3))
if __name__ == "__main__":
    for f in sys.argv[1:]:
        frame = cv2.imread(f); fit = grid.find_board(frame, prior=False)
        print(f, "grid seen:", bool(bs.board_seen(fit)), json.dumps(pose(fit["H"])) if bs.board_seen(fit) else "", "F %.0f" % F, flush=True)
