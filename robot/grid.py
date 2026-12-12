"""Find the chessboard grid in one frame of the gantry camera (1280x720, one square is about 295 px).
Returns where the lines between squares are, how the grid is tilted, and which cells are board squares."""
import math, cv2, numpy as np

P_NOM = 295.0          # one board square in full-resolution pixels (camera height is fixed)
S = 0.5                # all work is done at half resolution

def _tilt(g, m):
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3); gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3); mag = np.hypot(gx, gy)
    sel = m & (mag > np.percentile(mag[m], 94))
    if sel.sum() < 200: return 0.0
    ang = np.arctan2(gy[sel], gx[sel]); w = mag[sel]
    return math.degrees(math.atan2(float((w * np.sin(4 * ang)).sum()), float((w * np.cos(4 * ang)).sum())) / 4.0)

def _lines(profile, valid, P, prior=None, win=None):
    """positions of the grid lines in a 1-D edge profile with known period P (half-res px). Returns (positions, strength, phase)"""
    n = len(profile); k = cv2.getGaussianKernel(9, 2.0).ravel(); p = np.convolve(profile, k, "same")
    base = float(np.median(p[valid])) + 1e-6
    phases = np.arange(0.0, P, 0.5); best = (-1.0, 0.0)
    for ph in phases:
        if prior is not None and abs(((ph - prior + P / 2) % P) - P / 2) > win: continue
        idx = np.round(np.arange(ph, n - 1, P)).astype(int); idx = idx[valid[idx]]
        if len(idx) == 0: continue
        sc = float(np.mean(np.minimum(p[idx], 12 * base)))          # clip so one very strong edge cannot carry the comb alone
        if sc > best[0]: best = (sc, ph)
    ph = best[1]; out = []
    for c in np.arange(ph, n - 1, P):
        lo, hi = int(max(c - 9, 1)), int(min(c + 10, n - 1))
        if hi - lo < 6: continue
        j = lo + int(np.argmax(p[lo:hi])); h = float(p[j])
        if not valid[j] or h < 3.0 * base: continue
        w3 = p[j - 1:j + 2]; den = float(w3[0] - 2 * w3[1] + w3[2])
        sub = j + (0.5 * float(w3[0] - w3[2]) / den if abs(den) > 1e-9 else 0.0)
        out.append((sub, h / base))
    return out, best[0] / base, ph

def find_grid(img, mask=None, P=P_NOM, prior=None, win=70.0):
    """img: BGR 1280x720. mask: uint8 full-res, 255 where the board can be seen (None = everywhere).
    prior: (x, y) where a grid line is expected (full-res px); the search then stays within +-win px of it.
    Returns dict: theta (deg), M (2x3, full-res pixel -> deskewed full-res), xs / ys (deskewed full-res positions of the vertical /
    horizontal lines), phase_x / phase_y (line position modulo P), strength, and the deskewed half-res gray image."""
    h0, w0 = img.shape[:2]
    g = cv2.GaussianBlur(cv2.cvtColor(cv2.resize(img, None, fx=S, fy=S, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY), (5, 5), 0).astype(np.float32)
    h, w = g.shape
    m = np.ones((h, w), bool) if mask is None else (cv2.resize(mask, (w, h), interpolation=cv2.INTER_NEAREST) > 0)
    theta = _tilt(g, m); Ph = P * S; cands = []
    for ang in ((theta, -theta) if abs(theta) > 0.15 else (theta,)):
        M = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), ang, 1.0)
        gd = cv2.warpAffine(g, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        md = cv2.warpAffine(m.astype(np.uint8), M, (w, h), flags=cv2.INTER_NEAREST) > 0
        dx = np.abs(cv2.Sobel(gd, cv2.CV_32F, 1, 0, ksize=3)) * md; dy = np.abs(cv2.Sobel(gd, cv2.CV_32F, 0, 1, ksize=3)) * md
        cx = md.sum(0); cy = md.sum(1)
        px = dx.sum(0) / np.maximum(cx, 1); py = dy.sum(1) / np.maximum(cy, 1)
        lx, sx, phx = _lines(px, cx > 0.35 * h, Ph, None if prior is None else prior[0] * S, win * S); ly, sy, phy = _lines(py, cy > 0.35 * w, Ph, None if prior is None else prior[1] * S, win * S)
        cands.append((sx + sy, ang, M, gd, md, lx, ly, phx, phy, sx, sy))
    _, ang, M, gd, md, lx, ly, phx, phy, sx, sy = max(cands, key=lambda t: t[0])
    def refine(lines, ph):                                    # one common phase from all detected lines (period fixed)
        if not lines: return ph, []
        pos = np.array([l[0] for l in lines]); wt = np.array([l[1] for l in lines]); k = np.round((pos - ph) / Ph)
        ph2 = float(np.sum(wt * (pos - k * Ph)) / np.sum(wt)); return ph2, pos
    phx, posx = refine(lx, phx); phy, posy = refine(ly, phy)
    Mf = M.copy(); Mf[:, 2] /= S
    return dict(theta=round(ang, 2), M=Mf, P=P, phase_x=(phx / S) % P, phase_y=(phy / S) % P, n_lines=(len(lx), len(ly)),
                strength=(round(sx, 1), round(sy, 1)), xs=[float(v) / S for v in posx], ys=[float(v) / S for v in posy], gd=gd, md=md)

def cell_stats(fit, img):
    """For every lattice cell that is at least partly in view: (i, j, x0, y0, visible_fraction, mean gray, texture, saturation).
    i counts columns to the right, j counts rows downward, both from the first line position >= -P (deskewed full-res coords)."""
    P = fit["P"]; h0, w0 = img.shape[:2]
    des = cv2.warpAffine(img, fit["M"], (w0, h0), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    md = cv2.resize(fit["md"].astype(np.uint8), (w0, h0), interpolation=cv2.INTER_NEAREST) > 0
    hsv = cv2.cvtColor(des, cv2.COLOR_BGR2HSV); gray = cv2.cvtColor(des, cv2.COLOR_BGR2GRAY).astype(np.float32)
    lap = np.abs(cv2.Laplacian(cv2.GaussianBlur(gray, (5, 5), 0), cv2.CV_32F, ksize=3))
    x_first = fit["phase_x"] - P; y_first = fit["phase_y"] - P; cells = []
    ni = int(math.ceil((w0 - x_first) / P)); nj = int(math.ceil((h0 - y_first) / P))
    for j in range(nj):
        for i in range(ni):
            x0 = x_first + i * P; y0 = y_first + j * P
            xa, xb = max(x0, 0), min(x0 + P, w0); ya, yb = max(y0, 0), min(y0 + P, h0)
            if xb - xa < 30 or yb - ya < 30: continue
            vis = (xb - xa) * (yb - ya) / (P * P)
            ix0, ix1 = int(xa + 0.18 * (xb - xa)), int(xb - 0.18 * (xb - xa)); iy0, iy1 = int(ya + 0.18 * (yb - ya)), int(yb - 0.18 * (yb - ya))
            mk = md[iy0:iy1, ix0:ix1]
            if mk.mean() < 0.6: cells.append(dict(i=i, j=j, x0=x0, y0=y0, vis=round(vis, 2), hidden=True)); continue
            gg = gray[iy0:iy1, ix0:ix1][mk]; ss = hsv[iy0:iy1, ix0:ix1, 1][mk]; ll = lap[iy0:iy1, ix0:ix1][mk]
            cells.append(dict(i=i, j=j, x0=x0, y0=y0, vis=round(vis, 2), hidden=False, mean=round(float(gg.mean()), 1), p10=round(float(np.percentile(gg, 10)), 1),
                              p90=round(float(np.percentile(gg, 90)), 1), tex=round(float(ll.mean()), 2), sat=round(float(ss.mean()), 1)))
    return cells, des

def classify_cells(cells, img_gray_levels=None):
    """Label each visible lattice cell 'W' (white square), 'K' (black square), 'G' (grey plate around the board) or 'o' (anything else).
    Brightness is judged relative to the brightest and darkest cells in the same frame, because the camera sets its own exposure."""
    vis = [c for c in cells if not c["hidden"]]
    if not vis: return {}
    means = np.array([c["mean"] for c in vis]); hi = float(np.percentile(means, 92)); lo = float(np.percentile(means, 8))
    if hi - lo < 60: hi, lo = max(hi, 200.0), min(lo, 40.0)          # frame without both colours in it: fall back to typical levels
    out = {}
    for c in vis:
        m = (c["mean"] - lo) / (hi - lo); spread = (c["p90"] - c["p10"]) / (hi - lo)
        m10 = (c["p10"] - lo) / (hi - lo); m90 = (c["p90"] - lo) / (hi - lo)
        if m > 0.78 and spread < 0.22: lab = "W"
        elif m < 0.22 and spread < 0.30: lab = "K"
        elif 0.2 < m < 0.75 and m10 > 0.10 and m90 < 0.80: lab = "G"            # mid-grey all over: the studded plate around the board
        else: lab = "o"
        out[(c["i"], c["j"])] = lab; c["label"] = lab; c["m"] = round(m, 2)
    return out

def label_rows(cells):
    """text picture of the cell labels, one string per lattice row (top to bottom); '.' = not visible enough"""
    if not cells: return []
    ni = max(c["i"] for c in cells) + 1; nj = max(c["j"] for c in cells) + 1; rows = [["."] * ni for _ in range(nj)]
    for c in cells:
        if not c["hidden"] and c["vis"] >= 0.2: rows[c["j"]][c["i"]] = c.get("label", "?")
    return ["".join(r) for r in rows]

# ------------------------------------------------------------------------------------------------------------------------------
# Exact board geometry. The camera is not perfectly square to the board (the picture scale changes by a few percent across the
# travel and from the top to the bottom of one picture), so a rigid grid is only the starting point: the lines are then measured
# piece by piece and a full perspective map  (column line k, row line m) -> picture  is fitted to them.
XC, YC = 640.0, 360.0          # picture centre: line (0, 0) of the grid is the crossing nearest to it

def to_img(H, u, v):
    p = H @ np.array([u, v, 1.0]); return float(p[0] / p[2]), float(p[1] / p[2])

def _wrap(v, P): return ((v + P / 2.0) % P) - P / 2.0

def _measure(dxh, dyh, H, ks, ms, win):
    """measure short pieces of the grid lines near where H says they are. Returns ([(x, y, k)], [(x, y, m)]) in full-res px"""
    h, w = dxh.shape; mv = []; mh = []
    def peak(prof, wide):
        if len(prof) < 7: return None
        p = np.convolve(prof, [0.25, 0.5, 0.25], "same"); j = int(np.argmax(p[1:-1])) + 1
        if j <= 1 or j >= len(p) - 2: return None
        base = float(np.median(wide)) + 0.5
        if p[j] < 3.5 * base: return None
        den = float(p[j - 1] - 2 * p[j] + p[j + 1]); return j + (0.5 * float(p[j - 1] - p[j + 1]) / den if abs(den) > 1e-9 else 0.0)
    for k in ks:                                              # vertical lines, one measurement per row of squares
        for m in range(min(ms) - 1, max(ms) + 1):
            xa, ya = to_img(H, k, m); xb, yb = to_img(H, k, m + 1); xp, yp = to_img(H, k, m + 0.5); Pl = abs(yb - ya)
            y0 = int(round((yp - 0.33 * Pl) * S)); y1 = int(round((yp + 0.33 * Pl) * S)); y0 = max(y0, 0); y1 = min(y1, h)
            x0 = int(round((xp - win) * S)); x1 = int(round((xp + win) * S)) + 1
            if y1 - y0 < 30 or x0 < 1 or x1 > w - 1: continue
            band = dxh[y0:y1]; s = peak(band[:, x0:x1].mean(0), band[:, max(x0 - 45, 0):min(x1 + 45, w)].mean(0))
            if s is not None: mv.append(((x0 + s) / S, (y0 + y1) / 2.0 / S, k))
    for m in ms:                                              # horizontal lines, one measurement per column of squares
        for k in range(min(ks) - 1, max(ks) + 1):
            xa, ya = to_img(H, k, m); xb, yb = to_img(H, k + 1, m); xp, yp = to_img(H, k + 0.5, m); Pl = abs(xb - xa)
            x0 = int(round((xp - 0.33 * Pl) * S)); x1 = int(round((xp + 0.33 * Pl) * S)); x0 = max(x0, 0); x1 = min(x1, w)
            y0 = int(round((yp - win) * S)); y1 = int(round((yp + win) * S)) + 1
            if x1 - x0 < 30 or y0 < 1 or y1 > h - 1: continue
            band = dyh[:, x0:x1]; s = peak(band[y0:y1].mean(1), band[max(y0 - 45, 0):min(y1 + 45, h)].mean(1))
            if s is not None: mh.append(((x0 + x1) / 2.0 / S, (y0 + s) / S, m))
    return mv, mh

def _fit_H(mv, mh, lam=0.05):
    """least-squares perspective map from the line measurements; None when there are too few of them"""
    if len(set(k for _, _, k in mv)) < 3 or len(mv) < 5 or len(set(m for _, _, m in mh)) < 2 or len(mh) < 4: return None, None
    SC = 640.0; T = np.array([[1 / SC, 0, -XC / SC], [0, 1 / SC, -YC / SC], [0, 0, 1.0]])
    keep_v = list(mv); keep_h = list(mh); G = None
    for it in range(3):
        rows = []; rhs = []
        for x, y, k in keep_v: xn, yn = (x - XC) / SC, (y - YC) / SC; rows.append([xn, yn, 1, 0, 0, 0, -k * xn, -k * yn]); rhs.append(k)
        for x, y, m in keep_h: xn, yn = (x - XC) / SC, (y - YC) / SC; rows.append([0, 0, 0, xn, yn, 1, -m * xn, -m * yn]); rhs.append(m)
        rows.append([0, 0, 0, 0, 0, 0, lam, 0]); rhs.append(0); rows.append([0, 0, 0, 0, 0, 0, 0, lam]); rhs.append(0)
        hsol = np.linalg.lstsq(np.array(rows, float), np.array(rhs, float), rcond=None)[0]
        G = np.array([[hsol[0], hsol[1], hsol[2]], [hsol[3], hsol[4], hsol[5]], [hsol[6], hsol[7], 1.0]]) @ T
        def res(pts, row):
            out = []
            for x, y, n in pts: q = G @ np.array([x, y, 1.0]); out.append((q[row] / q[2] - n) * P_NOM)
            return np.array(out)
        rv = res(mv, 0); rh = res(mh, 1)
        nv = [p for p, r in zip(mv, rv) if abs(r) < 7]; nh = [p for p, r in zip(mh, rh) if abs(r) < 7]
        if len(set(k for _, _, k in nv)) < 3 or len(nv) < 5 or len(set(m for _, _, m in nh)) < 2 or len(nh) < 4: break
        if len(nv) == len(keep_v) and len(nh) == len(keep_h): keep_v, keep_h = nv, nh; break
        keep_v, keep_h = nv, nh
    rv = res(keep_v, 0); rh = res(keep_h, 1); rms = float(np.sqrt(np.mean(np.concatenate([rv, rh]) ** 2)))
    return np.linalg.inv(G), dict(rms=round(rms, 2), n=(len(keep_v), len(keep_h)), dropped=len(mv) + len(mh) - len(keep_v) - len(keep_h))

def find_board(img, prior=False, win=70.0):
    """The board grid in one picture, as a perspective map H: (k, m) -> picture px, where k counts the lines between columns and m the
    lines between rows, and line (0, 0) is the crossing nearest to the picture centre. prior=True: trust that the camera stopped within
    +-win px of where it should be (used during a sweep, so that the edges of pieces cannot be mistaken for the grid).
    Returns the dict of find_grid plus H, refined (bool), rms, centre (where crossing (0,0) is), P (local size of a square)."""
    fit = find_grid(img, prior=(prior if isinstance(prior, tuple) else (XC, YC)) if prior else None, win=win); P = fit["P"]      # prior may also be the picture point (x, y) where a crossing is expected
    xa = XC + _wrap(fit["phase_x"] - XC, P); ya = YC + _wrap(fit["phase_y"] - YC, P)
    Minv = np.vstack([cv2.invertAffineTransform(fit["M"]), [0, 0, 1.0]]); H = Minv @ np.array([[P, 0, xa], [0, P, ya], [0, 0, 1.0]])
    g = cv2.GaussianBlur(cv2.cvtColor(cv2.resize(img, None, fx=S, fy=S, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY), (5, 5), 0).astype(np.float32)
    dxh = np.abs(cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)); dyh = np.abs(cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3))
    info = None; refined = False; H0 = H; best = None
    for scale in (1.0, 0.96, 1.04, 0.92, 1.08):                # the camera height is not perfectly constant: try a few sizes of square
        Hs = Minv @ np.array([[P * scale, 0, xa], [0, P * scale, ya], [0, 0, 1.0]]); inf_s = None
        for ks, ms, w in (((-1, 0, 1), (-1, 0, 1), 22.0), ((-2, -1, 0, 1, 2), (-1, 0, 1), 13.0), ((-2, -1, 0, 1, 2), (-1, 0, 1), 10.0)):
            mv, mh = _measure(dxh, dyh, Hs, ks, ms, w); Hn, inf = _fit_H(mv, mh)
            if Hn is None: break
            Hs = Hn; inf_s = inf
        if inf_s is not None:
            score = (sum(inf_s["n"]), -inf_s["rms"])
            if best is None or score > best[0]: best = (score, Hs, inf_s)
            if scale == 1.0 and sum(inf_s["n"]) >= 16: break   # the usual case: a good fit at the nominal size, no need to try others
    if best is not None: H, info, refined = best[1], best[2], True
    cx, cy = to_img(H, 0, 0); x1, y1 = to_img(H, 1, 0)
    fit.update(H=H, refined=refined, rms=info["rms"] if info else None, meas=info["n"] if info else (0, 0), centre=(cx, cy), Ploc=math.hypot(x1 - cx, y1 - cy))
    return fit

def cut_cell(gray, H, k, m, n=64, keep_out=None):
    """the square between column lines k, k+1 and row lines m, m+1 as an n x n picture, plus the mask of pixels that are really in the
    camera picture (and not inside keep_out = (x, y): the corner right of x and below y, where the gripper finger shows)"""
    src = np.float32([to_img(H, k, m), to_img(H, k + 1, m), to_img(H, k + 1, m + 1), to_img(H, k, m + 1)])
    dst = np.float32([[-0.5, -0.5], [n - 0.5, -0.5], [n - 0.5, n - 0.5], [-0.5, n - 0.5]])
    Tm = cv2.getPerspectiveTransform(dst, src)                # patch px -> picture px
    patch = cv2.warpPerspective(gray, Tm, (n, n), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    u, v = np.meshgrid(np.arange(n, dtype=np.float32), np.arange(n, dtype=np.float32)); den = Tm[2, 0] * u + Tm[2, 1] * v + Tm[2, 2]
    xr = (Tm[0, 0] * u + Tm[0, 1] * v + Tm[0, 2]) / den; yr = (Tm[1, 0] * u + Tm[1, 1] * v + Tm[1, 2]) / den; h, w = gray.shape[:2]
    ok = (xr >= 2) & (xr <= w - 3) & (yr >= 2) & (yr <= h - 3)
    if keep_out is not None: ok &= ~((xr > keep_out[0]) & (yr > keep_out[1]))
    return patch, ok

def look_at_cells(img, H, n=64, keep_out=None):
    """What every square in view looks like: dict (k, m) -> dict(vis, mean, p10, p90, tex, label). Labels: 'W' white square, 'K' black
    square, 'G' the grey studded plate around the board, 'o' anything else. Levels are relative to the brightest / darkest cells in view."""
    gray = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (0, 0), 1.8).astype(np.float32); out = {}
    for m in range(-2, 2):
        for k in range(-3, 3):
            patch, ok = cut_cell(gray, H, k, m, n, keep_out); ok[:5] = False; ok[-5:] = False; ok[:, :5] = False; ok[:, -5:] = False
            vis = float(ok.mean()) / ((n - 10) ** 2 / float(n * n))
            if vis < 0.08: continue
            inner = cv2.erode(ok.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0          # texture is measured away from the picture border
            if inner.sum() < 60: inner = ok
            px = patch[ok]; hp = np.abs(patch - cv2.GaussianBlur(patch, (0, 0), 3.0))[inner]
            out[(k, m)] = dict(vis=round(vis, 2), mean=float(px.mean()), p10=float(np.percentile(px, 10)), p90=float(np.percentile(px, 90)), tex=float(hp.mean()))
    if not out: return out
    means = np.array([c["mean"] for c in out.values()]); hi = float(np.percentile(means, 92)); lo = float(np.percentile(means, 8))
    if hi - lo < 60: hi, lo = max(hi, 200.0), min(lo, 40.0)
    for c in out.values():
        mm = (c["mean"] - lo) / (hi - lo); m10 = (c["p10"] - lo) / (hi - lo); m90 = (c["p90"] - lo) / (hi - lo); t = c["tex"] / (hi - lo) * 100
        c["m"] = round(mm, 2); c["t"] = round(t, 2)
        if mm > 0.75 and m90 - m10 < 0.25: c["label"] = "W"
        elif mm < 0.22 and m90 - m10 < 0.30: c["label"] = "K"
        elif 0.2 < mm < 0.75 and m10 > 0.08 and m90 < 0.82 and t >= 3.3: c["label"] = "G"      # mid-grey and bumpy (studs)
        else: c["label"] = "o"
    return out

def cell_rows(cells):
    """text picture of look_at_cells: one string per row of squares, columns k = -3..2"""
    return ["".join(cells[(k, m)]["label"] if (k, m) in cells else "." for k in range(-3, 3)) for m in range(-2, 2)]

def row_check(gray, H, m, v0=0.12, v1=0.88, thr=38.0):
    """Is the row of squares between row lines m and m+1 chessboard? On the board the squares left and right of every column line have
    opposite colours, and the order flips from one line to the next. Looks only at thin strips beside the three middle column lines,
    which stay visible when pieces stand on the squares. gray: blurred full-res grey picture.
    Returns dict(vis = how much of the row is in the picture, board = True / False / None when too little is visible)."""
    h, w = gray.shape[:2]; ya = to_img(H, 0, m)[1]; yb = to_img(H, 0, m + 1)[1]
    vis = max(0.0, min(yb, h) - max(ya, 0.0)) / max(yb - ya, 1.0); diffs = []
    for k in (-1, 0, 1):
        side_vals = []
        for side in (-1, 1):
            px = []
            for u in k + side * np.linspace(0.07, 0.20, 4):
                for v in m + np.linspace(v0, v1, 15):
                    x, y = to_img(H, u, v)
                    if 2 <= x < w - 2 and 2 <= y < h - 2: px.append(float(gray[int(y), int(x)]))
            side_vals.append(float(np.median(px)) if len(px) >= 10 else None)
        diffs.append(None if None in side_vals else side_vals[1] - side_vals[0])
    seen = [(k, d) for k, d in zip((-1, 0, 1), diffs) if d is not None]
    strong = [(k, d) for k, d in seen if abs(d) > thr]
    flips = [(1 if d > 0 else -1) * (1 if k % 2 == 0 else -1) for k, d in strong]
    board = None if len(seen) < 2 else (len(strong) >= 2 and abs(sum(flips)) == len(flips))
    return dict(vis=round(vis, 2), board=board, diffs=[None if d is None else round(d) for d in diffs])

def gray_of(img):
    """the blurred grey picture that the row, plate and square checks work on. Making it costs more than any of the checks, so a
    scan makes it once per camera picture and hands it to all of them (gray=...)."""
    return cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (0, 0), 1.8).astype(np.float32)

def rows_check(img, H, gray=None):
    """row_check for every row of squares that is at least partly in the picture: dict m -> result"""
    gray = gray_of(img) if gray is None else gray; out = {}
    for m in range(-3, 3):
        r = row_check(gray, H, m)
        if r["vis"] > 0.1 and r["board"] is not None: out[m] = r
    return out

def row_grey(img, H, m, gray=None):
    """What the row of squares between row lines m and m+1 is made of: (share of mid-grey, of dark, of bright pixels), or None when too
    little of it is in the picture. The plate around the board is nearly all mid-grey (0.93 to 1.0 measured 2026-12-11); a row of squares
    with pieces is black and white with some shadow (0.03 to 0.48 mid-grey)."""
    gray = gray_of(img) if gray is None else gray; h, w = gray.shape
    white = float(np.percentile(gray, 95)); vals = []
    for u in np.linspace(-1.9, 1.9, 60):
        for v in m + np.linspace(0.08, 0.92, 24):
            x, y = to_img(H, u, v)
            if 2 <= x < w - 2 and 2 <= y < h - 2: vals.append(float(gray[int(y), int(x)]))
    if len(vals) < 150: return None
    vals = np.array(vals)
    return round(float(((vals > 0.22 * white) & (vals < 0.80 * white)).mean()), 2), round(float((vals <= 0.22 * white).mean()), 2), round(float((vals >= 0.80 * white).mean()), 2)

def plate_strip(img, H, m, gray=None):
    """Is the strip just below row line m the grey plate around the board? There almost everything is mid-grey, while on the board a
    strip like that is made of white and black squares (and pieces). Returns (verdict, share of mid-grey pixels)."""
    gray = gray_of(img) if gray is None else gray; h, w = gray.shape
    white = float(np.percentile(gray, 95)); vals = []
    for u in np.linspace(-1.9, 1.9, 40):
        for v in m + np.linspace(0.06, 0.24, 6):
            x, y = to_img(H, u, v)
            if 2 <= x < w - 2 and 2 <= y < h - 2: vals.append(float(gray[int(y), int(x)]))
    if len(vals) < 100: return None, 0.0
    vals = np.array(vals); share = float(((vals > 0.22 * white) & (vals < 0.80 * white)).mean())
    return share >= 0.5, round(share, 2)

def plate_col(img, H, k):
    """Like plate_strip, for the strip just left of column line k: is it the grey plate beside the board? Returns (verdict, share of mid-grey pixels)."""
    gray = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (0, 0), 1.8).astype(np.float32); h, w = gray.shape
    white = float(np.percentile(gray, 95)); vals = []
    for v in np.linspace(-1.2, 1.2, 40):
        for u in k - np.linspace(0.06, 0.24, 6):
            x, y = to_img(H, u, v)
            if 2 <= x < w - 2 and 2 <= y < h - 2: vals.append(float(gray[int(y), int(x)]))
    if len(vals) < 100: return None, 0.0
    vals = np.array(vals); share = float(((vals > 0.22 * white) & (vals < 0.80 * white)).mean())
    return share >= 0.5, round(share, 2)

def col_check(img, H, k, thr=38.0):
    """Like row_check, for the column of squares between column lines k and k+1: True when the squares above and below the row lines
    in that column have opposite colours in a chessboard pattern, False when they do not (beside the board), None when too little is seen."""
    gray = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (0, 0), 1.8).astype(np.float32); h, w = gray.shape; seen = []
    for m in (-1, 0, 1):
        vals = []
        for side in (-1, 1):
            px = []
            for v in m + side * np.linspace(0.07, 0.20, 4):
                for u in k + np.linspace(0.12, 0.88, 15):
                    x, y = to_img(H, u, v)
                    if 2 <= x < w - 2 and 2 <= y < h - 2: px.append(float(gray[int(y), int(x)]))
            vals.append(float(np.median(px)) if len(px) >= 10 else None)
        if None not in vals: seen.append((m, vals[1] - vals[0]))
    if len(seen) < 2: return None
    strong = [(m, d) for m, d in seen if abs(d) > thr]; flips = [(1 if d > 0 else -1) * (1 if m % 2 == 0 else -1) for m, d in strong]
    return len(strong) >= 2 and abs(sum(flips)) == len(flips)
