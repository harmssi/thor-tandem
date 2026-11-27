"""PC-Streaming & PlayStation Remote Play companion deck (Moonlight / Chiaki-NG) for Toravo Tandem:
- Moonlight / PC mode: Precision multi-zone trackpad (cursor move, tap-to-click, right-edge scroll wheel, drag-lock),
  PC quick-macro keys (Esc, Win, Alt+Tab, F11, Task-Mgr), Wake-on-LAN trigger, and tactile 3D haptic keyboard toggle.
- Chiaki-NG / PlayStation 5 mode: DualSense Touchpad (swipe gestures + tap-to-click), dedicated PS-Taste (short tap =
  Control Center, long hold = PS5 Home), Touchpad-Klick, Create/Share, Optionen, Chiaki Stream-Menü (Ctrl+O),
  PS5 Remote-Wakeup trigger, and tactile keyboard for entering pairing PIN / Account-ID / IP."""
import time
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPen


MACROS = (
    ('Esc', 1, [], 0),
    ('Tab', 15, [], 0),
    ('Win', 125, [], 0),
    ('Alt+Tab', 15, ['alt'], 0),
    ('Vollbild', 87, [], 0),
    ('Task-Mgr', 1, ['ctrl', 'shift'], 0),
)

# Chiaki-NG default keyboard bindings (gui/src/settings.cpp):
# Escape = PS Button, T = Touchpad Button, F = Share/Create, O = Options, Ctrl+O = Stream Overlay Menu
PS_MACROS = (
    ('PS-Taste', 1, [], 0),
    ('PS Halten', 1, [], 950),
    ('Touchpad', 20, [], 0),
    ('Create', 33, [], 0),
    ('Optionen', 24, [], 0),
    ('Stream-Menü', 24, ['ctrl'], 0),
)


class Deck:
    def __init__(self, w):
        self.w = w
        self.kb_open = False
        self.drag_lock = False
        self.pad_rect = QRectF()
        self.scroll_rect = QRectF()
        self.mode = None  # 'move' | 'scroll'
        self.last_pos = None
        self.down_pos = None
        self.down_at = 0.0
        self.moved_px = 0.0

    def _is_ps(self):
        title = str((self.w.RUN or {}).get('t') or '').lower()
        return title.startswith('chiaki')

    def close(self):
        if self.drag_lock:
            self.w.post('api/mouse', {'btn': 'left', 'action': 'up'})

    def _ui(self):
        import tandem_ui
        return tandem_ui

    def press(self, pos):
        if self.kb_open: return
        if pos is None:
            if self.mode == 'move' and self.moved_px < 8.0 and time.time() - self.down_at < 0.28:
                self.w.haptic()
                if self._is_ps():
                    self.w.post('api/key', {'code': 20, 'mods': []})
                else:
                    self.w.post('api/mouse', {'btn': 'left', 'action': 'click'})
            self.mode = self.last_pos = None
            return
        if self.scroll_rect.contains(pos):
            self.mode, self.last_pos, self.moved_px = 'scroll', pos, 0.0
        elif self.pad_rect.contains(pos):
            self.mode, self.last_pos, self.down_pos, self.down_at, self.moved_px = 'move', pos, pos, time.time(), 0.0

    def move(self, pos):
        if not self.mode or self.last_pos is None: return False
        dx = pos.x() - self.last_pos.x()
        dy = pos.y() - self.last_pos.y()
        self.moved_px += abs(dx) + abs(dy)
        if self.mode == 'scroll':
            steps = int(-dy / max(8.0, 2.2 * self.w.u))
            if steps:
                self.last_pos = pos
                self.w.post('api/mouse', {'wheel': steps})
            return True
        if abs(dx) >= 0.8 or abs(dy) >= 0.8:
            self.last_pos = pos
            speed = min(2.4, 1.15 + (abs(dx) + abs(dy)) * 0.025)
            self.w.post('api/mouse', {'dx': round(dx * speed), 'dy': round(dy * speed)})
        return True

    def _toggle_drag(self):
        self.drag_lock = not self.drag_lock
        self.w.haptic()
        self.w.post('api/mouse', {'btn': 'left', 'action': 'down' if self.drag_lock else 'up'})

    def paint(self, p):
        ui = self._ui()
        w, u = self.w, self.w.u
        is_ps = self._is_ps()
        p.fillRect(0, 0, w.width(), w.height(), ui.INK)
        x0, cw, bottom = 2.6 * u, w.width() - 5.2 * u, w.height() - 2.2 * u
        y = 2.0 * u

        # Top Macro + Keyboard + Wake bar
        hdr = '● CHIAKI-NG · PS5 REMOTE PLAY' if is_ps else f'● {(w.RUN or {}).get("t", "PC-Stream").upper()}'
        w.text(p, hdr, x0, y, ('u', 1.45, 700, .12), ui.LIVE, 34 * u, 0, 4.6 / 1.45)
        kb_r = QRectF(x0 + cw - 34.5 * u, y, 16.5 * u, 4.6 * u)
        wol_r = QRectF(x0 + cw - 17.0 * u, y, 17.0 * u, 4.6 * u)
        w.capsule(p, kb_r, ui.FOCUS if self.kb_open else ui.RAISED, None if self.kb_open else ui.LINE)
        w.text(p, 'Tastatur', kb_r.x(), kb_r.y(), ('u', 1.75, 700), ui.INK if self.kb_open else ui.TEXT, kb_r.width(), 1, 4.6 / 1.75)
        w.hit(kb_r, lambda: setattr(self, 'kb_open', not self.kb_open), name='pc_kb')
        w.capsule(p, wol_r, ui.RAISED, ui.LINE)
        if is_ps:
            w.text(p, 'PS5 wecken', wol_r.x(), wol_r.y(), ('u', 1.75, 600), ui.TEXT, wol_r.width(), 1, 4.6 / 1.75)
            w.hit(wol_r, lambda: w.post('api/ps_wake', {}, then=lambda r: r and w.toast(r.get('text') or r.get('error', ''))), name='ps_wake')
        else:
            w.text(p, 'PC wecken', wol_r.x(), wol_r.y(), ('u', 1.75, 600), ui.TEXT, wol_r.width(), 1, 4.6 / 1.75)
            w.hit(wol_r, lambda: w.post('api/wol', {}, then=lambda r: r and w.toast(r.get('text') or r.get('error', ''))), name='pc_wol')
        y += 5.6 * u

        # Quick Hotkeys row (DualSense PS5 row for Chiaki-NG, PC row for Moonlight)
        active_macros = PS_MACROS if is_ps else MACROS
        mw = (cw - (len(active_macros) - 1) * .9 * u) / len(active_macros)
        for i, (lbl, code, mods, hold_ms) in enumerate(active_macros):
            mr = QRectF(x0 + i * (mw + .9 * u), y, mw, 4.6 * u)
            w.capsule(p, mr, ui.PANEL, ui.LINE)
            w.text(p, lbl, mr.x(), mr.y(), ('u', 1.65 if is_ps else 1.7, 600), ui.TEXT, mw, 1, 4.6 / (1.65 if is_ps else 1.7))
            payload = {'code': code, 'mods': mods, **({'hold_ms': hold_ms} if hold_ms else {})}
            w.hit(mr, lambda pl=payload: (w.haptic(), w.post('api/key', pl)), name='macro:' + lbl)
        y += 5.8 * u

        if self.kb_open:
            self.pad_rect = self.scroll_rect = QRectF()
            w.keyboard(p, y, w.term_key, bottom_y=bottom - 6.6 * u)
        else:
            # Precision Trackpad / DualSense Touchpad + Right Scroll Strip
            pad_h = max(20 * u, bottom - 13.4 * u - y)
            full_r = QRectF(x0, y, cw, pad_h)
            sc_w = 7.5 * u
            self.pad_rect = QRectF(x0, y, cw - sc_w - .8 * u, pad_h)
            self.scroll_rect = QRectF(full_r.right() - sc_w, y, sc_w, pad_h)
            w.box(p, self.pad_rect, 2.0 * u, QColor('#0e1320' if is_ps else '#101218'), ui.LINE)
            pad_hint = 'DUALSENSE TOUCHPAD · WISCHEN & TIPPEN' if is_ps else 'TOUCHPAD · TIPPEN = KLICK'
            w.text(p, pad_hint, self.pad_rect.x(), self.pad_rect.center().y() - 1.2 * u,
                   ('u', 1.5, 700, .14), QColor(255, 255, 255, 46), self.pad_rect.width(), 1)
            w.box(p, self.scroll_rect, 1.8 * u, ui.PANEL, ui.LINE)
            # Scroll ticks
            p.setPen(QPen(QColor(255, 255, 255, 48), .22 * u))
            ty = self.scroll_rect.y() + 4 * u
            while ty < self.scroll_rect.bottom() - 3 * u:
                p.drawLine(QPointF(self.scroll_rect.x() + 2.2 * u, ty), QPointF(self.scroll_rect.right() - 2.2 * u, ty))
                ty += 2.6 * u
            y += pad_h + 1.2 * u
            # Bottom action buttons
            bw = (cw - 2 * 1.2 * u) / 3
            bottom_btns = (
                (('Touchpad-Klick', lambda: (w.haptic(), w.post('api/key', {'code': 20, 'mods': []})), False),
                 ('Wischen halten', self._toggle_drag, self.drag_lock),
                 ('Vollbild', lambda: (w.haptic(), w.post('api/key', {'code': 87, 'mods': []})), False))
                if is_ps else
                (('Linksklick', lambda: (w.haptic(), w.post('api/mouse', {'btn': 'left', 'action': 'click'})), False),
                 ('Halten / Ziehen', self._toggle_drag, self.drag_lock),
                 ('Rechtsklick', lambda: (w.haptic(), w.post('api/mouse', {'btn': 'right', 'action': 'click'})), False))
            )
            for bi, (lbl, fn, hi) in enumerate(bottom_btns):
                br = QRectF(x0 + bi * (bw + 1.2 * u), y, bw, 5.2 * u)
                w.capsule(p, br, ui.FOCUS if hi else ui.RAISED, None if hi else ui.LINE)
                w.text(p, lbl, br.x(), br.y(), ('u', 1.85, 700 if hi else 600), ui.INK if hi else ui.TEXT, bw, 1, 5.2 / 1.85)
                w.hit(br, fn, name='mbtn:' + lbl)

        w.button(p, QRectF(x0, bottom - 5.4 * u, cw, 5.4 * u), 'Spiel beenden', w.confirm_quit,
                 ('u', 2.0, 600), ui.WARN, ui.faded(ui.WARN, .14), None, 1.4)
        return True
