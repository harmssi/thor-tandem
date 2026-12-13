#!/usr/bin/env python3
"""Gamepad-to-XTest pointer & strategy hotkey daemon + Dual-Screen Touch-Deck X11 bridge for AYN Thor ports.

Modes (--profile):
  settlers2  : Left stick pointer (LT=precision), Right stick map scroll (RMB drag / arrows),
               A=Left Click, B=Right Click, X=Space (Bauhilfe), Y=c (Gebäudenamen),
               LB=Wheel Down (Zoom −), RB=Wheel Up (Zoom +), RT=Ctrl_L (Sofort-Wegbau / Geologen),
               D-Pad: Up=n (Post), Right=s (Status), Down=p (Pause), Left=Delete (Fenster schließen),
               View=F2/Save, Start=Escape.
  warcraft2  : Left stick pointer (LT=precision), Right stick arrow-key map scroll,
               A=Left Click (drag-box capable), B=Right Click, X=a (Attack-Move), Y=s (Stop),
               LB=period (Untätiger Arbeiter), RB=p (Patrol), RT=Shift_L (Mehrfachauswahl / Waypoints),
               D-Pad: 1/2/3/4 (mit RT gehalten: Ctrl+1..4 Gruppe speichern!), View=F11 (Save), Start=F10 (Menü).
  homm2      : fheroes2 has native SDL2 pad support; bridge-only XTest UDP listener + LT/RT zoom/hotkey chords.
  bridge     : Pure XTest UDP command receiver on 127.0.0.1:8781 for bottom-screen Touch-Decks (no pad override).
"""
import argparse, ctypes, fcntl, math, os, re, select, signal, socket, struct, sys, time

UDP_PORT = 8781
PAD_NAMES = ('Microsoft X-Box 360 pad', 'Tandem Testpad')
A, B, X, Y, LB, RB, VIEW, START, L3, R3, LT, RT, DLEFT, DRIGHT, DDOWN, DUP, COUNT = range(17)
# InputPlumber ayn_type2: BTN_EAST(305)=printed A (right), BTN_SOUTH(304)=printed B (bottom),
# BTN_WEST(308)=printed X (top), BTN_NORTH(307)=printed Y (left)
EVDEV = {305: A, 304: B, 308: X, 307: Y, 310: LB, 311: RB, 314: VIEW, 315: START, 317: L3, 318: R3}


class Display:
    def __init__(self):
        self.x = ctypes.CDLL('libX11.so.6')
        self.t = ctypes.CDLL('libXtst.so.6')
        self.x.XOpenDisplay.restype = ctypes.c_void_p
        self.x.XDefaultRootWindow.restype = ctypes.c_ulong
        self.x.XStringToKeysym.restype = ctypes.c_ulong
        self.d = ctypes.c_void_p(self.x.XOpenDisplay(os.environ.get('DISPLAY', ':0').encode()))
        if not self.d:
            raise OSError('no X display')
        self.root = ctypes.c_ulong(self.x.XDefaultRootWindow(self.d))
        self.w = self.x.XDisplayWidth(self.d, 0) or 1920
        self.h = self.x.XDisplayHeight(self.d, 0) or 1080
        self.codes = {}

    def keycode(self, name):
        if name not in self.codes:
            sym = self.x.XStringToKeysym(name.encode())
            self.codes[name] = self.x.XKeysymToKeycode(self.d, ctypes.c_ulong(sym)) if sym else 0
        return self.codes[name]

    def key(self, name, down):
        kc = self.keycode(name)
        if kc:
            self.t.XTestFakeKeyEvent(self.d, kc, 1 if down else 0, 0)
            self.x.XFlush(self.d)

    def tap_chord(self, spec):
        parts = [p.strip() for p in spec.split('+') if p.strip()]
        if not parts:
            return
        mods, main = parts[:-1], parts[-1]
        for m in mods:
            self.key(m, True)
        self.key(main, True)
        time.sleep(0.025)
        self.key(main, False)
        for m in reversed(mods):
            self.key(m, False)

    def button(self, n, down):
        self.t.XTestFakeButtonEvent(self.d, int(n), 1 if down else 0, 0)
        self.x.XFlush(self.d)

    def click(self, n, count=1):
        for _ in range(count):
            self.button(n, True)
            time.sleep(0.02)
            self.button(n, False)
            if count > 1:
                time.sleep(0.03)

    def move(self, x, y):
        ix = int(max(0, min(self.w - 1, round(x))))
        iy = int(max(0, min(self.h - 1, round(y))))
        self.t.XTestFakeMotionEvent(self.d, -1, ix, iy, 0)
        self.x.XFlush(self.d)

    def pointer(self):
        r, c = ctypes.c_ulong(), ctypes.c_ulong()
        rx, ry, wx, wy, m = ctypes.c_int(), ctypes.c_int(), ctypes.c_int(), ctypes.c_int(), ctypes.c_uint()
        self.x.XQueryPointer(self.d, self.root, ctypes.byref(r), ctypes.byref(c), ctypes.byref(rx), ctypes.byref(ry),
                             ctypes.byref(wx), ctypes.byref(wy), ctypes.byref(m))
        return float(rx.value), float(ry.value)


def stick_curve(x, y, deadzone=0.13, scale=1.35):
    mag = math.hypot(x, y)
    if mag <= deadzone:
        return 0.0, 0.0
    eff = min(1.0, (mag - deadzone) / (1.0 - deadzone) * scale)
    curved = eff * (0.45 + 0.55 * eff)
    return (x / mag) * curved, (y / mag) * curved


def find_pads():
    try:
        blocks = open('/proc/bus/input/devices').read().split('\n\n')
    except OSError:
        return []
    out = []
    for b in blocks:
        n, ev = re.search(r'Name="([^"]*)"', b), re.search(r'Handlers=.*?(event\d+)', b)
        if n and ev and n[1] in PAD_NAMES:
            out.append(ev[1])
    return out


def absmax(fd, code):
    try:
        return struct.unpack('6i', fcntl.ioctl(fd, 0x80184540 + code, bytes(24)))[2] or 1
    except OSError:
        return 32767 if code in (0, 1, 3, 4) else 255


class ControllerDaemon:
    def __init__(self, dpy, profile):
        self.dpy = dpy
        self.profile = profile
        self.down = [False] * COUNT
        self.lx = self.ly = self.rx = self.ry = 0.0
        self.px, self.py = (dpy.pointer() if dpy else (960.0, 540.0))
        self.arrow_held = {'Left': False, 'Right': False, 'Up': False, 'Down': False}
        self.rmb_scrolling = False
        self.fds, self.nodes, self.max, self.scanned = {}, {}, {}, 0.0

    def scan(self):
        if self.profile in ('bridge', 'homm2'):
            return
        now = time.monotonic()
        if now - self.scanned < 2.0:
            return
        self.scanned = now
        for node in find_pads():
            if node in self.nodes:
                continue
            try:
                fd = os.open('/dev/input/' + node, os.O_RDONLY | os.O_NONBLOCK)
            except OSError:
                continue
            self.nodes[node], self.fds[fd] = fd, node
            self.max[fd] = {c: absmax(fd, c) for c in (0, 1, 2, 3, 4, 5)}

    def set_arrow(self, key_name, want):
        if self.arrow_held[key_name] != want:
            self.arrow_held[key_name] = want
            self.dpy.key(key_name, want)

    def on_button(self, btn, pressed):
        if self.down[btn] == pressed:
            return
        self.down[btn] = pressed
        p = self.profile
        rt = self.down[RT]
        if p == 'settlers2':
            if btn == A:
                self.dpy.button(1, pressed)
            elif btn == B:
                self.dpy.button(3, pressed)
            elif btn == RT:
                self.dpy.key('Control_L', pressed)
            elif pressed:
                if btn == X:
                    self.dpy.tap_chord('space')
                elif btn == Y:
                    self.dpy.tap_chord('c')
                elif btn == LB:
                    self.dpy.tap_chord('KP_Subtract' if rt else '') if rt else self.dpy.click(5)
                elif btn == RB:
                    self.dpy.tap_chord('KP_Add' if rt else '') if rt else self.dpy.click(4)
                elif btn == DUP:
                    self.dpy.tap_chord('n')
                elif btn == DRIGHT:
                    self.dpy.tap_chord('s')
                elif btn == DDOWN:
                    self.dpy.tap_chord('p')
                elif btn == DLEFT:
                    self.dpy.tap_chord('Delete')
                elif btn == VIEW:
                    self.dpy.tap_chord('Control_L+s')
                elif btn == START:
                    self.dpy.tap_chord('Escape')
                elif btn == R3:
                    self.dpy.tap_chord('Home')
        elif p == 'warcraft2':
            if btn == A:
                self.dpy.button(1, pressed)
            elif btn == B:
                self.dpy.button(3, pressed)
            elif btn == RT:
                self.dpy.key('Shift_L', pressed)
            elif pressed:
                if btn == X:
                    self.dpy.tap_chord('a')
                elif btn == Y:
                    self.dpy.tap_chord('s')
                elif btn == LB:
                    self.dpy.tap_chord('period')
                elif btn == RB:
                    self.dpy.tap_chord('p')
                elif btn in (DUP, DRIGHT, DDOWN, DLEFT):
                    g = {DUP: '1', DRIGHT: '2', DDOWN: '3', DLEFT: '4'}[btn]
                    if rt:
                        self.dpy.key('Shift_L', False)
                        self.dpy.tap_chord(f'Control_L+{g}')
                        self.dpy.key('Shift_L', True)
                    else:
                        self.dpy.tap_chord(g)
                elif btn == VIEW:
                    self.dpy.tap_chord('F11')
                elif btn == START:
                    self.dpy.tap_chord('F10')
                elif btn == R3:
                    self.dpy.tap_chord('space')

    def read_evdev(self, fd):
        sz = struct.calcsize('llHHi')
        try:
            raw = os.read(fd, sz * 64)
        except BlockingIOError:
            return
        except OSError:
            os.close(fd)
            self.nodes.pop(self.fds.pop(fd, None), None)
            return
        for at in range(0, len(raw) - sz + 1, sz):
            _, _, kind, code, val = struct.unpack_from('llHHi', raw, at)
            if kind == 1 and code in EVDEV and val in (0, 1):
                self.on_button(EVDEV[code], val == 1)
            elif kind == 3:
                if code in (2, 5):
                    b = LT if code == 2 else RT
                    v = val / self.max[fd][code]
                    want = v > (0.30 if not self.down[b] else 0.18)
                    self.on_button(b, want)
                elif code in (16, 17):
                    lo, hi = (DLEFT, DRIGHT) if code == 16 else (DUP, DDOWN)
                    self.on_button(lo, val < 0)
                    self.on_button(hi, val > 0)
                elif code in (0, 1, 3, 4):
                    v = max(-1.0, min(1.0, val / self.max[fd][code]))
                    if code == 0:
                        self.lx = v
                    elif code == 1:
                        self.ly = v
                    elif code == 3:
                        self.rx = v
                    elif code == 4:
                        self.ry = v

    def tick(self, dt):
        if self.profile in ('bridge', 'homm2'):
            return
        vx, vy = stick_curve(self.lx, self.ly)
        if vx or vy:
            # Sync with actual X pointer if user tapped/warped elsewhere
            cx, cy = self.dpy.pointer()
            if abs(cx - self.px) > 40 or abs(cy - self.py) > 40:
                self.px, self.py = cx, cy
            speed = (320.0 if self.down[LT] else 980.0)
            self.px = max(0.0, min(self.dpy.w - 1.0, self.px + vx * speed * dt))
            self.py = max(0.0, min(self.dpy.h - 1.0, self.py + vy * speed * dt))
            self.dpy.move(self.px, self.py)
        rx, ry = stick_curve(self.rx, self.ry, deadzone=0.22)
        self.set_arrow('Left', rx < -0.25)
        self.set_arrow('Right', rx > 0.25)
        self.set_arrow('Up', ry < -0.25)
        self.set_arrow('Down', ry > 0.25)

    def handle_udp(self, msg):
        """Commands from bottom-screen Touch-Deck: KEY:<chord> | CLICK:<1..5> | MOVE:<dx>,<dy>"""
        text = msg.decode('utf-8', 'replace').strip()
        if text.startswith('KEY:'):
            self.dpy.tap_chord(text[4:])
        elif text.startswith('CLICK:'):
            parts = text[6:].split(':')
            btn = int(parts[0])
            cnt = int(parts[1]) if len(parts) > 1 else 1
            self.dpy.click(btn, cnt)
        elif text.startswith('MOVE:'):
            dx, dy = (float(v) for v in text[5:].split(',', 1))
            cx, cy = self.dpy.pointer()
            self.px, self.py = cx + dx, cy + dy
            self.dpy.move(self.px, self.py)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--profile', default='bridge', choices=('settlers2', 'warcraft2', 'homm2', 'bridge'))
    ap.add_argument('--port', type=int, default=UDP_PORT)
    ap.add_argument('--selftest', action='store_true')
    args = ap.parse_args()
    if args.selftest:
        assert stick_curve(0.05, 0.0) == (0.0, 0.0)
        vx, vy = stick_curve(0.8, 0.0)
        assert vx > 0.5 and abs(vy) < 1e-9
        print('thor_rts_pad: ok')
        return

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(('127.0.0.1', args.port))
    sock.setblocking(False)

    dpy = None
    for _ in range(30):
        try:
            dpy = Display()
            break
        except OSError:
            time.sleep(0.5)
    if dpy is None:
        sys.exit(1)

    daemon = ControllerDaemon(dpy, args.profile)
    alive = True

    def _stop(*_):
        nonlocal alive
        alive = False

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    last = time.monotonic()
    while alive:
        daemon.scan()
        rlist = [sock] + list(daemon.fds.keys())
        ready, _, _ = select.select(rlist, [], [], 0.008)
        for fd in ready:
            if fd is sock:
                try:
                    pkt = sock.recv(1024)
                    daemon.handle_udp(pkt)
                except OSError:
                    pass
            else:
                daemon.read_evdev(fd)
        now = time.monotonic()
        dt = min(0.05, now - last)
        last = now
        if dt >= 0.006:
            daemon.tick(dt)

    for k in list(daemon.arrow_held):
        daemon.set_arrow(k, False)


if __name__ == '__main__':
    main()
