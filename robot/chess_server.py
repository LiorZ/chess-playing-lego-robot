#!/usr/bin/env python3
"""chess_server.py - the chess robot as one service: the game flow and the web interface.

Started at power-up (systemd unit chess-robot.service). No model of any kind is involved: rules from python-chess, moves from the
Stockfish engine, and everything the robot sees is plain picture arithmetic (boardscan.py, mover.py, lever.py).

Game flow (the robot plays BLACK):
  * At power-up the arm goes to the turn handle behind the h8 corner and a NEW GAME is assumed. The robot waits for the handle to
    be lifted: handle UP = the robot's turn, handle DOWN = the human's.
  * After a lift the robot scans the board and works out which legal white move was played, asks the engine for a reply, makes it,
    scans again to check the result, and presses the handle down.
  * If the board is not what it should be (fallen piece, unclear move, a robot move gone wrong) the robot does not play: it presses
    the handle and carries on from what it finds when the handle is lifted again.
  The hardware steps (home, scan, move, press, watch) are carried out by one separate program that stays running and keeps the
  motor board and the camera open (robot_worker.py); the service starts it, hands it one step at a time and starts it afresh if it
  stops answering, so a failing step cannot take the service down. If that program cannot be started, each step falls back to
  running as its own short program, as all of them did until 2026-12-12 (24 s slower per step).

Web interface (http://<robot>:8080): the board, who is playing, engine settings, new game / reset, and every game ever played
(kept in the SQLite database games.db) for review, move by move.

Engine strength. Level 20 = the engine's best move. Below 20 the robot weakens its play the way Stockfish's own "Skill Level" does
(search no deeper than 1 + level, then choose among the four best moves, the weaker the level the more often a lesser one) but with
the choice derived from the position instead of from the clock, so the same position and settings always give the same move.
Thinking "depth" is repeatable; thinking "seconds" depends on how far the engine gets in that time and is not.

Taking a piece: first the captured piece goes to the basket (capture.py: reverse grab, straight back over black's back rank), then
the robot makes its move, then it presses the handle. Where there is no free way to the basket the robot asks, with the handle and
on the web page, for the piece to be taken off by hand, checks that it is gone, and then makes its move.
NOT DONE YET: a robot pawn promoting (there is no spare queen to pick up); such a move is announced and left to the human.
"""
import os, sys, json, time, sqlite3, threading, subprocess, hashlib, traceback, queue
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import chess, chess.engine, chess.svg, chess.pgn

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "games.db"); SCAN_JSON = os.path.join(HERE, "scan_last.json"); CAL_JSON = os.path.join(HERE, "scan_cal.json")
PORT = int(os.environ.get("CHESS_PORT", "8080")); ENGINE = "/usr/games/stockfish"
NO_ROBOT = "--no-robot" in sys.argv          # web interface and database only (for trying the pages without the machine)
CAPTURES = True            # the robot may take pieces (capture.py puts the captured piece in the basket; where it finds no way there, the human is asked to take the piece off)
NAMES = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook", chess.QUEEN: "queen", chess.KING: "king"}
USE_WORKER = "--no-worker" not in sys.argv   # hardware steps through the long-running robot_worker.py (off: every step is its own program)
DEFAULTS = dict(skill="20", mode="depth", depth="12", seconds="2", white="Human", black="Robot (Stockfish)", event="Casual game", verify="full")
def version():
    """what is installed: the file VERSION that deploy.sh writes next to the programs (release number and git commit)"""
    try: return open(os.path.join(HERE, "VERSION")).read().strip()
    except Exception: return "unknown"

def boot_id():
    """a number that stays the same from power-up to power-down. (Until 2026-12-11 this was the kernel's boot time, but the Pi has no
    clock of its own: that time jumps by some seconds when the network sets the clock after start-up.)"""
    try: return int(open("/proc/sys/kernel/random/boot_id").read().strip().replace("-", "")[:12], 16)
    except Exception: pass
    try:
        for line in open("/proc/stat"):
            if line.startswith("btime"): return int(line.split()[1])
    except Exception: pass
    return 0
def now(): return time.strftime("%Y-%m-%d %H:%M:%S")

# ------------------------------------------------------------------------------------------------------------- database
def db():
    c = sqlite3.connect(DB, timeout=15); c.row_factory = sqlite3.Row; return c
def init_db():
    with db() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS games (id INTEGER PRIMARY KEY AUTOINCREMENT, started TEXT, ended TEXT, white TEXT, black TEXT, event TEXT,
            status TEXT, result TEXT, termination TEXT, boot INTEGER, skill INTEGER, mode TEXT, depth INTEGER, seconds REAL);
        CREATE TABLE IF NOT EXISTS moves (game_id INTEGER, ply INTEGER, uci TEXT, san TEXT, fen TEXT, by TEXT, at TEXT, think REAL, note TEXT, PRIMARY KEY (game_id, ply));
        CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, game_id INTEGER, at TEXT, text TEXT);
        """)
        for k, v in DEFAULTS.items(): c.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))
def settings():
    with db() as c: s = {r["key"]: r["value"] for r in c.execute("SELECT key, value FROM settings")}
    return dict(DEFAULTS, **s)
def set_settings(d):
    with db() as c:
        for k, v in d.items(): c.execute("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (k, str(v)))
def new_game(white=None, black=None, event=None):
    s = settings()
    with db() as c:
        cur = c.execute("INSERT INTO games (started, white, black, event, status, result, boot, skill, mode, depth, seconds) VALUES (?, ?, ?, ?, 'playing', '*', ?, ?, ?, ?, ?)",
                        (now(), white or s["white"], black or s["black"], event or s["event"], boot_id(), int(s["skill"]), s["mode"], int(s["depth"]), float(s["seconds"])))
        return cur.lastrowid
def game_row(gid):
    with db() as c: r = c.execute("SELECT * FROM games WHERE id = ?", (gid,)).fetchone()
    return dict(r) if r else None
def game_moves(gid):
    with db() as c: return [dict(r) for r in c.execute("SELECT * FROM moves WHERE game_id = ? ORDER BY ply", (gid,))]
def board_of(gid, ply=None):
    """the position of a stored game after `ply` half-moves (None = all of them), and the last move made"""
    b = chess.Board(); last = None
    for m in game_moves(gid):
        if ply is not None and m["ply"] > ply: break
        last = chess.Move.from_uci(m["uci"]); b.push(last)
    return b, last
def add_move(gid, board, mv, by, think=None, note=""):
    san = board.san(mv); board.push(mv)
    with db() as c: c.execute("INSERT OR REPLACE INTO moves (game_id, ply, uci, san, fen, by, at, think, note) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (gid, len(board.move_stack), mv.uci(), san, board.fen(), by, now(), think, note))
    return san
def close_game(gid, status, result="*", termination=""):
    with db() as c: c.execute("UPDATE games SET status = ?, result = ?, termination = ?, ended = ? WHERE id = ?", (status, result, termination, now(), gid))
def pgn_of(gid):
    g = game_row(gid); game = chess.pgn.Game(); game.headers.update(Event=g["event"] or "?", Site="LEGO chess robot", Date=(g["started"] or "")[:10].replace("-", "."), Round="-", White=g["white"] or "?", Black=g["black"] or "?", Result=g["result"] or "*")
    node = game
    for m in game_moves(gid): node = node.add_variation(chess.Move.from_uci(m["uci"]))
    return str(game) + "\n"

# ------------------------------------------------------------------------------------------------------------- what the robot is doing
STATE = dict(phase="starting", message="starting", handle="unknown", game_id=None, version=0, since=now())
LOCK = threading.Lock(); PENDING = {}                       # PENDING: what the web page asked for ("new": {...} or "reset": True), taken up by the game thread
def say(text, phase=None, handle=None):
    with LOCK:
        STATE["message"] = text; STATE["since"] = now(); STATE["version"] += 1
        if phase: STATE["phase"] = phase
        if handle: STATE["handle"] = handle
        gid = STATE["game_id"]
    print(time.strftime("%H:%M:%S"), text, flush=True)
    try:
        with db() as c: c.execute("INSERT INTO events (game_id, at, text) VALUES (?, ?, ?)", (gid, now(), text))
    except Exception: pass
def bump():
    with LOCK: STATE["version"] += 1
class Interrupt(Exception): pass
def check():
    if PENDING: raise Interrupt()

# ------------------------------------------------------------------------------------------------------------- the board as the camera gives it
def rc(sq): return chess.square_rank(sq), 7 - chess.square_file(sq)          # the robot's frame: row 0 = white's first rank, col 0 = the h-file
def board_map(board):
    m = [["."] * 8 for _ in range(8)]
    for sq, p in board.piece_map().items():
        r, c = rc(sq); m[r][c] = "w" if p.color == chess.WHITE else "b"
    return m
def differences(a, b):
    occ = [(r, c) for r in range(8) for c in range(8) if (a[r][c] == ".") != (b[r][c] == ".")]
    col = [(r, c) for r in range(8) for c in range(8) if a[r][c] != "." and b[r][c] != "." and a[r][c] != b[r][c]]
    return occ, col
def names(squares): return ", ".join(chess.square_name(chess.square(7 - c, r)) for r, c in squares) or "-"
def match_move(board, seen):
    """Which legal move turns `board` into what the scan saw? The squares that hold a piece must agree exactly; among those moves the
    one with the fewest colour disagreements wins, and it must win clearly. A pawn reaching the last rank is taken to become a queen."""
    best = []
    for mv in board.legal_moves:
        if mv.promotion and mv.promotion != chess.QUEEN: continue
        board.push(mv); occ, col = differences(board_map(board), seen); board.pop()
        if not occ: best.append((len(col), mv.uci(), mv))
    best.sort()
    if not best: return None, "no legal move gives this board"
    if len(best) > 1 and best[1][0] == best[0][0]: return None, "cannot tell between %s" % ", ".join(b[1] for b in best if b[0] == best[0][0])
    if best[0][0] > 2: return None, "%s fits where the pieces stand, but %d colours disagree" % (best[0][1], best[0][0])
    return best[0][2], ""

# ------------------------------------------------------------------------------------------------------------- hardware steps
class Worker:
    """robot_worker.py and the two pipes to it. One step at a time (only the game thread uses it)."""
    def __init__(self): self.p = None; self.q = None; self.failed = 0; self.started = 0.0
    def stale(self):
        """a program file is newer than the running hardware program, which read its code when it started: it is started afresh
        before the next step, so that a changed setting takes effect at the next step (22 s once) without restarting the service"""
        try: return max(os.path.getmtime(os.path.join(HERE, f)) for f in os.listdir(HERE) if f.endswith(".py")) > self.started
        except Exception: return False
    def alive(self): return self.p is not None and self.p.poll() is None
    def stop(self):
        p, self.p = self.p, None
        if p is None: return
        try: p.terminate(); p.wait(6)                         # it releases the motors when told to stop
        except Exception:
            try: p.kill()
            except Exception: pass
    def start(self):
        self.stop()
        p = subprocess.Popen([sys.executable, "-u", os.path.join(HERE, "robot_worker.py")], cwd=HERE, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", bufsize=1)
        q = queue.Queue()
        def pump():
            try:
                for line in p.stdout: q.put(line.rstrip("\n"))
            except Exception: pass
            q.put(None)                                       # the program has ended
        threading.Thread(target=pump, daemon=True).start(); self.p, self.q = p, q; self.started = time.time()
    def until(self, marker, timeout, sink, interruptible=False):
        """pass the program's lines on to sink until one starts with marker; returns that line, or "timeout" / "dead" / "interrupt" """
        t0 = time.time()
        while True:
            if interruptible and PENDING: return "interrupt"
            if time.time() - t0 > timeout: return "timeout"
            try: line = self.q.get(timeout=0.3)
            except queue.Empty: continue
            if line is None: return "dead"
            if line.startswith(marker): return line
            sink(line)
    def call(self, cmd, args, env, timeout, out, interruptible):
        """One step. Returns (exit code, how it ended), or None when the program could not be started at all (nothing was moved)."""
        with open(out, "w") as f:
            def sink(line): f.write(line + "\n"); f.flush()
            if self.alive() and self.stale(): sink("(program files have changed: starting the hardware program afresh)"); self.stop()
            if not self.alive():
                self.start(); r = self.until("@@READY", 120, sink)
                if not r.startswith("@@READY"): self.stop(); self.failed += 1; return None
                self.failed = 0
            try: self.p.stdin.write(json.dumps(dict(cmd=cmd, args=args, env=env or {})) + "\n"); self.p.stdin.flush()
            except Exception: self.stop(); self.failed += 1; return None
            r = self.until("@@DONE", timeout, sink, interruptible)
            if r in ("interrupt", "timeout", "dead"):
                self.stop(); sink({"interrupt": "stopped from the web page", "timeout": "timed out", "dead": "the hardware program stopped unexpectedly"}[r]); return (-9 if r != "dead" else 1), r
            try: return int(r.split()[1]), "done"
            except Exception: return 1, "done"
WORKER = Worker()

def run(args, env=None, timeout=600, tag="step", interruptible=False):
    """One hardware step, e.g. run(["lever.py", "press"]). Returns (exit code, the lines it printed). Through the worker when that is
    switched on and can be started; otherwise (and after the worker failed to start twice in a row) as the step's own program."""
    out = os.path.join(HERE, "last_%s.out" % tag)
    if USE_WORKER and WORKER.failed < 2:
        res = WORKER.call(args[0][:-3], args[1:], env, timeout, out, interruptible)
        if res is not None:
            if res[1] == "interrupt": raise Interrupt()
            return res[0], [l for l in open(out, errors="replace").read().splitlines() if " INFO " not in l]
        say("(the hardware program did not start: running this step as its own program)")
    return run_program(args, env, timeout, tag, interruptible)
def run_program(args, env=None, timeout=600, tag="step", interruptible=False):
    """the step as its own short program (the only way until 2026-12-12; now the fall-back)"""
    e = dict(os.environ); e.update(env or {}); out = os.path.join(HERE, "last_%s.out" % tag); t0 = time.time()
    with open(out, "w") as f:
        p = subprocess.Popen([sys.executable] + args, cwd=HERE, env=e, stdout=f, stderr=subprocess.STDOUT)
        while p.poll() is None:
            if (interruptible and PENDING) or time.time() - t0 > timeout:
                p.terminate()
                try: p.wait(5)
                except Exception: p.kill()
                if interruptible and PENDING: raise Interrupt()
                return -9, ["timed out"]
            time.sleep(0.3)
    text = [l for l in open(out, errors="replace").read().splitlines() if " INFO " not in l]
    return p.returncode, text
def have_cal():
    try: return json.load(open(CAL_JSON)).get("boot") == boot_id()
    except Exception: return False
def home():
    say("moving the arm to the turn handle", "homing")
    for attempt in range(2):
        code, text = run(["lever.py", "home"], timeout=240, tag="home")
        if code == 0:
            try: st = json.loads(text[-1])[0]
            except Exception: st = "unknown"
            with LOCK: STATE["handle"] = st
            return True
        say("could not reach the turn handle (%s)" % (text[-1] if text else "exit %s" % code))
    return False
def scan(end=None, only=None):
    """sweep the board; the 8 x 8 map of '.', 'w', 'b', or None. Right after power-up the board has to be found first: the arm leaves
    the handle corner for the middle of the board, and the scan program finds the board from there by camera.
    end="lever": finish next to the turn handle (for a scan that a press follows). only: a list of stops ("03", "13", ...): look at
    those only; the squares of the other stops are None in the map."""
    say("looking at the board" if not only else "looking at the squares of the move", "scanning"); extra = (["end=%s" % end] if end else []) + (["only=%s" % ",".join(only)] if only else [])
    if not have_cal():
        code, text = run(["toboard.py", "900", "700"], timeout=120, tag="toboard")
        if code != 0: say("could not move from the handle onto the board (%s)" % (text[-1] if text else code)); return None
    for attempt in range(2):
        t0 = time.time(); code, text = run(["boardscan.py", "scan"] + extra, timeout=300, tag="scan")
        if code == 0 and os.path.exists(SCAN_JSON) and os.path.getmtime(SCAN_JSON) >= t0 - 1:
            d = json.load(open(SCAN_JSON)); return [[{"empty": ".", "white": "w", "black": "b", None: None}[v] for v in row] for row in d["squares"]]
        say("the scan failed (%s)" % (text[-1] if text else "exit %s" % code))
    return None
def touched_squares(board, mv):
    """the squares a quiet robot move can have disturbed: where the piece stood, where it went, and every square it was carried over
    (the route is in what the move program printed). None for moves that reach further (captures, castling): those get a full scan."""
    if board.is_capture(mv) or board.is_castling(mv): return None
    sq = {rc(mv.from_square), rc(mv.to_square)}
    try:
        res = json.loads([l for l in open(os.path.join(HERE, "last_move.out"), errors="replace").read().splitlines() if l.startswith("{")][-1])
        if res.get("src") != list(rc(mv.from_square)) or res.get("dst") != list(rc(mv.to_square)): return None
        sq |= {tuple(p) for p in res.get("path", [])}
    except Exception: return None
    return sq
def check_scan(board, mv, moved_ok):
    """The scan after the robot's own move, followed by a press. With the setting verify = "touched" and a quiet move that the move
    program reported as done, only the stops that hold the squares the move touched are looked at, and the rest of the board is taken
    as it was. If those squares are not as they should be, or anything else is unclear, the whole board is scanned after all."""
    after = board.copy(); after.push(mv); want = board_map(after); sq = touched_squares(board, mv) if (moved_ok and settings().get("verify") == "touched") else None
    if sq:
        seen = scan(end="lever", only=sorted({"%d%d" % (c // 4, r // 2) for r, c in sq}))
        if seen is not None:
            full = [[want[r][c] if seen[r][c] is None else seen[r][c] for c in range(8)] for r in range(8)]
            if not differences(want, full)[0]: return full
            say("(those squares are not as expected: looking at the whole board)")
    return scan(end="lever")
def press():
    say("pressing the handle", "pressing")
    for attempt in range(2):
        code, text = run(["lever.py", "press"], timeout=180, tag="press")
        if code == 0:
            with LOCK: STATE["handle"] = "down"
            return True
        say("pressing the handle failed (%s)" % (text[-1] if text else "exit %s" % code))
    return False
def wait_up():
    while True:
        check(); code, text = run(["lever.py", "wait", "600"], timeout=700, tag="wait", interruptible=True)     # ten minutes at a time, for as long as it takes
        if code == 0:
            with LOCK: STATE["handle"] = "up"
            bump(); return
        if code != 4: time.sleep(5)
def carry(board, src, dst):
    (r1, c1), (r2, c2) = rc(src), rc(dst); kind = NAMES[board.piece_type_at(src)]
    for attempt in range(2):
        code, text = run(["mover.py", str(r1), str(c1), str(r2), str(c2), kind], env={"MOVER_FEN": board.board_fen()}, timeout=300, tag="move")
        if code == 0: return True, ""
        if code != 3: return False, (text[-1] if text else "exit %s" % code)
    return False, "the motor board did not start"
def captured_square(board, mv):
    """the square of the piece a move takes (beside the target square for a pawn taken in passing), or None"""
    if not board.is_capture(mv): return None
    return chess.square(chess.square_file(mv.to_square), chess.square_rank(mv.from_square)) if board.is_en_passant(mv) else mv.to_square
def make_move(board, mv):
    """The robot's move on the real board. Returns (how, text): how is "ok", "fail", or "remove" when a piece has to be taken and
    there is no free way to the basket for it (nothing was moved then)."""
    if mv.promotion: return "fail", "this move promotes a pawn, which the robot cannot do yet"
    cap = captured_square(board, mv); now_board = board
    if cap is not None:
        r, c = rc(cap); kind = NAMES[board.piece_type_at(cap)]
        say("taking the %s on %s to the basket" % (kind, chess.square_name(cap)), "moving")
        for attempt in range(2):
            code, text = run(["capture.py", str(r), str(c), kind], env={"MOVER_FEN": board.board_fen()}, timeout=480, tag="capture")
            if code != 3: break
        if code == 4: return "remove", ""
        if code != 0: return "fail", "taking the %s off %s: %s" % (kind, chess.square_name(cap), text[-1] if text else "exit %s" % code)
        now_board = board.copy(); now_board.remove_piece_at(cap); say("the %s is in the basket; now the move itself" % kind, "moving")
    return finish_move(now_board, mv)
def finish_move(board, mv):
    """the moving piece itself (and the rook when castling); board = the position with any captured piece already gone"""
    ok, why = carry(board, mv.from_square, mv.to_square)
    if ok and board.is_castling(mv):                          # then the rook, in the position with the king already moved
        b2 = board.copy(); king = b2.remove_piece_at(mv.from_square); b2.set_piece_at(mv.to_square, king)
        rank = chess.square_rank(mv.from_square); short = chess.square_file(mv.to_square) == 6
        ok, why = carry(b2, chess.square(7 if short else 0, rank), chess.square(5 if short else 3, rank))
    return ("ok" if ok else "fail"), why

# ------------------------------------------------------------------------------------------------------------- the engine
def choose(board, eng, s):
    """the robot's move for this position and these settings. Returns (move, note)."""
    level = max(0, min(20, int(float(s["skill"])))); depth = max(1, min(30, int(float(s["depth"])))); secs = max(0.1, min(120.0, float(s["seconds"])))
    quiet = [m for m in board.legal_moves if not (m.promotion or (board.is_capture(m) and not CAPTURES))]
    roots = None if (not quiet or len(quiet) == board.legal_moves.count()) else quiet        # the engine only looks at moves the robot can make itself (no promotions yet), unless there is no other
    if level >= 20:
        limit = chess.engine.Limit(depth=depth) if s["mode"] == "depth" else chess.engine.Limit(time=secs)
        info = eng.analyse(board, limit, root_moves=roots, game=object())      # game=object(): the engine starts every search with an empty memory
        return info["pv"][0], ""
    limit = chess.engine.Limit(depth=min(depth, 1 + level)) if s["mode"] == "depth" else chess.engine.Limit(time=secs, depth=1 + level)
    n = min(4, len(roots) if roots else board.legal_moves.count())
    lines = eng.analyse(board, limit, multipv=n, root_moves=roots, game=object())
    cand = [(l["score"].pov(board.turn).score(mate_score=30000), l["pv"][0]) for l in sorted(lines, key=lambda l: l.get("multipv", 1)) if l.get("pv")]
    top = cand[0][0]; delta = min(top - cand[-1][0], 100); weak = 120 - 2 * level; best = None; high = None
    seed = hashlib.sha256(("%s|%d" % (board.fen(), level)).encode()).digest()
    for i, (sc, mv) in enumerate(cand):                       # Stockfish's own weakening rule, with its random number replaced by one taken from the position
        r = int.from_bytes(seed[4 * i:4 * i + 4], "big"); push = (weak * (top - sc) + delta * (r % weak)) // 128
        if high is None or sc + push >= high: high, best = sc + push, mv
    return best, ("" if best == cand[0][1] else "level %d chose the engine's number %d move" % (level, [m for _, m in cand].index(best) + 1))

# ------------------------------------------------------------------------------------------------------------- the game
def finish(gid, board):
    o = board.outcome(claim_draw=False); res = board.result(claim_draw=False); term = o.termination.name.lower().replace("_", " ") if o else ""
    close_game(gid, "over", res, term); say("game over: %s (%s)" % (res, term), "over")

def play_game(gid, eng, fresh):
    board, _ = board_of(gid)
    with LOCK: STATE["game_id"] = gid
    bump(); seen = None; have_scan = False
    if fresh and not board.move_stack:
        say("new game: set up the pieces, play white's first move, then lift the handle", "human")
        wait_up(); seen = scan(); have_scan = True
    while not board.is_game_over(claim_draw=False):
        check()
        if seen is None and not have_scan: seen = scan()
        if seen is None:                                     # no picture of the board: wait for a person, then look again
            say("the board cannot be read: lift the handle to try again", "problem"); press(); wait_up(); seen = scan(); continue
        want = board_map(board); occ, col = differences(want, seen)
        if board.turn == chess.WHITE:
            if not have_scan:
                if occ: say("the board differs from the game on %s: put it right, or play white's move, then lift the handle" % names(occ), "problem")
                if not press(): say("the handle could not be pressed: lift it to go on", "problem")
                elif not occ:
                    taken = 16 - len(board.pieces(chess.PAWN, chess.WHITE) | board.pieces(chess.KNIGHT, chess.WHITE) | board.pieces(chess.BISHOP, chess.WHITE) | board.pieces(chess.ROOK, chess.WHITE) | board.pieces(chess.QUEEN, chess.WHITE) | board.pieces(chess.KING, chess.WHITE))
                    say("white to move: play, then lift the handle" + (". %d white pieces have been taken: please empty the basket when it fills up, the arm passes right above it" % taken if taken >= 4 else ""), "human")
                wait_up(); seen = scan(); have_scan = True; continue
            have_scan = False
            if not occ: say("the handle was lifted but no piece has moved", "human"); continue
            mv, why = match_move(board, seen)
            if mv is None: say("white's move is not clear (%s; changed squares: %s)" % (why, names(occ)), "problem"); continue
            san = add_move(gid, board, mv, "human"); say("white played %s" % san, "thinking")
        else:
            have_scan = False
            if occ:
                mv, why = match_move(board, seen)             # is it black's own move that already stands there (made before a restart, or by hand)?
                if mv is not None: san = add_move(gid, board, mv, "robot", None, "found on the board"); say("black's move %s already stands on the board" % san, "moving"); continue
                say("the board is not as it should be (%s): put it right, then lift the handle" % names(occ), "problem")
                press(); wait_up(); seen = scan(); continue
            s = settings(); say("thinking", "thinking"); t0 = time.time(); mv, note = choose(board, eng, s); think = round(time.time() - t0, 1); san = board.san(mv)
            say("black plays %s%s" % (san, " (%s)" % note if note else ""), "moving")
            how, why = make_move(board, mv); after = board.copy(); after.push(mv)
            if how == "remove":                               # a piece to take, and no free way to the basket: the human takes it off, the robot checks and then moves
                cap = captured_square(board, mv); gone = board.copy(); gone.remove_piece_at(cap); how = "fail"
                for attempt in range(3):
                    say("black plays %s: please take the white %s off %s (the robot cannot take it to the basket itself here), then lift the handle" % (san, NAMES[board.piece_type_at(cap)], chess.square_name(cap)), "problem")
                    press(); wait_up(); seen = scan()
                    if seen is None: continue
                    if not differences(board_map(after), seen)[0]: how = "ok"; note = (note + " " if note else "") + "made by hand"; break
                    if not differences(board_map(gone), seen)[0]: say("the %s is off the board; black makes its move %s" % (NAMES[board.piece_type_at(cap)], san), "moving"); how, why = finish_move(gone, mv); break
            ok = how == "ok"; seen = check_scan(board, mv, ok)
            if seen is not None and not differences(board_map(after), seen)[0]:      # the scan decides: every piece stands where it should after the move
                if not ok: say("(the move program reported: %s; the board is right, carrying on)" % why)
                add_move(gid, board, mv, "robot", think, note); bump(); continue
            while True:                                       # the move did not come out right: a person either finishes it or puts the pieces back
                bad = names(differences(board_map(after), seen)[0]) if seen is not None else "board not readable"
                say("black's move %s needs help (%s; squares: %s). Finish the move by hand or put the pieces back, then lift the handle" % (san, why or "pieces are not where they should be", bad), "problem")
                press(); wait_up(); seen = scan()
                if seen is None: continue
                if not differences(board_map(after), seen)[0]: add_move(gid, board, mv, "robot", think, (note + " " if note else "") + "finished by hand"); say("%s now stands on the board" % san); break
                if not differences(board_map(board), seen)[0]: say("the pieces are back as before the move: trying again"); break
                cap = captured_square(board, mv)
                if cap is not None:
                    gone = board.copy(); gone.remove_piece_at(cap)
                    if not differences(board_map(gone), seen)[0]:      # the taken piece is off the board, the move itself still to make
                        say("the captured piece is off the board: making the move %s" % san, "moving"); how, why = finish_move(gone, mv); seen = scan()
                        if seen is not None and not differences(board_map(after), seen)[0]: add_move(gid, board, mv, "robot", think, note); break
    finish(gid, board)

def robot_main():
    init = True; eng = None; gid = None; fresh = True
    with db() as c: last = c.execute("SELECT * FROM games WHERE status = 'playing' ORDER BY id DESC LIMIT 1").fetchone()
    if last and last["boot"] == boot_id(): gid = last["id"]; fresh = False            # the service was restarted, the machine was not: carry on with that game
    else:
        with db() as c: c.execute("UPDATE games SET status = 'unfinished', ended = ? WHERE status = 'playing'", (now(),))
        gid = new_game()
    while True:
        try:
            with LOCK: STATE["game_id"] = gid
            if eng is None: eng = chess.engine.SimpleEngine.popen_uci(ENGINE); eng.configure({"Threads": 1, "Hash": 16, "Skill Level": 20})
            g = game_row(gid)
            if g["status"] == "playing":
                if not home(): say("the arm could not reach the turn handle: move it there by hand (back left corner) and press Reset robot", "error"); raise Interrupt() if PENDING else TimeoutError()
                play_game(gid, eng, fresh)
            home()
            while True: check(); time.sleep(0.5)             # game over: wait for "new game"
        except Interrupt:
            cmd = dict(PENDING); PENDING.clear()
            if "new" in cmd:
                if game_row(gid)["status"] == "playing": close_game(gid, "unfinished")
                p = cmd["new"] or {}; gid = new_game(p.get("white"), p.get("black"), p.get("event")); fresh = True
                with LOCK: STATE["game_id"] = gid
                say("new game started from the web page", "homing")
            else: fresh = False; say("robot reset from the web page", "homing")
        except TimeoutError:
            while not PENDING: time.sleep(0.5)
        except Exception:
            traceback.print_exc(); say("internal error: %s. Press Reset robot to go on" % (traceback.format_exc().strip().splitlines()[-1]), "error")
            try: eng.quit()
            except Exception: pass
            eng = None
            while not PENDING: time.sleep(0.5)

# ------------------------------------------------------------------------------------------------------------- web interface
PAGE = open(os.path.join(HERE, "chess_page.html"), encoding="utf-8").read() if os.path.exists(os.path.join(HERE, "chess_page.html")) else "<h1>chess_page.html is missing</h1>"

def state_json():
    with LOCK: st = dict(STATE)
    gid = st["game_id"]; g = game_row(gid) if gid else None; out = dict(robot=st, settings=settings(), captures=CAPTURES, version=version(), game=None, events=[])
    if g:
        mv = game_moves(gid); b, _ = board_of(gid)
        out["game"] = dict(g, moves=[dict(ply=m["ply"], san=m["san"], by=m["by"]) for m in mv], turn="white" if b.turn else "black", check=b.is_check())
        with db() as c: out["events"] = [dict(r) for r in c.execute("SELECT at, text FROM events WHERE game_id = ? ORDER BY id DESC LIMIT 12", (gid,))]
    return out

class Handler(BaseHTTPRequestHandler):
    server_version = "ChessRobot/1"
    def log_message(self, *a): pass
    def send(self, body, ctype="application/json", code=200, extra=None):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code); self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith("text/") or ctype.endswith("json") else "")); self.send_header("Content-Length", str(len(data))); self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(data)
    def do_GET(self):
        try:
            u = urlparse(self.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}
            if u.path == "/": return self.send(PAGE, "text/html")
            if u.path == "/api/state": return self.send(json.dumps(state_json()))
            if u.path == "/api/games":
                with db() as c: rows = [dict(r) for r in c.execute("SELECT g.*, (SELECT COUNT(*) FROM moves m WHERE m.game_id = g.id) AS plies FROM games g ORDER BY g.id DESC LIMIT 500")]
                return self.send(json.dumps(rows))
            if u.path == "/api/game":
                g = game_row(int(q["id"]))
                if not g: return self.send(json.dumps(dict(error="no such game")), code=404)
                return self.send(json.dumps(dict(g, moves=[dict(ply=m["ply"], san=m["san"], by=m["by"], at=m["at"], think=m["think"], note=m["note"]) for m in game_moves(g["id"])])))
            if u.path == "/board.svg":
                gid = int(q["game"]); ply = int(q["ply"]) if q.get("ply") not in (None, "") else None; b, last = board_of(gid, ply)
                svg = chess.svg.board(b, lastmove=last, check=b.king(b.turn) if b.is_check() else None, size=480, colors={"square light": "#e9e4d4", "square dark": "#6f8f72", "square light lastmove": "#d9d27a", "square dark lastmove": "#a7a94a"})
                return self.send(svg, "image/svg+xml")
            if u.path == "/pgn":
                gid = int(q["id"]); return self.send(pgn_of(gid), "text/plain", extra={"Content-Disposition": 'attachment; filename="game_%d.pgn"' % gid})
            self.send(json.dumps(dict(error="not found")), code=404)
        except Exception as e:
            self.send(json.dumps(dict(error=str(e))), code=500)
    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length") or 0); d = json.loads(self.rfile.read(n) or b"{}") if n else {}
            u = urlparse(self.path)
            if u.path == "/api/meta":                          # who is playing: any stored game can be edited
                gid = int(d["id"]); f = {k: str(d[k]).strip()[:80] for k in ("white", "black", "event") if k in d}
                with db() as c:
                    for k, v in f.items(): c.execute("UPDATE games SET %s = ? WHERE id = ?" % k, (v, gid))
                with LOCK: live = STATE["game_id"] == gid
                if live: set_settings(f)                       # the names of the running game are also the ones the next game starts with
                bump(); return self.send(json.dumps(dict(ok=True)))
            if u.path == "/api/settings":
                f = {}
                if "skill" in d: f["skill"] = max(0, min(20, int(d["skill"])))
                if d.get("mode") in ("depth", "seconds"): f["mode"] = d["mode"]
                if "depth" in d: f["depth"] = max(1, min(30, int(d["depth"])))
                if "seconds" in d: f["seconds"] = max(0.1, min(120.0, float(d["seconds"])))
                if d.get("verify") in ("full", "touched"): f["verify"] = d["verify"]
                set_settings(f)
                with LOCK: gid = STATE["game_id"]
                if gid and any(k in f for k in ("skill", "mode", "depth", "seconds")):
                    s = settings()
                    with db() as c: c.execute("UPDATE games SET skill = ?, mode = ?, depth = ?, seconds = ? WHERE id = ? AND status = 'playing'", (int(s["skill"]), s["mode"], int(s["depth"]), float(s["seconds"]), gid))
                bump(); return self.send(json.dumps(dict(ok=True, settings=settings())))
            if u.path == "/api/new_game":
                PENDING["new"] = {k: str(d[k]).strip()[:80] for k in ("white", "black", "event") if d.get(k)}; return self.send(json.dumps(dict(ok=True)))
            if u.path == "/api/reset":
                PENDING.setdefault("reset", True); return self.send(json.dumps(dict(ok=True)))
            self.send(json.dumps(dict(error="not found")), code=404)
        except Exception as e:
            self.send(json.dumps(dict(error=str(e))), code=400)

if __name__ == "__main__":
    init_db()
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler); srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start(); print(now(), "chess robot service, version %s; web interface on port %d; hardware steps %s" % (version(), PORT, "through robot_worker.py" if USE_WORKER else "as separate programs"), flush=True)
    if NO_ROBOT:
        with db() as c: last = c.execute("SELECT id FROM games ORDER BY id DESC LIMIT 1").fetchone()
        with LOCK: STATE.update(game_id=last["id"] if last else new_game(), phase="human", message="web interface only: the robot is not being driven")
        while True: time.sleep(3600)
    robot_main()
