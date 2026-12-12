#!/usr/bin/env bash
# deploy.sh [--restart] [--dry-run]: copy the robot programs to the Pi.
#
#   CHESS_ROBOT_HOST   where the robot is       (default lior@chess-robot)
#   CHESS_ROBOT_KEY    SSH key file to use      (default: whatever ssh uses by itself)
#   CHESS_ROBOT_DIR    folder on the Pi         (default chessbot, under the home folder)
#
# Everything in robot/ and tools/ goes into that one folder (the programs find each other there). The files arrive under a
# temporary name, are checked for syntax errors on the Pi, and only then replace the running ones. The file VERSION on the Pi
# then says what is installed: the release number and the git commit, with "+changes" if the working copy had uncommitted edits.
# robot_worker.py and chess_server.py are only read when the service starts: use --restart (or restart it later) for changes
# in any of the programs to take effect. A restart interrupts nothing but a step in progress: the game itself is in the database.
set -euo pipefail
cd "$(dirname "$0")"
HOST=${CHESS_ROBOT_HOST:-lior@chess-robot}; DIR=${CHESS_ROBOT_DIR:-chessbot}; RESTART=0; DRY=0
for a in "$@"; do case "$a" in --restart) RESTART=1;; --dry-run) DRY=1;; *) echo "unknown option $a"; exit 2;; esac; done
SSH=(ssh -o ConnectTimeout=10 -o BatchMode=yes); SCP=(scp -q -O)
if [ -n "${CHESS_ROBOT_KEY:-}" ]; then SSH+=(-i "$CHESS_ROBOT_KEY"); SCP+=(-i "$CHESS_ROBOT_KEY"); fi
REL=$(cat VERSION); COMMIT=$(git rev-parse --short HEAD 2>/dev/null || echo "no-git")
if [ -n "$(git status --porcelain -- robot tools VERSION 2>/dev/null)" ]; then COMMIT="$COMMIT+changes"; fi
STAMP="$REL ($COMMIT)"
FILES=(robot/*.py robot/*.html tools/*.py)
echo "deploying $STAMP to $HOST:$DIR (${#FILES[@]} files)"
if [ "$DRY" = 1 ]; then printf '  %s\n' "${FILES[@]}"; exit 0; fi
"${SSH[@]}" "$HOST" "mkdir -p $DIR/.incoming && rm -f $DIR/.incoming/*"
"${SCP[@]}" "${FILES[@]}" "$HOST:$DIR/.incoming/"
"${SSH[@]}" "$HOST" "cd $DIR/.incoming && python3 - <<'PY'
import ast, glob, sys
bad = []
for f in sorted(glob.glob('*.py')):
    try: ast.parse(open(f).read())
    except SyntaxError as e: bad.append('%s: %s' % (f, e))
if bad: print('NOT INSTALLED, syntax errors:', *bad, sep='\n  '); sys.exit(1)
PY
mv -f * .. && cd .. && rmdir .incoming && echo '$STAMP' > VERSION && echo installed: \$(cat VERSION)"
if [ "$RESTART" = 1 ]; then "${SSH[@]}" "$HOST" "sudo -n systemctl restart chess-robot && sleep 2 && systemctl is-active chess-robot"; else echo "not restarted (use --restart, or: sudo systemctl restart chess-robot on the Pi)"; fi
