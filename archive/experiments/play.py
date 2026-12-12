#!/usr/bin/env python3
"""play.py - the chess game. The robot plays BLACK, the human plays white. No model of any kind is involved: the rules come from the
python-chess library, the robot's moves from the Stockfish engine searched to a fixed depth (the same position always gives the
same move), and everything the robot sees is plain picture arithmetic (boardscan.py, mover.py, lever.py).

How a game goes:
  * The turn handle behind the h8 corner says whose turn it is: DOWN = the human's, UP = the robot's.
  * Human's turn: the robot presses the handle down and watches it once a second. The human moves, then lifts the handle.
  * The robot scans the board and works out which legal white move turns the position it knew into what it sees now.
  * Robot's turn: it asks the engine for a move, makes it, scans the board again to see that everything stands where it should,
    then presses the handle.
  * Whenever the board is not what it should be (a piece fell over, the move cannot be told, a robot move went wrong) the robot does
    not play: it presses the handle, and when the handle is lifted again it scans the board and carries on from what it finds.

Each step (scan, move, press, watch) is run as its own short program, so a step that fails cannot take the game down with it; the
game itself (position and moves so far) is kept in game.json after every move, and  python3 play.py resume  carries on from there.

    python3 play.py new        start a game from the starting position (the board must be set up)
    python3 play.py resume     carry on with the game in game.json
    python3 play.py status     print the game so far
    touch STOP                 (in this folder) ends the program at the next step

NOT DONE YET: taking a piece. A captured piece has to go into the basket, which needs the reverse grab; until that is built the
robot only plays moves that take nothing (CAPTURES = False: the best such move the engine finds).
"""
import os, sys, json, time, subprocess
import chess, chess.engine
HERE = os.path.dirname(os.path.abspath(__file__))
GAME = os.path.join(HERE, "game.json"); LOG = os.path.join(HERE, "game.log"); STOP = os.path.join(HERE, "STOP"); SCAN_JSON = os.path.join(HERE, "scan_last.json")
ENGINE = "/usr/games/stockfish"
DEPTH = 12                 # search depth: fixed, so the same position always gets the same move
SKILL = 20                 # Stockfish "Skill Level", 0 (weak) to 20 (full strength)
CAPTURES = False           # may the robot take pieces? (not until the basket routine exists)
NAMES = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook", chess.QUEEN: "queen", chess.KING: "king"}

def log(msg):
    line = time.strftime("%H:%M:%S ") + msg; print(line, flush=True)
    with open(LOG, "a") as f: f.write(time.strftime("%Y-%m-%d ") + line + "\n")

# ---- the robot's board frame: row 0 = white's first rank, col 0 = the h-file
def rc(sq): return chess.square_rank(sq), 7 - chess.square_file(sq)
def board_map(board):
    m = [["."] * 8 for _ in range(8)]
    for sq, p in board.piece_map().items():
        r, c = rc(sq); m[r][c] = "w" if p.color == chess.WHITE else "b"
    return m
def differences(a, b):
    """(squares where one map has a piece and the other has none, squares where both have a piece of different colour)"""
    occ = [(r, c) for r in range(8) for c in range(8) if (a[r][c] == ".") != (b[r][c] == ".")]
    col = [(r, c) for r in range(8) for c in range(8) if a[r][c] != "." and b[r][c] != "." and a[r][c] != b[r][c]]
    return occ, col
def name(r, c): return chess.square_name(chess.square(7 - c, r))
def show(m): return " / ".join("".join(row) for row in reversed(m))      # rank 8 first, each rank printed from the h-file to the a-file

def match_move(board, seen):
    """Which legal move of the side to move turns `board` into what the scan saw? Every legal move is tried: the squares that hold a
    piece must agree exactly; among those, the one with the fewest colour disagreements wins, and it must win clearly. (The scan is
    sure about piece / no piece, less sure about the colour of a dark piece on a dark square.) A pawn reaching the last rank is
    taken to become a queen. Returns (move or None, text)."""
    best = []
    for mv in board.legal_moves:
        if mv.promotion and mv.promotion != chess.QUEEN: continue
        board.push(mv); occ, col = differences(board_map(board), seen); board.pop()
        if not occ: best.append((len(col), mv.uci(), mv))
    best.sort()
    if not best: return None, "no legal move gives this board"
    if len(best) > 1 and best[1][0] == best[0][0]: return None, "cannot tell between %s" % ", ".join(b[1] for b in best if b[0] == best[0][0])
    if best[0][0] > 2: return None, "%s fits where the pieces stand, but %d colours disagree" % (best[0][1], best[0][0])
    return best[0][2], "%d colour disagreement(s)" % best[0][0]

# ---- the steps, each its own program
def run(args, env=None, timeout=600, tag="step"):
    e = dict(os.environ); e.update(env or {}); out = os.path.join(HERE, "last_%s.out" % tag)
    try:
        with open(out, "w") as f: code = subprocess.run([sys.executable] + args, cwd=HERE, env=e, stdout=f, stderr=subprocess.STDOUT, timeout=timeout).returncode
    except subprocess.TimeoutExpired: code = -9
    text = [l for l in open(out, errors="replace").read().splitlines() if " INFO " not in l]
    return code, text

def scan():
    """sweep the board; returns the 8 x 8 map of '.', 'w', 'b' or None"""
    t0 = time.time()
    for attempt in range(2):
        code, text = run(["boardscan.py", "scan"], timeout=240, tag="scan")
        if code == 0 and os.path.exists(SCAN_JSON) and os.path.getmtime(SCAN_JSON) >= t0 - 1:
            d = json.load(open(SCAN_JSON)); return [[{"empty": ".", "white": "w", "black": "b"}[v] for v in row] for row in d["squares"]]
        log("  scan failed (exit %s): %s" % (code, text[-1] if text else ""))
    return None

def press():
    for attempt in range(2):
        code, text = run(["lever.py", "press"], timeout=180, tag="press")
        if code == 0: return True
        log("  pressing the handle failed (exit %s): %s" % (code, text[-1] if text else ""))
    return False

def wait_up():
    while True:
        if os.path.exists(STOP): return False
        code, text = run(["lever.py", "wait", "600"], timeout=700, tag="wait")       # ten minutes at a time, for as long as it takes
        if code == 0: return True
        if code != 4: log("  watching the handle failed (exit %s): %s" % (code, text[-1] if text else "")); time.sleep(5)

def carry(board, src, dst):
    """one piece from square to square (chess squares); board = the position it is made in"""
    (r1, c1), (r2, c2) = rc(src), rc(dst); kind = NAMES[board.piece_type_at(src)]
    for attempt in range(2):
        code, text = run(["mover.py", str(r1), str(c1), str(r2), str(c2), kind], env={"MOVER_FEN": board.board_fen()}, timeout=300, tag="move")
        if code == 0: return True, ""
        if code != 3: return False, (text[-1] if text else "exit %s" % code)          # 3 = the motor board did not start, nothing moved: once more
    return False, "the motor board did not start"

def make_move(board, mv):
    """the robot's move on the real board. Returns (ok, text)."""
    if board.is_capture(mv) or mv.promotion: return False, "this move takes a piece or promotes: not built yet"
    ok, why = carry(board, mv.from_square, mv.to_square)
    if ok and board.is_castling(mv):                          # then the rook, in the position with the king already moved
        b2 = board.copy(); king = b2.remove_piece_at(mv.from_square); b2.set_piece_at(mv.to_square, king)
        rank = chess.square_rank(mv.from_square); short = chess.square_file(mv.to_square) == 6
        ok, why = carry(b2, chess.square(7 if short else 0, rank), chess.square(5 if short else 3, rank))
    return ok, why

def choose(board, eng):
    """the engine's best move at fixed depth; while CAPTURES is off, its best move that takes nothing and does not promote"""
    lines = eng.analyse(board, chess.engine.Limit(depth=DEPTH), multipv=min(10, board.legal_moves.count()), game=object())      # game=object(): the engine starts every search with an empty memory, so what it searched before cannot change the answer
    ranked = [l["pv"][0] for l in sorted(lines, key=lambda l: l.get("multipv", 1)) if l.get("pv")]
    quiet = [m for m in ranked if not (board.is_capture(m) or m.promotion)]
    if CAPTURES or (ranked and quiet and quiet[0] == ranked[0]): return ranked[0], ""
    if quiet: return quiet[0], " (the engine preferred %s, which takes a piece)" % board.san(ranked[0])
    rest = sorted((m for m in board.legal_moves if not (board.is_capture(m) or m.promotion)), key=lambda m: m.uci())
    return (rest[0], " (first move that takes nothing)") if rest else (ranked[0], "")

def save(board, moves, status="playing"):
    json.dump(dict(fen=board.fen(), moves=moves, status=status, when=time.strftime("%Y-%m-%d %H:%M:%S")), open(GAME + ".tmp", "w"), indent=1); os.replace(GAME + ".tmp", GAME)

def play(board, moves):
    eng = chess.engine.SimpleEngine.popen_uci(ENGINE); eng.configure({"Threads": 1, "Hash": 32, "Skill Level": SKILL})
    try:
        log("game %s, %s to move. Position: %s" % ("resumed" if moves else "started", "white (human)" if board.turn else "black (robot)", board.fen()))
        seen = scan()
        if seen is None: log("the board cannot be scanned: stopping"); return
        while not board.is_game_over(claim_draw=False):
            if os.path.exists(STOP): log("STOP file found: stopping"); return
            now = board_map(board); occ, col = differences(now, seen)
            if board.turn == chess.WHITE:
                if occ: log("the board differs from the game on %s: waiting for it to be put right (or for white's move)" % ", ".join(name(r, c) for r, c in occ))
                log("handle down: white to move")
                if not press(): log("could not press the handle: stopping"); return
                if not wait_up(): log("stopped while waiting for white"); return
                seen = scan()
                if seen is None: continue
                occ, col = differences(now, seen)
                if not occ: log("handle lifted but no piece has moved"); continue
                mv, why = match_move(board, seen)
                if mv is None: log("white's move is not clear: %s. Squares that changed: %s" % (why, ", ".join(name(r, c) for r, c in occ))); continue
                log("white played %s (%s)" % (board.san(mv), why)); board.push(mv); moves.append(mv.uci()); save(board, moves)
            else:
                if occ:                                       # something stands where it should not (or is missing): the robot does not play on such a board
                    log("the board is not as it should be before black's move (%s): handle down, waiting for it to be put right" % ", ".join(name(r, c) for r, c in occ))
                    if not press() or not wait_up(): return
                    seen = scan() or seen; continue
                t0 = time.time(); mv, note = choose(board, eng); san = board.san(mv); log("black plays %s%s (found in %.1f s)" % (san, note, time.time() - t0))
                ok, why = make_move(board, mv); after = board.copy(); after.push(mv); seen = scan() or seen; occ, col = differences(board_map(after), seen)
                if ok and not occ: board.push(mv); moves.append(mv.uci()); save(board, moves); continue
                log("black's move %s did not come out right (%s; squares: %s): handle down, waiting for help" % (san, why or "pieces not where they should be", ", ".join(name(r, c) for r, c in occ) or "-"))
                while True:                                   # the human either finishes the move or puts the pieces back
                    if not press() or not wait_up(): return
                    seen = scan()
                    if seen is None: continue
                    if not differences(board_map(after), seen)[0]: log("the move %s now stands on the board" % san); board.push(mv); moves.append(mv.uci()); save(board, moves); break
                    if not differences(board_map(board), seen)[0]: log("the pieces are back as before the move: trying again"); break
                    log("still not right: %s" % ", ".join(name(r, c) for r, c in differences(board_map(after), seen)[0]))
        res = board.result(claim_draw=False); log("GAME OVER: %s (%s)" % (res, board.outcome(claim_draw=False).termination.name.lower())); save(board, moves, "over " + res)
    finally:
        try: eng.quit()
        except Exception: pass

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "status":
        print(open(GAME).read() if os.path.exists(GAME) else "no game yet"); sys.exit(0)
    if os.path.exists(STOP): os.remove(STOP)
    if cmd == "new": board, moves = chess.Board(), []
    else:
        d = json.load(open(GAME)); board = chess.Board(); moves = list(d["moves"])
        for u in moves: board.push_uci(u)
    save(board, moves); play(board, moves)
