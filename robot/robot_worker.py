#!/usr/bin/env python3
"""robot_worker.py - the hardware program that stays running.

Until 2026-12-12 every hardware step (home, scan, move, capture, press, wait) was its own short program. Each start cost about
24 seconds before anything moved: loading the picture and camera libraries, starting the motor board, starting the camera. A robot
turn has five such steps. This program does those 24 seconds once, keeps the motor board and the camera open, and then carries out
the steps one after the other as chess_server.py asks for them.

Talking to it (one line each way, over its standard input and output):
    in    {"cmd": "boardscan", "args": ["scan", "end=lever"], "env": {"MOVER_FEN": "..."}}
    out   everything the step prints (the same text the stand-alone programs print), then
          @@DONE <exit code>
    At start-up it prints  @@READY <seconds it took>  once the motors and the camera are open.
cmd is the name of the stand-alone program without ".py" (boardscan, lever, mover, capture, toboard); args are its command-line
arguments, and the exit code means what that program's exit code means. The stand-alone programs still work by themselves, for tests
and as the fall-back when this program cannot be started; they and the worker run the same functions (each module's cli()).

Between steps every motor is released and the Rig is put back to its start-up state (Rig.reset), so a step cannot inherit the power
caps, travel limits or camera mode of the one before. When the program is told to stop (SIGTERM, which is also how the server
interrupts a wait or ends a step that ran out of time) it releases all motors first.
"""
import sys, os, json, time, signal, traceback
T0 = time.time()
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import boardscan as bs, lever, mover, capture, toboard

STEPS = {"boardscan": bs.cli, "lever": lever.cli, "mover": mover.cli, "capture": capture.cli, "toboard": toboard.cli}
RIG = [None]

def say(*a): print(*a, flush=True)

def release():
    rig = RIG[0]
    if rig is None: return
    for ax in (rig.A, rig.B, rig.C, rig.D):
        try: ax.coast()
        except Exception: pass

def stop(signum, frame):
    """told to stop: motors off first, then out at once (no clean-up that could hang with a motor still powered)"""
    try: release()
    finally: os._exit(0)

def main():
    signal.signal(signal.SIGTERM, stop); signal.signal(signal.SIGINT, stop)
    RIG[0] = rig = bs.Rig()
    say("@@READY %.1f" % (time.time() - T0))
    while True:
        line = sys.stdin.readline()
        if not line: break                                    # the server is gone
        line = line.strip()
        if not line: continue
        code = 1; t0 = time.time()
        try:
            req = json.loads(line); cmd = req["cmd"]; args = [str(a) for a in req.get("args", [])]
            for k, v in (req.get("env") or {}).items(): os.environ[str(k)] = str(v)
            if cmd == "ping": code = 0
            elif cmd not in STEPS: say("WORKER ERROR: no step called %r" % cmd)
            else:
                rig.reset(); code = STEPS[cmd](args, rig)
                code = code if isinstance(code, int) else 1
        except SystemExit as e: code = e.code if isinstance(e.code, int) else 1
        except BaseException: traceback.print_exc(); code = 1
        finally: release()
        sys.stderr.flush(); say("@@DONE %d %.1f" % (code, time.time() - t0))
    release(); rig.close()

if __name__ == "__main__":
    try: main()
    except BaseException:
        traceback.print_exc(); sys.stderr.flush(); release(); os._exit(1)
    os._exit(0)
