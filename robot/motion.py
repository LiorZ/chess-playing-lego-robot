"""Closed-loop motor moves for the chess robot. The Build HAT library's own position
moves stop short under load, so this drives with PWM and ramps power until the motor moves."""
import time, os, json
from buildhat import Motor

TURNS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "axis_turns.json")
TRACE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "move_trace.json")
# The motors report their positions 100 times a second each, over one serial line. While the Pi is busy with a camera picture the
# program does not keep up with reading them, and unread reports pile up (measured 2026-12-04: up to 2500 bytes = a third of a second
# after one look). A position read then is that old. Driving a motor on old readings makes it run on blind: so every move first
# reads on until nothing is waiting, and takes the power off whenever reports pile up during the move.
LATE = 450            # bytes of unread motor reports (about 60 ms of them) from which the readings count as old
CAUGHT_UP = 150
def backlog():
    try:
        from buildhat.devices import Device
        return int(Device._instance.ser.in_waiting)
    except Exception: return 0
def catch_up(m, timeout=4.0):
    """read on until the unread motor reports are used up; returns the seconds that took"""
    t0 = time.time()
    while backlog() > CAUGHT_UP and time.time() - t0 < timeout: m.get_position()
    return time.time() - t0
def _dump(port, what, target, trace):
    try: json.dump(dict(when=time.strftime("%H:%M:%S"), port=port, move=what, target=target, columns="seconds, position, power sent, unread bytes", trace=trace[-400:]), open(TRACE_FILE, "w"))
    except Exception: pass
def _boot():
    try: return int(open("/proc/sys/kernel/random/boot_id").read().strip().replace("-", "")[:12], 16)      # stays the same from power-up to power-down (the kernel's boot time jumps when the network sets the clock)
    except Exception: pass
    try:
        for line in open("/proc/stat"):
            if line.startswith("btime"): return int(line.split()[1])
    except Exception: pass
    return 0
def _turns():
    try: st = json.load(open(TURNS_FILE))
    except Exception: st = {}
    return st if st.get("boot") == _boot() else {"boot": _boot()}

class Axis:
    def __init__(self, port, cap=0.8, vmax=150):
        self.port = port; self.m = Motor(port); self.m.plimit(1.0)
        self.cap = cap; self.vmax = vmax; self.pol = 1; self.last_level = 0; self.runaway = False
        # The motor's turn counter now and then jumps by exactly one turn (360 degrees) while the shaft stands still (seen on A on
        # 2026-11-22 and on B on 2026-12-04). Nothing on this robot turns that far between two readings, so such a jump is taken
        # out again, and remembered in a file for the programs that run later in the same power-up.
        mot = self.m
        def raw():
            """the motor's position, like Motor.get_position(), but never waiting for it for ever: the library waits without limit for
            the motor board's next report, so if the reports stop (a loose cable, the board hanging) the program hangs with it, and a
            motor that is running at that moment keeps running. Here: after one second without a report this motor is switched off
            and the move ends with an error. (A move hung for over three minutes on 2026-12-05.)"""
            from concurrent.futures import Future, TimeoutError as Late
            mot.isconnected(); ftr = Future(); mot._hat.portftr[mot.port].append(ftr)
            try: return ftr.result(timeout=1.0)[1]
            except Late:
                try: mot.coast()
                except Exception: pass
                raise RuntimeError("motor %s sent no position for a second: it was switched off and the move stopped" % port)
        self.turns = float(_turns().get(port, 0.0)); self._last = None
        def get_position():
            p = raw() - self.turns
            if self._last is not None and abs(p - self._last) > 170:
                k = round((p - self._last) / 360.0) * 360.0
                if k and abs(p - self._last - k) <= 25:
                    self.turns += k; p -= k; st = _turns(); st[port] = self.turns; json.dump(st, open(TURNS_FILE, "w"))
                    print(time.strftime("%H:%M:%S"), "  motor %s: turn counter jumped by %+d degrees with the shaft standing still, corrected" % (port, k), flush=True)
            self._last = p; return p
        self.m.get_position = get_position
    def pos(self):
        return self.m.get_position()
    def drive(self, target, tol=3, timeout=10):
        """Move to target (deg). Returns (final_pos, stalled, peak_power)."""
        m = self.m; catch_up(m); level = 0.25; peak = 0; t0 = last_t = time.time(); p0 = last_p = m.get_position()
        still = 0; stalled = False; sent = None; dir0 = 1 if target > p0 else -1; trace = []
        while True:
            late = backlog()
            if late > LATE:                                   # the readings are behind the motor: power off until they are current again
                m.pwm(0); sent = None; t0 += catch_up(m); last_p = m.get_position(); last_t = time.time(); still = 0; self.late = getattr(self, "late", 0) + 1; continue
            p = m.get_position(); err = target - p; now = time.time(); trace.append((round(now - t0, 3), p, sent, late))
            if abs(err) <= tol or now - t0 > timeout: break
            if (p - p0) * dir0 < -45:   # moving away from the target: never push on, just stop
                stalled = True; self.runaway = True; break
            if now - last_t >= 0.1:
                v = abs(p - last_p) / (now - last_t); last_t = now; last_p = p
                vt = self.vmax if abs(err) > 40 else max(30, self.vmax * abs(err) / 40)
                if v < vt * 0.5: level = min(self.cap, level + 0.05)
                elif v > vt * 1.3: level = max(0.15, level - 0.05)
                still = still + 1 if v < 3 else 0
                if still >= 8 and level >= self.cap: stalled = True; break
            cmd = round((level if err > 0 else -level) * self.pol, 2)
            if cmd != sent: m.pwm(cmd); sent = cmd
            peak = max(peak, level)
            time.sleep(0.02)
        m.coast(); time.sleep(0.25)
        if self.runaway: _dump(self.port, "drive", target, trace)
        self.last_level = peak
        return m.get_position(), stalled, round(peak, 2)
    def coast(self):
        self.m.coast()

BRAKE = 6.0
def fast_move(ax, target, cap=0.9, vmax=700, tol=12, timeout=8):
    """Quick point-to-point move for the sweep: full ramp-up, brake zone near the target, loose tolerance.
    Returns (final_pos, ok, seconds, top_speed_deg_s). ok is False on stall / wrong-way / timeout."""
    m = ax.m; catch_up(m); t0 = time.time(); p0 = m.get_position(); d = 1 if target > p0 else -1
    level = 0.6; sent = None; last_p = p0; last_t = t0; still = 0; top = 0.0; ok = True; trace = []
    while True:
        late = backlog()
        if late > LATE:                                       # the readings are behind the motor: power off until they are current again
            m.pwm(0); sent = None; t0 += catch_up(m); last_p = m.get_position(); last_t = time.time(); still = 0; level = min(level, 0.5); ax.late = getattr(ax, "late", 0) + 1; continue
        p = m.get_position(); now = time.time(); err = target - p; trace.append((round(now - t0, 3), p, sent, late))
        if abs(err) <= tol:
            m.pwm(0); sent = 0; time.sleep(0.08)                 # brake, then check that it really stopped inside the window
            if abs(target - m.get_position()) <= tol * 1.5: break
            level = 0.3; last_p = m.get_position(); last_t = time.time(); continue
        if now - t0 > timeout: ok = False; break
        if (p - p0) * d < -45: ok = False; ax.runaway = True; break
        dt = now - last_t
        if dt >= 0.05:
            v = abs(p - last_p) / dt; top = max(top, v); last_p = p; last_t = now
            vt = min(vmax, max(80.0, abs(err) * BRAKE))             # brake zone near the target
            if v < vt * 0.7: level = min(cap, level + 0.1)
            elif v > vt * 1.15: level = max(0.0, level - 0.15)
            still = still + 1 if v < 5 else 0
            if still >= 6 and level >= cap: ok = False; break     # 0.3 s at full allowed power with no movement in the readings: stop. (It was 0.6 s; on 2026-12-04 the readings of motor B stood still for that long while the carriage ran 2.3 squares)
        cmd = round((level if err > 0 else -level) * ax.pol, 2)
        if cmd != sent: m.pwm(cmd); sent = cmd
        time.sleep(0.005)
    m.coast()
    if not ok: _dump(ax.port, "fast_move", target, trace)
    return m.get_position(), ok, round(time.time() - t0, 2), round(top)
