"""Authentic In-Game Visual Companion Decks ("Echte Spiel-Optik") for Native Ports & MS-DOS Classics on the AYN Thor:
1. Dungeon Master I & II ('dm_runes'): FTL chiseled granite dungeon wall, twin torches, interactive 4×6 glowing Rune
   Caster with live spell decoder, 3×2 dungeon movement tiles & stone-inlaid Touch-Trackpad (/api/mouse + Drag-Lock).
2. Die Siedler II: Gold Edition ('settlers2'): Blue Byte Roman travertine marble & carved oak tablet with golden laurel
   wreath, riveted sandstone command tiles, visual Gold-to-General chain & live Touch-Trackpad.
3. Warcraft II + Beyond the Dark Portal ('warcraft2'): Blizzard 1995 chiseled stone & gold/iron sidebar with live
   ALLIANZ ⇄ HORDE faction skin toggle, Gold/Holz/Öl bar, 1–9 shield groups, 3×3 command card & live Touch-Trackpad.
4. Heroes of Might & Magic II Gold ('homm2'): New World Computing royal stained-glass, velvet & gilded filigree tome
   with faceted corner gems, gothic hero crests, Roland/Archibald chronicle & live Touch-Trackpad.
5. Star Wars: Dark Forces ('darkforces'): Kyle Katarn's Imperial durasteel octagonal datapad with phosphor-green scanline
   CRT, F5–F8 gear LEDs, 10-weapon blaster matrix & 14 Rebel ops dossiers.
6. Blood: One Unit Whole Blood ('blood'): Caleb's gothic crypt & tarnished brass Cabal altar with pointed-arch weapon
   plaques, Cabal artifacts & 4 Blood episodes.
7. Duke Nukem 3D: Atomic Edition ('duke3d'): 3D Realms EDF titanium steel & diagonal yellow/black hazard-stripe console
   with Atomic radiation trefoil, LED weapon rack, Jetpack/HoloDuke inventory & 4 Atomic episodes.
8. Star Wars: X-Wing CD ('xwing'): Incom T-65 Rebel cockpit avionics MFD with vector Targeting Computer reticle,
   S-Foil & forward/aft deflector shield scope, ELS Laser/Shield/Engine power bars & flight switches."""
import json, math, os, socket, time
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainterPath, QPen, QPolygonF, QRadialGradient
from decks import mister_art
from decks.mister_art import draw_pix, get_art
from decks.native_base import CompanionBase, qcol

EV_KEY = {
    'Escape': 1, '1': 2, '2': 3, '3': 4, '4': 5, '5': 6, '6': 7, '7': 8, '8': 9, '9': 10, '0': 11,
    'minus': 12, 'equal': 13, 'BackSpace': 14, 'Tab': 15,
    'q': 16, 'w': 17, 'e': 18, 'r': 19, 't': 20, 'y': 21, 'u': 22, 'i': 23, 'o': 24, 'p': 25,
    'bracketleft': 26, 'bracketright': 27, 'Return': 28,
    'a': 30, 's': 31, 'd': 32, 'f': 33, 'g': 34, 'h': 35, 'j': 36, 'k': 37, 'l': 38,
    'semicolon': 39, 'apostrophe': 40,
    'z': 44, 'x': 45, 'c': 46, 'v': 47, 'b': 48, 'n': 49, 'm': 50, 'comma': 51, 'period': 52, 'slash': 53,
    'space': 57,
    'F1': 59, 'F2': 60, 'F3': 61, 'F4': 62, 'F5': 63, 'F6': 64, 'F7': 65, 'F8': 66, 'F9': 67, 'F10': 68,
    'F11': 87, 'F12': 88, 'KP_Subtract': 74, 'KP_Add': 78, 'Home': 102, 'Up': 103, 'Page_Up': 104,
    'Left': 105, 'Right': 106, 'Down': 108, 'Page_Down': 109, 'Delete': 111,
}


# ---- Shared Helpers: 3D Bevels, Rivets, Hazard Stripes & Live /api/mouse Trackpad -----------------------------------
def draw_bevel_slab(p, rect, fill_hex, hi_hex, lo_hex, bw=2.0, rivets=False, rivet_hex='#eab308', tex=None, tex_alpha=0.88):
    l, t, r, b = rect.left(), rect.top(), rect.right(), rect.bottom()
    p.fillRect(rect, qcol(fill_hex))
    if tex is not None and not tex.isNull():
        draw_pix(p, tex, rect, fit='tile', alpha=tex_alpha)
    p.setPen(QPen(qcol(hi_hex), bw))
    p.drawLine(QPointF(l, t), QPointF(r, t))
    p.drawLine(QPointF(l, t), QPointF(l, b))
    p.setPen(QPen(qcol(lo_hex), bw))
    p.drawLine(QPointF(l, b), QPointF(r, b))
    p.drawLine(QPointF(r, t), QPointF(r, b))
    if rivets:
        p.setPen(QPen(qcol('#000000', 0.65), 1.0))
        p.setBrush(qcol(rivet_hex))
        off = max(4.0, bw * 2.4)
        rad = max(2.2, bw * 1.05)
        for rx, ry in ((l + off, t + off), (r - off, t + off), (l + off, b - off), (r - off, b - off)):
            p.drawEllipse(QPointF(rx, ry), rad, rad)


def draw_hazard_bar(p, rect, stripe_w=14.0, yellow='#eab308', dark='#111317'):
    p.save()
    p.setClipRect(rect)
    p.fillRect(rect, qcol(dark))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(qcol(yellow))
    x = rect.left() - rect.height()
    while x < rect.right() + rect.height():
        poly = QPolygonF([
            QPointF(x, rect.bottom()),
            QPointF(x + stripe_w, rect.bottom()),
            QPointF(x + stripe_w + rect.height(), rect.top()),
            QPointF(x + rect.height(), rect.top()),
        ])
        p.drawPolygon(poly)
        x += stripe_w * 2.0
    p.restore()


def draw_crt_scanlines(p, rect, col_hex='#22c55e', alpha=0.06):
    p.save()
    p.setClipRect(rect)
    p.setPen(QPen(qcol(col_hex, alpha), 1.0))
    y = rect.top() + 2.0
    while y < rect.bottom():
        p.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
        y += 3.0
    p.restore()


class _GameStyleDeck(CompanionBase):
    """Base with dual-channel command dispatch (thor_rts_pad UDP + /api/key + live /api/mouse + UDP 8782 telemetry)."""
    USE_RTS_UDP = False
    TELEMETRY_PORT = 8782

    def __init__(self, w):
        super().__init__(w, self.KEY)
        self.pad_rect = QRectF()
        self.drag_lock = False
        self._tp_active = False
        self._tp_last = None
        self._tp_down_at = 0.0
        self._tp_moved = 0.0
        self.live_tele = {}
        self._tele_ts = 0.0
        self._tele_sock = None
        self._tele_timer = None
        if os.environ.get('QT_QPA_PLATFORM') != 'offscreen':
            self._start_telemetry_listener()

    def _start_telemetry_listener(self):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if hasattr(socket, 'SO_REUSEPORT'):
                try:
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
                except OSError:
                    pass
            s.bind(('127.0.0.1', self.TELEMETRY_PORT))
            s.setblocking(False)
            self._tele_sock = s
            t = QTimer(self.w)
            t.setInterval(240)
            t.timeout.connect(self._poll_telemetry)
            t.start()
            self._tele_timer = t
        except OSError:
            self._tele_sock = None

    def ingest_telemetry(self, payload):
        """Parse a UDP JSON telemetry packet (bytes/str/dict) and store if matching this game deck."""
        if isinstance(payload, (bytes, bytearray)):
            try:
                payload = json.loads(payload.decode('utf-8', 'ignore'))
            except ValueError:
                return False
        elif isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except ValueError:
                return False
        if not isinstance(payload, dict) or payload.get('g') != self.KEY:
            return False
        changed = (payload != self.live_tele)
        self.live_tele = payload
        self._tele_ts = time.time()
        return changed

    def _poll_telemetry(self):
        if self._tele_sock is None:
            return
        dirty = False
        while True:
            try:
                pkt, _ = self._tele_sock.recvfrom(1024)
            except (BlockingIOError, OSError):
                break
            if self.ingest_telemetry(pkt):
                dirty = True
        if dirty:
            self.w.update()

    def live_telemetry(self):
        if self.live_tele and (time.time() - self._tele_ts) < 12.0 and self.live_tele.get('g') == self.KEY:
            return self.live_tele
        return {}

    def close(self):
        if self._tele_timer is not None:
            self._tele_timer.stop()
            self._tele_timer = None
        if self._tele_sock is not None:
            try:
                self._tele_sock.close()
            except OSError:
                pass
            self._tele_sock = None
        if self.drag_lock:
            self.w.post('api/mouse', {'btn': 'left', 'action': 'up'})
            self.drag_lock = False
        super().close()

    def send_cmd(self, spec, toast=None):
        self.w.haptic()
        if self.USE_RTS_UDP:
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                    s.sendto(spec.encode('utf-8'), ('127.0.0.1', 8781))
            except OSError:
                pass
        if spec.startswith('KEY:') and not self.USE_RTS_UDP:
            parts = [x for x in spec[4:].split('+') if x]
            mods = []
            for m in parts[:-1]:
                if 'Control' in m:
                    mods.append('ctrl')
                elif 'Shift' in m:
                    mods.append('shift')
                elif 'Alt' in m:
                    mods.append('alt')
            kname = parts[-1] if parts else ''
            if kname in EV_KEY:
                self.w.post('api/key', {'code': EV_KEY[kname], 'mods': mods})
        elif spec.startswith('CLICK:'):
            b_num = int(spec.split(':')[1])
            if b_num == 1:
                self.w.post('api/mouse', {'btn': 'left', 'action': 'click'})
            elif b_num == 3:
                self.w.post('api/mouse', {'btn': 'right', 'action': 'click'})
            elif b_num in (4, 5):
                self.w.post('api/mouse', {'wheel': 1 if b_num == 4 else -1})
        if toast:
            self.w.toast(toast)
        self.w.update()

    def send_seq(self, specs, toast=None):
        """Send a short sequence of commands (e.g. double F-key tap in Worms for secondary weapon)."""
        import threading
        self.w.haptic()
        def _worker():
            for idx, sp in enumerate(specs):
                if idx > 0:
                    time.sleep(0.075)
                if sp.startswith('KEY:'):
                    parts = [x for x in sp[4:].split('+') if x]
                    mods = [('ctrl' if 'Control' in m else ('shift' if 'Shift' in m else 'alt')) for m in parts[:-1]]
                    kname = parts[-1] if parts else ''
                    if kname in EV_KEY:
                        self.w.post('api/key', {'code': EV_KEY[kname], 'mods': mods})
        threading.Thread(target=_worker, daemon=True).start()
        if toast:
            self.w.toast(toast)
        self.w.update()

    def type_phrase(self, phrase, toast=None):
        """Type an ASCII parser phrase (such as Infocom 'LOOK\\n' or 'EXAMINE ') into DOSBox / Mini vMac."""
        import threading
        self.w.haptic()
        def _worker():
            for ch in phrase:
                if ch == '\n':
                    self.w.post('api/key', {'code': EV_KEY['Return'], 'mods': []})
                elif ch == ' ':
                    self.w.post('api/key', {'code': EV_KEY['space'], 'mods': []})
                else:
                    low = ch.lower()
                    if low in EV_KEY:
                        self.w.post('api/key', {'code': EV_KEY[low], 'mods': []})
                time.sleep(0.028)
        threading.Thread(target=_worker, daemon=True).start()
        if toast:
            self.w.toast(toast)
        self.w.update()

    def toggle_drag_lock(self):
        self.drag_lock = not self.drag_lock
        self.w.haptic()
        act = 'down' if self.drag_lock else 'up'
        self.w.post('api/mouse', {'btn': 'left', 'action': act})
        self.w.update()

    def press(self, pos):
        if not self.is_tools_tab():
            if pos is None:
                if self._tp_active:
                    if self._tp_moved < 8.5 and (time.time() - self._tp_down_at) < 0.28:
                        self.w.haptic()
                        self.w.post('api/mouse', {'btn': 'left', 'action': 'click'})
                        if self.USE_RTS_UDP:
                            try:
                                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                                    s.sendto(b'CLICK:1', ('127.0.0.1', 8781))
                            except OSError:
                                pass
                    self._tp_active = False
                    self._tp_last = None
                    return
            elif not self.pad_rect.isEmpty() and self.pad_rect.contains(pos):
                self._tp_active = True
                self._tp_last = pos
                self._tp_down_at = time.time()
                self._tp_moved = 0.0
                return
        super().press(pos)

    def move(self, pos):
        if self._tp_active and self._tp_last is not None:
            dx = pos.x() - self._tp_last.x()
            dy = pos.y() - self._tp_last.y()
            self._tp_moved += abs(dx) + abs(dy)
            if abs(dx) >= 0.75 or abs(dy) >= 0.75:
                self._tp_last = pos
                gain = min(2.35, 1.18 + (abs(dx) + abs(dy)) * 0.024)
                ix, iy = round(dx * gain), round(dy * gain)
                if ix or iy:
                    self.w.post('api/mouse', {'dx': ix, 'dy': iy})
            return True
        return super().move(pos)

    def draw_trackpad_surface(self, p, rect, fill_hex, hi_hex, lo_hex, accent_hex, label_txt, drag_label='Halten'):
        """Render an in-world styled live Touch-Trackpad with crosshair grid and L-Click / R-Click / Drag-Lock bar."""
        w, u = self.w, self.w.u
        btn_h = 4.3 * u
        pad_r = QRectF(rect.x(), rect.y(), rect.width(), max(9.0 * u, rect.height() - btn_h - 0.7 * u))
        self.pad_rect = pad_r
        draw_bevel_slab(p, pad_r, fill_hex, lo_hex, hi_hex, bw=2.0, rivets=True, rivet_hex=accent_hex)
        # Subtle crosshair + grid inside trackpad
        p.setPen(QPen(qcol(accent_hex, 0.16), 1.0, Qt.PenStyle.DashLine))
        cx, cy = pad_r.center().x(), pad_r.center().y()
        p.drawLine(QPointF(pad_r.left() + 1.5 * u, cy), QPointF(pad_r.right() - 1.5 * u, cy))
        p.drawLine(QPointF(cx, pad_r.top() + 1.2 * u), QPointF(cx, pad_r.bottom() - 1.2 * u))
        p.setPen(QPen(qcol(accent_hex, 0.30), 1.3))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(cx, cy), 1.8 * u, 1.8 * u)
        w.text(p, label_txt, pad_r.x() + 1.0 * u, pad_r.y() + 0.7 * u, ('d', 1.42, 700, .06),
               qcol(accent_hex, 0.80), pad_r.width() - 2.0 * u, 1)
        w.text(p, 'WISCHEN = MAUSZEIGER  ·  TIPPEN = LINKSKLICK', pad_r.x() + 1.0 * u, pad_r.bottom() - 2.3 * u,
               ('d', 1.26, 700, .05), qcol('#e2e8f0', 0.52), pad_r.width() - 2.0 * u, 1)

        by = pad_r.bottom() + 0.7 * u
        gap = 0.65 * u
        bw = (rect.width() - gap * 2) / 3
        btns = (
            ('LINKS-KLICK', lambda: self.send_cmd('CLICK:1'), False),
            (f'● {drag_label.upper()}' if self.drag_lock else drag_label.upper(), self.toggle_drag_lock, self.drag_lock),
            ('RECHTS-KLICK', lambda: self.send_cmd('CLICK:3'), False),
        )
        for i, (bl, bfn, active) in enumerate(btns):
            br = QRectF(rect.x() + i * (bw + gap), by, bw, btn_h)
            draw_bevel_slab(p, br, accent_hex if active else fill_hex, hi_hex, lo_hex, bw=1.6)
            self.txt_mid(p, bl, br, ('d', 1.52, 700, .03), qcol('#090b10' if active else '#f8fafc'))
            w.hit(br, bfn, name=f'{self.KEY}:padbtn:{i}')


# =====================================================================================================================
# 1. DUNGEON MASTER I & II ('dm_runes') — FTL 1987 Chiseled Granite Crypt, Torches, 4×6 Rune Matrix & Mouse Slab
# =====================================================================================================================
DM_RUNE_ROWS = (
    ('KRAFT', ('LO', 'UM', 'ON', 'EE', 'PAL', 'MON')),
    ('ELEMENT', ('YA', 'VI', 'OH', 'FUL', 'DES', 'ZO')),
    ('FORM', ('VEN', 'EW', 'KATH', 'IR', 'BRO', 'GOR')),
    ('RICHTUNG', ('KU', 'ROS', 'DAIN', 'NETA', 'RA', 'SAR')),
)

DM_SPELLS = (
    (('FUL',), 'Magische Fackel', 'Erhellt das Verlies für mehrere Minuten'),
    (('OH', 'IR', 'RA'), 'Starkes Dauerlicht', 'Helles Licht ohne Fackelverbrauch'),
    (('FUL', 'IR'), 'Feuerball', 'Klassischer Explosionszauber nach vorn'),
    (('ZO',), 'Tür-Zauber (Zo)', 'Öffnet Knopftüren & magische Schlösser aus der Ferne'),
    (('VI',), 'Heiltrank (Vi)', 'Leere Flasche (Flask) in die Hand -> heilt Lebenspunkte!'),
    (('YA',), 'Ausdauertrank (Ya)', 'Leere Flasche in die Hand -> füllt Stamina voll auf'),
    (('VI', 'BRO'), 'Gegengift (Vi Bro)', 'Leere Flasche in die Hand -> heilt Vergiftungen'),
    (('ZO', 'BRO', 'RA'), 'Manatrank (Dane)', 'Leere Flasche in die Hand -> stellt Mana wieder her'),
    (('YA', 'IR'), 'Gruppen-Schild', 'Erhöht Rüstungsschutz der gesamten Gruppe'),
    (('FUL', 'BRO', 'NETA'), 'Feuerschild', 'Schützt alle 4 Champions vor Feuerbällen & Drachenatem'),
    (('DES', 'EW'), 'Geister schwächen', 'Verletzt immaterielle Geister & Gespenster (Non-Material!)'),
    (('YA', 'BRO', 'ROS'), 'Magische Fußspuren', 'Zeigt den zurückgelegten Weg im Labyrinth leuchtend an'),
)

DM_LEVELS = (
    ('dm_l1', 'Ebene 1 · Hall of Champions', '4 Helden aus den Wandspiegeln erwecken (Stamm / Reincarnate)'),
    ('dm_l2', 'Ebene 2–3 · Choose Your Door', 'Kompass, erste Goldschlüssel & leere Trankflaschen sichern'),
    ('dm_l4', 'Ebene 4–5 · Würmer & Riddle Room', ' Vier Rätselnischen lösen -> Gold Key'),
    ('dm_l6', 'Ebene 6–7 · Tomb of the Firestaff', 'Ra-Schlüssel sammeln & den unvollendeten Firestaff bergen'),
    ('dm_l8', 'Ebene 8–10 · Geister, Ratten & Skorpione', 'Vorpal Blade bzw. Des-Ew gegen Geister + Skeleton-Key-Treppe'),
    ('dm_l11', 'Ebene 11–12 · Schwarze Flamme & Ritter', 'Master Key & Power Gem -> Firestaff vollständig vereinen!'),
    ('dm_l13', 'Ebene 13–14 · Lord Chaos & Roter Drache', 'Lord Chaos mit Fluxcage einkesseln und mit Fuse verschmelzen!'),
    ('dm_2', 'Dungeon Master II · Skullkeep', 'Regenwelt, Händler-System & Sturm auf Dragoths Festung'),
)


class DmRunesDeck(_GameStyleDeck):
    KEY = 'dm_runes'
    TABS = ('Runen & Maus', 'Spruchrolle', '14 Ebenen', 'Werkzeuge')

    def __init__(self, w):
        super().__init__(w)
        self.chant = ['LO', 'FUL', 'IR', None]  # Power, Element, Form, Alignment

    def _draw_torch(self, p, cx, cy, u):
        # Iron wall bracket + wooden torch + glowing flame
        p.setPen(Qt.PenStyle.NoPen)
        glow = QRadialGradient(QPointF(cx, cy - 0.8 * u), 3.4 * u)
        glow.setColorAt(0.0, qcol('#fb923c', 0.45))
        glow.setColorAt(0.6, qcol('#dc2626', 0.16))
        glow.setColorAt(1.0, qcol('#000000', 0.0))
        p.setBrush(QBrush(glow))
        p.drawEllipse(QPointF(cx, cy - 0.8 * u), 3.4 * u, 3.4 * u)
        p.setBrush(qcol('#5c4028'))
        p.drawRect(QRectF(cx - 0.28 * u, cy, 0.56 * u, 2.2 * u))
        p.setBrush(qcol('#f97316'))
        flame = QPolygonF([QPointF(cx, cy - 2.0 * u), QPointF(cx + 0.72 * u, cy - 0.2 * u),
                           QPointF(cx, cy + 0.2 * u), QPointF(cx - 0.72 * u, cy - 0.2 * u)])
        p.drawPolygon(flame)
        p.setBrush(qcol('#fef08a'))
        core = QPolygonF([QPointF(cx, cy - 1.3 * u), QPointF(cx + 0.36 * u, cy - 0.2 * u),
                          QPointF(cx, cy + 0.05 * u), QPointF(cx - 0.36 * u, cy - 0.2 * u)])
        p.drawPolygon(core)

    def _decode_chant(self):
        seq = tuple(x for x in self.chant[1:] if x)
        pwr = self.chant[0] or 'LO'
        for pat, name, desc in DM_SPELLS:
            if seq == pat:
                return f'[{pwr}] + {" · ".join(seq)}  →  {name.upper()}', desc
        if seq:
            return f'[{pwr}] + {" · ".join(seq)}', 'Runen oben im Spiel rechts oben anklicken (Linker Stick / Trackpad)'
        return f'Kraftstufe [{pwr}] bereit', 'Wähle Element-, Form- & Richtungsrunen auf der Steintafel'

    def _draw_stone_wall(self, p, W, H, u):
        p.fillRect(0, 0, W, H, qcol('#1b1a18'))
        bw, bh = 12.0 * u, 5.4 * u
        row = 0
        y = 0.0
        while y < H:
            off = (bw * 0.5) if (row % 2) else 0.0
            x = -off
            while x < W:
                r = QRectF(x + 1, y + 1, bw - 2, bh - 2)
                shade = '#282623' if ((int(x / bw) + row) % 2 == 0) else '#23211e'
                draw_bevel_slab(p, r, shade, '#3b3833', '#121110', bw=1.2)
                x += bw
            y += bh
            row += 1

    def paint(self, p):
        w, u = self.w, self.w.u
        W, H = w.width(), w.height()
        self.pad_rect = QRectF()
        self._draw_stone_wall(p, W, H, u)

        # Chiseled FTL Dungeon Stone Header with Twin Torches
        hdr = QRectF(1.2 * u, 0.8 * u, W - 2.4 * u, 9.8 * u)
        draw_bevel_slab(p, hdr, '#2b2824', '#524d46', '#11100e', bw=2.4, rivets=True, rivet_hex='#a8a29e')
        self._draw_torch(p, 4.4 * u, 3.6 * u, u)
        self._draw_torch(p, W - 4.4 * u, 3.6 * u, u)
        w.text(p, 'DUNGEON MASTER  ·  FTL RUNEN-ALTAR', 7.8 * u, 1.35 * u, ('d', 2.45, 700, .06), qcol('#fde68a'), W - 15.6 * u, 1)
        w.text(p, 'LINKER STICK & TRACKPAD = MAUS  ·  A/B = KLICK  ·  STEUERKREUZ = SCHRITTE', 7.8 * u, 4.15 * u,
               ('d', 1.34, 700, .05), qcol('#38bdf8'), W - 15.6 * u, 1)

        tw = (W - 6.8 * u) / len(self.TABS)
        for i, lbl in enumerate(self.TABS):
            tr = QRectF(3.4 * u + i * tw + 0.3 * u, 6.2 * u, tw - 0.6 * u, 3.7 * u)
            on = (i == self.tab)
            draw_bevel_slab(p, tr, '#0c1926' if on else '#211f1c',
                            '#38bdf8' if on else '#44403c', '#070b12' if on else '#121110', bw=1.8)
            self.txt_mid(p, lbl.upper(), tr, ('d', 1.65, 700, .04), qcol('#38bdf8' if on else '#d6d3d1'))
            w.hit(tr, lambda i=i: self.set_tab(i), name=f'dm:tab:{i}')

        top = hdr.bottom() + 1.0 * u
        if self.is_tools_tab():
            self.paint_tools_embedded(p, top, '#181715')
            return True
        if self.tab == 0:
            self._paint_altar(p, top, W, H, u)
        elif self.tab == 1:
            self._paint_grimoire(p, top, W, H, u)
        else:
            self._paint_levels(p, top, W, H, u)
        return True

    def _paint_altar(self, p, y, W, H, u):
        w = self.w
        x0, cw = 1.6 * u, W - 3.2 * u
        left_w = cw * 0.56
        right_x = x0 + left_w + 1.2 * u
        right_w = cw - left_w - 1.2 * u

        # Left column: FTL Obsidian Cyan Chant Bar + 4x6 Glowing Stone Rune Table
        chant_r = QRectF(x0, y, left_w, 7.2 * u)
        draw_bevel_slab(p, chant_r, '#060c12', '#1e293b', '#38bdf8', bw=2.0)
        headline, sub_desc = self._decode_chant()
        w.text(p, headline, chant_r.x() + 1.2 * u, chant_r.y() + 0.75 * u, ('d', 1.85, 700, .04), qcol('#38bdf8'), left_w - 9.4 * u)
        w.text(p, sub_desc, chant_r.x() + 1.2 * u, chant_r.y() + 3.85 * u, ('u', 1.32, 500), qcol('#cbd5e1'), left_w - 9.4 * u)
        clr_r = QRectF(chant_r.right() - 7.8 * u, chant_r.y() + 1.1 * u, 6.8 * u, 5.0 * u)
        draw_bevel_slab(p, clr_r, '#292524', '#57534e', '#11100e', bw=1.5)
        self.txt_mid(p, '⌫ NEU', clr_r, ('d', 1.5, 700), qcol('#fca5a5'))
        w.hit(clr_r, lambda: (setattr(self, 'chant', [self.chant[0] or 'LO', None, None, None]), w.haptic(), w.update()), name='dm:clr')

        ry = chant_r.bottom() + 0.9 * u
        avail_h = H - ry - 1.4 * u
        row_h = (avail_h - 3 * 0.65 * u) / 4
        for r_idx, (r_label, runes) in enumerate(DM_RUNE_ROWS):
            lbl_w = 8.4 * u
            lr = QRectF(x0, ry + r_idx * (row_h + 0.65 * u), lbl_w, row_h)
            draw_bevel_slab(p, lr, '#23201d', '#3f3b36', '#12100e', bw=1.4)
            self.txt_mid(p, r_label, lr, ('d', 1.28, 700, .04), qcol('#d6c29f'))
            rw = (left_w - lbl_w - 0.6 * u - 5 * 0.5 * u) / 6
            for c_idx, r_name in enumerate(runes):
                bx = x0 + lbl_w + 0.6 * u + c_idx * (rw + 0.5 * u)
                br = QRectF(bx, lr.y(), rw, row_h)
                sel = (self.chant[r_idx] == r_name)
                draw_bevel_slab(p, br, '#082f49' if sel else '#2f2c28',
                                '#38bdf8' if sel else '#57534e', '#031525' if sel else '#141311', bw=1.8)
                r_img = mister_art.make_dm_rune_img(r_name, lit=sel)
                if not r_img.isNull():
                    draw_pix(p, r_img, QRectF(br.x() + 0.4 * u, br.y() + row_h * 0.12, br.width() - 0.8 * u, row_h * 0.44))
                    w.text(p, r_name, br.x(), br.y() + row_h * 0.58, ('d', 1.48, 700, .05),
                           qcol('#7dd3fc' if sel else '#f5f5f4'), br.width(), 1)
                else:
                    self.txt_mid(p, r_name, br, ('d', 1.72, 700, .05), qcol('#7dd3fc' if sel else '#f5f5f4'))

                def _tap_rune(ri=r_idx, ci=c_idx, rn=r_name):
                    if ri == 0:
                        self.chant[0] = rn
                        self.send_cmd(f'KEY:{ci + 1}')
                    else:
                        self.chant[ri] = None if self.chant[ri] == rn else rn
                        self.w.haptic()
                        self.w.update()

                w.hit(br, _tap_rune, name=f'dm:rune:{r_idx}:{r_name}')

        # Right column: 3x2 Stone Dungeon Movement & Turn Pad + Quick Utility + Live Stone Touch-Trackpad!
        mv_specs = (
            ('↶ DREHEN', 'KEY:Delete'), ('▲ VOR', 'KEY:Up'), ('↷ DREHEN', 'KEY:Page_Down'),
            ('◀ LINKS', 'KEY:Left'), ('▼ ZURÜCK', 'KEY:Down'), ('▶ RECHTS', 'KEY:Right'),
        )
        m_gap = 0.6 * u
        mw = (right_w - 2 * m_gap) / 3
        mh = 5.0 * u
        for idx, (mlbl, mcmd) in enumerate(mv_specs):
            mr, mc = divmod(idx, 3)
            mrect = QRectF(right_x + mc * (mw + m_gap), y + mr * (mh + m_gap), mw, mh)
            draw_bevel_slab(p, mrect, '#322e2a', '#5c564e', '#141210', bw=1.8)
            self.txt_mid(p, mlbl, mrect, ('d', 1.52, 700, .03), qcol('#fde68a'))
            w.hit(mrect, lambda s=mcmd: self.send_cmd(s), name=f'dm:mv:{idx}')

        uy = y + 2 * (mh + m_gap) + 0.3 * u
        util_specs = (('SPEICHERN', 'KEY:Escape', True), ('SCHLAFEN', 'KEY:space', False), ('PAUSE', 'KEY:p', True))
        for idx, (ulbl, ucmd, g_green) in enumerate(util_specs):
            urect = QRectF(right_x + idx * (mw + m_gap), uy, mw, 4.1 * u)
            draw_bevel_slab(p, urect, '#262320', '#4a453e', '#11100e', bw=1.5)
            gem = mister_art.make_dm_gem_img(g_green)
            draw_pix(p, gem, QRectF(urect.x() + 0.45 * u, urect.y() + 1.15 * u, 1.8 * u, 1.8 * u))
            w.text(p, ulbl, urect.x() + 2.3 * u, urect.y() + 1.15 * u, ('d', 1.24, 700), qcol('#e7e5e4'), urect.width() - 2.6 * u, 1)
            w.hit(urect, lambda s=ucmd: self.send_cmd(s), name=f'dm:ut:{idx}')

        tp_y = uy + 4.9 * u
        tp_rect = QRectF(right_x, tp_y, right_w, H - tp_y - 1.4 * u)
        self.draw_trackpad_surface(p, tp_rect, '#181715', '#44403c', '#0b0a09', '#38bdf8',
                                   'DUNGEON-MAUS & GEGENSTÄNDE', drag_label='Hand halten')

    def _paint_grimoire(self, p, y, W, H, u):
        w = self.w
        x0, cw = 2.2 * u, W - 4.4 * u
        area = QRectF(x0, y, cw, H - y - 1.4 * u)

        def draw_s(top):
            cy = top
            for idx, (pat, name, desc) in enumerate(DM_SPELLS):
                r = QRectF(x0, cy, cw, 6.2 * u)
                if r.bottom() >= area.top() and r.top() <= area.bottom():
                    draw_bevel_slab(p, r, '#2c241b', '#6b533b', '#14100c', bw=1.8, rivets=True, rivet_hex='#d97706')
                    formula = '[KRAFT] + ' + ' · '.join(pat)
                    w.text(p, f'{name}   ({formula})', r.x() + 1.6 * u, r.y() + 0.7 * u, ('d', 1.85, 700), qcol('#fde68a'), cw - 17 * u)
                    w.text(p, desc, r.x() + 1.6 * u, r.y() + 3.4 * u, ('u', 1.42, 400), qcol('#e7d8c5'), cw - 17 * u)
                    use_r = QRectF(r.right() - 14.5 * u, r.y() + 1.1 * u, 13.0 * u, 4.0 * u)
                    draw_bevel_slab(p, use_r, '#082f49', '#38bdf8', '#041726', bw=1.5)
                    self.txt_mid(p, 'AUF ALTAR', use_r, ('d', 1.5, 700), qcol('#7dd3fc'))

                    def _load_sp(pt=pat, nm=name):
                        nxt = [self.chant[0] or 'MON', None, None, None]
                        for sym in pt:
                            for ri in (1, 2, 3):
                                if sym in DM_RUNE_ROWS[ri][1]:
                                    nxt[ri] = sym
                        self.chant = nxt
                        self.set_tab(0)
                        w.toast(f'Spruch geladen: {nm}')

                    w.hit(use_r, _load_sp, name=f'dm:sp:{idx}')
                cy += 6.9 * u
            return cy

        w.scroller(p, 'dm_spells', area, draw_s)

    def _paint_levels(self, p, y, W, H, u):
        w = self.w
        x0, cw = 2.2 * u, W - 4.4 * u
        area = QRectF(x0, y, cw, H - y - 1.4 * u)

        def draw_l(top):
            cy = top
            for cid, title, desc in DM_LEVELS:
                on = self.is_done(cid)
                r = QRectF(x0, cy, cw, 6.4 * u)
                if r.bottom() >= area.top() and r.top() <= area.bottom():
                    draw_bevel_slab(p, r, '#1a2e22' if on else '#262320',
                                    '#4ade80' if on else '#57534e', '#0c1610' if on else '#12100e', bw=1.8)
                    w.text(p, ('✓  ' if on else '◈  ') + title, r.x() + 1.5 * u, r.y() + 0.75 * u,
                           ('d', 1.88, 700), qcol('#86efac' if on else '#fde68a'), cw - 3.0 * u)
                    w.text(p, desc, r.x() + 1.5 * u, r.y() + 3.5 * u, ('u', 1.44, 400), qcol('#d6d3d1'), cw - 3.0 * u)
                    w.hit(r, lambda k=cid: self.toggle_done(k), name=f'dm:{cid}')
                cy += 7.1 * u
            return cy

        w.scroller(p, 'dm_lvls', area, draw_l)


# =====================================================================================================================
# 2. DIE SIEDLER II: GOLD EDITION ('settlers2') — Roman Marble, Carved Oak Beams, Laurel Wreath & Trackpad
# =====================================================================================================================
S2_ACTIONS = (
    ('BAUHILFE', 'Bauplätze [Space]', 'KEY:space', 'ic_build'),
    ('SCHILDER', 'Gebäudenamen [C]', 'KEY:c', 'ic_flag'),
    ('PRODUKTION %', 'Auslastung [S]', 'KEY:s', 'ic_prod'),
    ('POSTKASTEN', 'Meldungen [N]', 'KEY:n', 'ic_post'),
    ('HAUPTQUARTIER', 'Zum HQ [Pos1]', 'KEY:Home', 'ic_hq'),
    ('FENSTER ZU', 'Schließen [Entf]', 'KEY:Delete', 'ic_close'),
    ('TEMPO +', 'Schneller [+]', 'KEY:KP_Add', 'ic_fast'),
    ('PAUSE', 'Anhalten [P]', 'KEY:p', 'ic_pause'),
    ('TEMPO −', 'Langsamer [−]', 'KEY:KP_Subtract', 'ic_slow'),
    ('SPEICHERN', 'Sichern [Strg+S]', 'KEY:Control_L+s', 'ic_save'),
    ('STATISTIK', 'Wirtschaft [F1]', 'KEY:F1', 'ic_econ'),
    ('HAUPTMENÜ', 'Optionen [Esc]', 'KEY:Escape', 'ic_globe'),
)

S2_CHAPTERS = (
    ('s2_c1', 'I · Aufbruch ins Ungewisse', 'Erste Siedlung nach dem Schiffbruch · Holz, Stein & Nahrung'),
    ('s2_c2', 'II · Erste Begegnung', 'Grenzen mit Wachstuben ausdehnen -> erstes Portal im Osten'),
    ('s2_c3', 'III · Der Pass', 'Gebirgspass befestigen, Goldbergwerk & Münzprägerei aufbauen'),
    ('s2_c4', 'IV · Auf hoher See', 'Hafen & Werft errichten -> Expeditionsschiffe zu neuen Inseln'),
    ('s2_c5', 'V · Im Ödland', 'Knappe Rohstoffe & Katapulte an Engpässen klug einsetzen'),
    ('s2_c6', 'VI · Geteiltes Land', 'Zwei-Fronten-Krieg -> Festungen mit Generälen sichern'),
    ('s2_c7', 'VII · Das Schlangenland', 'Lange Nachschubwege mit Eselzucht & Lagern entlasten'),
    ('s2_c8', 'VIII · Die Seenplatten', 'Seehandel und Inselerz für die Waffenproduktion verbinden'),
    ('s2_c9', 'IX · Das Nordland', 'Wikinger-Festungen mit Katapulten & Generälen knacken'),
    ('s2_c10', 'X · Das letzte Tor (Rom)', 'Finale Schlacht ums letzte Portal in die Heimat!'),
    ('s2_gold', 'GOLD · Welt-Feldzug', 'Mission-CD Kontinente: Europa, Asien, Afrika & Amerika'),
)


class Settlers2Deck(_GameStyleDeck):
    KEY = 'settlers2'
    USE_RTS_UDP = True
    TABS = ('Römer-Tafel', '10 Kapitel & Ketten', 'Werkzeuge')

    def _draw_laurel(self, p, cx, cy, u):
        p.setPen(QPen(qcol('#facc15'), 1.8))
        p.setBrush(qcol('#1e4620'))
        p.drawEllipse(QPointF(cx, cy), 2.2 * u, 2.2 * u)
        p.setPen(QPen(qcol('#fde047'), 2.0))
        p.drawArc(QRectF(cx - 1.6 * u, cy - 1.6 * u, 3.2 * u, 3.2 * u), 120 * 16, 130 * 16)
        p.drawArc(QRectF(cx - 1.6 * u, cy - 1.6 * u, 3.2 * u, 3.2 * u), -70 * 16, 130 * 16)
        self.w.text(p, 'II', cx - 1.5 * u, cy - 1.25 * u, ('d', 2.0, 700), qcol('#fef08a'), 3.0 * u, 1)

    def paint(self, p):
        w, u = self.w, self.w.u
        W, H = w.width(), w.height()
        self.pad_rect = QRectF()
        art = get_art('settlers2')
        # Blue Byte Roman travertine stone & emerald marble UI textures from IO.DAT
        p.fillRect(0, 0, W, H, qcol('#1e160f'))
        draw_bevel_slab(p, QRectF(0.7 * u, 0.7 * u, W - 1.4 * u, H - 1.4 * u),
                        '#281d13', '#5c432b', '#100b07', bw=2.5, rivets=True, rivet_hex='#eab308',
                        tex=art.get('back_06'), tex_alpha=0.35)

        hdr = QRectF(1.6 * u, 1.4 * u, W - 3.2 * u, 9.5 * u)
        draw_bevel_slab(p, hdr, '#1a381d', '#4ade80', '#0c1d0e', bw=2.2, rivets=True, rivet_hex='#facc15',
                        tex=art.get('back_04'), tex_alpha=0.82)
        if 'ic_hq' in art:
            draw_pix(p, art['ic_hq'], QRectF(2.8 * u, 2.0 * u, 4.6 * u, 4.2 * u))
        else:
            self._draw_laurel(p, 5.2 * u, 4.1 * u, u)
        w.text(p, 'DIE SIEDLER II  ·  GOLD EDITION', 8.4 * u, 1.8 * u, ('d', 2.45, 700, .05), qcol('#fef3c7'), W * 0.58)
        tele = self.live_telemetry()
        if tele:
            t_str = (f"● LIVE  ·  HOLZ {tele.get('boards', 0)}  ·  STEIN {tele.get('stones', 0)}  ·  "
                     f"KOHLE {tele.get('coal', 0)}  ·  GOLD {tele.get('gold', 0)}  ·  MÜNZEN {tele.get('coins', 0)}  ·  "
                     f"HEER {tele.get('soldiers', 0)} ({tele.get('generals', 0)} GEN.)")
            w.text(p, t_str, 8.4 * u, 4.5 * u, ('d', 1.30, 700, .04), qcol('#fde047'), hdr.width() - 9.8 * u)
        else:
            w.text(p, 'RETURN TO THE ROOTS  ·  ORIGINAL BLUE-BYTE RÖMER-TAFEL', 8.4 * u, 4.5 * u, ('d', 1.38, 700, .06), qcol('#86efac'), W * 0.58)

        tw = (hdr.width() - 2.8 * u) / len(self.TABS)
        for i, lbl in enumerate(self.TABS):
            tr = QRectF(hdr.x() + 1.4 * u + i * tw + 0.3 * u, 6.6 * u, tw - 0.6 * u, 3.6 * u)
            on = (i == self.tab)
            draw_bevel_slab(p, tr, '#eab308' if on else '#3b2b1d',
                            '#fef08a' if on else '#6b5139', '#854d0e' if on else '#1c140d', bw=1.8,
                            tex=None if on else art.get('back_08'), tex_alpha=0.72)
            self.txt_mid(p, lbl.upper(), tr, ('d', 1.62, 700, .04), qcol('#1c1208' if on else '#f5e6cc'))
            w.hit(tr, lambda i=i: self.set_tab(i), name=f's2:tab:{i}')

        top = hdr.bottom() + 1.1 * u
        if self.is_tools_tab():
            self.paint_tools_embedded(p, top, '#1e160f')
            return True
        if self.tab == 0:
            x0, cw = 2.0 * u, W - 4.0 * u
            lw = cw * 0.56
            rx = x0 + lw + 1.2 * u
            rw = cw - lw - 1.2 * u
            gap = 0.75 * u
            bw = (lw - 2 * gap) / 3
            bh = (H - top - 2.0 * u - 3 * gap) / 4
            for idx, (lbl, sub, cmd, ic_key) in enumerate(S2_ACTIONS):
                r_i, c_i = divmod(idx, 3)
                br = QRectF(x0 + c_i * (bw + gap), top + r_i * (bh + gap), bw, bh)
                draw_bevel_slab(p, br, '#3d2e1e', '#8c6b48', '#1a120b', bw=2.0, rivets=True, rivet_hex='#d97706',
                                tex=art.get('back_08'), tex_alpha=0.78)
                ic = art.get(ic_key)
                if ic is not None and not ic.isNull():
                    draw_pix(p, ic, QRectF(br.x() + 0.8 * u, br.y() + bh * 0.11, bw - 1.6 * u, bh * 0.42))
                    w.text(p, lbl, br.x() + 0.4 * u, br.y() + bh * 0.56, ('d', 1.44, 700, .02), qcol('#fef3c7'), bw - 0.8 * u, 1)
                    w.text(p, sub, br.x() + 0.4 * u, br.y() + bh * 0.77, ('u', 1.05, 600), qcol('#bbf7d0'), bw - 0.8 * u, 1)
                else:
                    w.text(p, lbl, br.x() + 0.5 * u, br.y() + bh * 0.16, ('d', 1.62, 700, .03), qcol('#fef3c7'), bw - 1.0 * u, 1)
                    w.text(p, sub, br.x() + 0.5 * u, br.y() + bh * 0.54, ('u', 1.18, 600), qcol('#86efac'), bw - 1.0 * u, 1)
                w.hit(br, lambda s=cmd: self.send_cmd(s), name=f's2:act:{idx}')

            # Zoom bar + Roman Marble Trackpad on right
            zw = (rw - gap) / 2
            for zi, (zl, zc, zik) in enumerate((('ÜBERSICHT [−]', 'CLICK:5', 'ic_zout'), ('NAHANSICHT [+]', 'CLICK:4', 'ic_zin'))):
                zr = QRectF(rx + zi * (zw + gap), top, zw, 4.4 * u)
                draw_bevel_slab(p, zr, '#1f3f23', '#4ade80', '#0e2011', bw=1.8, tex=art.get('back_04'), tex_alpha=0.75)
                zic = art.get(zik) or art.get('ic_zoom')
                if zic is not None and not zic.isNull():
                    draw_pix(p, zic, QRectF(zr.x() + 0.8 * u, zr.y() + 0.55 * u, 3.3 * u, 3.3 * u))
                    w.text(p, zl, zr.x() + 4.3 * u, zr.y() + 1.15 * u, ('d', 1.44, 700), qcol('#fef3c7'), zr.width() - 4.8 * u, 1)
                else:
                    self.txt_mid(p, zl, zr, ('d', 1.52, 700), qcol('#fef3c7'))
                w.hit(zr, lambda s=zc: self.send_cmd(s), name=f's2:zm:{zi}')
            tp_r = QRectF(rx, top + 5.2 * u, rw, H - (top + 5.2 * u) - 2.0 * u)
            self.draw_trackpad_surface(p, tp_r, '#261c13', '#785c3e', '#120c07', '#facc15',
                                       'SIEDLER-BAUZEIGER & WEGE', drag_label='Karte ziehen')
            if 'ic_road' in art:
                draw_pix(p, art['ic_road'], QRectF(tp_r.center().x() - 2.0 * u, tp_r.center().y() - 4.4 * u, 4.0 * u, 3.8 * u), alpha=0.35)
        else:
            self._paint_chronicle(p, top, W, H, u, art)
        return True

    def _paint_chronicle(self, p, y, W, H, u, art=None):
        w = self.w
        art = art or {}
        x0, cw = 2.2 * u, W - 4.4 * u
        chain_r = QRectF(x0, y, cw, 5.6 * u)
        draw_bevel_slab(p, chain_r, '#362819', '#eab308', '#17100a', bw=1.8, tex=art.get('back_08'), tex_alpha=0.68)
        if 'ic_gold' in art and 'ic_sword' in art:
            for ci_i, ik in enumerate(('ic_wood', 'ic_grain', 'ic_coal', 'ic_gold', 'ic_sword')):
                if ik in art:
                    draw_pix(p, art[ik], QRectF(chain_r.x() + 1.2 * u + ci_i * 3.5 * u, chain_r.y() + 0.9 * u, 3.1 * u, 3.8 * u))
            w.text(p, 'GOLD-KETTE:  GOLDBERGWERK + KOHLE → MÜNZPRÄGEREI → GOLDMÜNZEN IN FESTUNG = GENERÄLE!',
                   chain_r.x() + 19.2 * u, chain_r.y() + 1.55 * u, ('d', 1.48, 700), qcol('#fde047'), cw - 20.0 * u)
        else:
            self.txt_mid(p, '★ GOLD-KETTE:  GOLDBERGWERK + KOHLE  →  MÜNZPRÄGEREI  →  GOLDMÜNZEN IN FESTUNG = GENERÄLE!',
                         chain_r, ('d', 1.56, 700, .03), qcol('#fde047'))
        area = QRectF(x0, chain_r.bottom() + 0.9 * u, cw, H - chain_r.bottom() - 2.5 * u)

        def draw_c(top_y):
            cy = top_y
            for cid, title, desc in S2_CHAPTERS:
                on = self.is_done(cid)
                r = QRectF(x0, cy, cw, 6.2 * u)
                if r.bottom() >= area.top() and r.top() <= area.bottom():
                    draw_bevel_slab(p, r, '#1d3a20' if on else '#382a1c',
                                    '#4ade80' if on else '#73573b', '#0d1c0f' if on else '#1a120b', bw=1.8)
                    w.text(p, ('✓  ' if on else '🏛  ') + title, r.x() + 1.5 * u, r.y() + 0.7 * u,
                           ('d', 1.85, 700), qcol('#86efac' if on else '#fef3c7'), cw - 3.0 * u)
                    w.text(p, desc, r.x() + 1.5 * u, r.y() + 3.4 * u, ('u', 1.40, 400), qcol('#e7d3b5'), cw - 3.0 * u)
                    w.hit(r, lambda k=cid: self.toggle_done(k), name=f's2:{cid}')
                cy += 6.9 * u
            return cy

        w.scroller(p, 's2_camp', area, draw_c)


# =====================================================================================================================
# 3. WARCRAFT II ('warcraft2') — Blizzard 1995 Chiseled Stone Sidebar, ALLIANZ ⇄ HORDE Skin, 3×3 Command Card & Pad
# =====================================================================================================================
WC2_COMMANDS = (
    ('ANGRIFF', '[A]', 'KEY:a', 'h_attack', 'o_attack'),
    ('STOPP', '[S]', 'KEY:s', 'h_stop', 'o_stop'),
    ('PATROUILLE', '[P]', 'KEY:p', 'h_patrol', 'o_patrol'),
    ('HALTEN', '[H]', 'KEY:h', 'h_stand', 'o_stand'),
    ('REPARATUR', '[R]', 'KEY:r', 'repair', 'repair'),
    ('ERNTEN', '[G]', 'KEY:g', 'harvest', 'harvest'),
    ('ARBEITER', '[.]', 'KEY:period', 'h_worker', 'o_worker'),
    ('BAUEN', '[B]', 'KEY:b', 'build', 'build'),
    ('HAUPTBAU', '[␣]', 'KEY:space', 'h_castle', 'o_castle'),
)

WC2_CAMPAIGNS = (
    ('wc2_h1', 'Allianz · Tides of Darkness (Akt I–II)', 'Hillsbrad, Southshore & Rettung von Quel’Thalas'),
    ('wc2_h2', 'Allianz · Tides of Darkness (Akt III–IV)', 'Sturm auf Blackrock Spire & Zerstörung des Dunklen Portals'),
    ('wc2_o1', 'Horde · Tides of Darkness (Akt I–II)', 'Zul’Dare, Tol Barad & Verwüstung von Khaz Modan'),
    ('wc2_o2', 'Horde · Tides of Darkness (Akt III–IV)', 'Belagerung von Dalaran & Fall von Lordaeron'),
    ('wc2_dp1', 'Allianz · Beyond the Dark Portal', 'Expedition nach Draenor (Turalyon, Khadgar, Alleria, Danath)'),
    ('wc2_dp2', 'Horde · Beyond the Dark Portal', 'Ner’zhuls Jagd nach den Artefakten neuer Weltenportale'),
)


class Warcraft2Deck(_GameStyleDeck):
    KEY = 'warcraft2'
    USE_RTS_UDP = True
    TABS = ('Kommando-Stein', 'Feldzüge', 'Werkzeuge')

    def __init__(self, w):
        super().__init__(w)
        self._assign_grp = False

    def paint(self, p):
        w, u = self.w, self.w.u
        W, H = w.width(), w.height()
        self.pad_rect = QRectF()
        tele = self.live_telemetry()
        if tele and not getattr(self, '_manual_faction', False) and tele.get('race') in ('orc', 'human'):
            horde = (tele.get('race') == 'orc')
        else:
            horde = bool(self.get_val('horde', 0) or getattr(self, '_horde', False) or getattr(self, 'horde', False))
        art = get_art('warcraft2')
        side_pfx = 'orc' if horde else 'human'
        panel_tex = art.get(f'{side_pfx}_panel')
        bg_c = '#180c0c' if horde else '#0d1420'
        slab_c = '#2b1616' if horde else '#1c2638'
        hi_c = '#ef4444' if horde else '#eab308'
        banner_c = '#651515' if horde else '#172e6e'
        sub_c = '#fca5a5' if horde else '#93c5fd'

        p.fillRect(0, 0, W, H, qcol(bg_c))
        draw_bevel_slab(p, QRectF(0.6 * u, 0.6 * u, W - 1.2 * u, H - 1.2 * u),
                        '#211d1a', '#57534e', '#090807', bw=2.6, rivets=True, rivet_hex=hi_c,
                        tex=panel_tex, tex_alpha=0.58)

        # Warcraft II Top Gold/Lumber/Oil Resource Frame + Faction Toggle
        hdr = QRectF(1.6 * u, 1.3 * u, W - 3.2 * u, 9.6 * u)
        draw_bevel_slab(p, hdr, banner_c, hi_c, '#09090b', bw=2.2, rivets=True, rivet_hex='#facc15',
                        tex=panel_tex, tex_alpha=0.45)
        crest_ic = art.get('o_unit' if horde else 'h_unit')
        tx_hdr = 2.8 * u
        if crest_ic is not None and not crest_ic.isNull():
            ir = QRectF(2.6 * u, 1.85 * u, 4.9 * u, 4.1 * u)
            draw_bevel_slab(p, ir, '#09090b', '#facc15', '#000000', bw=1.5)
            draw_pix(p, crest_ic, QRectF(ir.x() + 2, ir.y() + 2, ir.width() - 4, ir.height() - 4), fit='stretch')
            tx_hdr = 8.2 * u
        fac_lbl = 'HORDE · SCHWARZFELS' if horde else 'ALLIANZ · LORDAERON'
        w.text(p, 'WARCRAFT II  ·  TIDES OF DARKNESS', tx_hdr, 1.75 * u, ('d', 2.38, 700, .05), qcol('#fef08a'), W * 0.50)
        if tele:
            w.text(p, '● LIVE', tx_hdr, 4.45 * u, ('d', 1.32, 700, .04), qcol('#4ade80'), 6.0 * u)
            rx_res = tx_hdr + 6.2 * u
            for r_val, r_lbl, r_key in (
                (tele.get('gold', 0), 'GOLD', 'res_gold'),
                (tele.get('wood', 0), 'HOLZ', 'res_wood'),
                (tele.get('oil', 0), 'ÖL', 'res_oil'),
            ):
                if r_key in art:
                    draw_pix(p, art[r_key], QRectF(rx_res, 4.45 * u, 1.55 * u, 1.55 * u))
                    w.text(p, f'{r_val}', rx_res + 1.8 * u, 4.42 * u, ('m', 1.30, 700), qcol('#fef08a'), 6.8 * u)
                    rx_res += 8.6 * u
                else:
                    w.text(p, f'{r_lbl} {r_val}', rx_res, 4.42 * u, ('m', 1.28, 700), qcol('#fef08a'), 9.2 * u)
                    rx_res += 9.5 * u
            w.text(p, f"EINH. {tele.get('demand', 0)}/{tele.get('supply', 0)}", rx_res + 0.3 * u, 4.42 * u,
                   ('m', 1.28, 700), qcol(sub_c), 11.0 * u)
        elif 'res_gold' in art:
            w.text(p, fac_lbl, tx_hdr, 4.45 * u, ('d', 1.36, 700, .05), qcol(sub_c), 16.0 * u)
            rx_res = tx_hdr + 14.8 * u
            for r_lbl, r_key in (('GOLD', 'res_gold'), ('HOLZ', 'res_wood'), ('ÖL', 'res_oil')):
                if r_key in art:
                    draw_pix(p, art[r_key], QRectF(rx_res, 4.45 * u, 1.55 * u, 1.55 * u))
                w.text(p, r_lbl, rx_res + 1.8 * u, 4.45 * u, ('d', 1.32, 700), qcol('#fde68a'), 5.0 * u)
                rx_res += 6.4 * u
        else:
            w.text(p, f'{fac_lbl}   ·   GOLD   HOLZ   ÖL', tx_hdr, 4.45 * u, ('d', 1.38, 700, .05), qcol(sub_c), W * 0.52)

        fac_btn = QRectF(hdr.right() - 18.5 * u, 1.85 * u, 16.8 * u, 3.8 * u)
        draw_bevel_slab(p, fac_btn, '#1e3a8a' if horde else '#7f1d1d', '#facc15', '#09090b', bw=1.8)
        self.txt_mid(p, '⇄ ZUR ALLIANZ' if horde else '⇄ ZUR HORDE', fac_btn, ('d', 1.48, 700), qcol('#fef08a'))
        w.hit(fac_btn, lambda: (setattr(self, '_manual_faction', True), setattr(self, '_horde', not horde), setattr(self, 'horde', not horde), self.set_val('horde', 0 if horde else 1)), name='wc2:faction')

        tw = (hdr.width() - 2.8 * u) / len(self.TABS)
        for i, lbl in enumerate(self.TABS):
            tr = QRectF(hdr.x() + 1.4 * u + i * tw + 0.3 * u, 6.6 * u, tw - 0.6 * u, 3.6 * u)
            on = (i == self.tab)
            draw_bevel_slab(p, tr, hi_c if on else slab_c, '#fef08a' if on else '#64748b', '#451a03' if on else '#090b10', bw=1.8)
            self.txt_mid(p, lbl.upper(), tr, ('d', 1.62, 700, .04), qcol('#09090b' if on else '#f8fafc'))
            w.hit(tr, lambda i=i: self.set_tab(i), name=f'wc2:tab:{i}')

        top = hdr.bottom() + 1.0 * u
        if self.is_tools_tab():
            self.paint_tools_embedded(p, top, bg_c)
            return True
        if self.tab == 0:
            x0, cw = 2.0 * u, W - 4.0 * u
            # Shield Group Bar 1-9 + Save/Menu
            gap = 0.55 * u
            aw = 10.5 * u
            ar = QRectF(x0, top, aw, 4.6 * u)
            on_g = self._assign_grp
            draw_bevel_slab(p, ar, '#dc2626' if on_g else slab_c, '#fca5a5' if on_g else hi_c, '#111111', bw=1.8)
            self.txt_mid(p, 'STRG+ SET' if on_g else 'TRUPP 1–9', ar, ('d', 1.48, 700), qcol('#ffffff' if on_g else '#fef08a'))
            w.hit(ar, lambda: (setattr(self, '_assign_grp', not self._assign_grp), w.haptic(), w.update()), name='wc2:grp_tog')

            bw = (cw - aw - gap * 12) / 12
            gx = x0 + aw + gap
            for n in range(1, 10):
                gr = QRectF(gx + (n - 1) * (bw + gap), top, bw, 4.6 * u)
                draw_bevel_slab(p, gr, '#451a1a' if on_g else '#292524', hi_c, '#0c0a09', bw=1.7)
                self.txt_mid(p, str(n), gr, ('d', 1.85, 700), qcol('#fef08a'))

                def _pick(num=n):
                    if self._assign_grp:
                        self._assign_grp = False
                        self.send_cmd(f'KEY:Control_L+{num}', f'Trupp {num} formiert!')
                    else:
                        self.send_cmd(f'KEY:{num}')

                w.hit(gr, _pick, name=f'wc2:g:{n}')

            for si, (sl, sc) in enumerate((('F11', 'KEY:F11'), ('F12', 'KEY:F12'), ('MENÜ', 'KEY:F10'))):
                sr = QRectF(gx + (9 + si) * (bw + gap), top, bw, 4.6 * u)
                draw_bevel_slab(p, sr, slab_c, '#94a3b8', '#09090b', bw=1.5)
                self.txt_mid(p, sl, sr, ('d', 1.38, 700), qcol('#e2e8f0'))
                w.hit(sr, lambda s=sc: self.send_cmd(s), name=f'wc2:sys:{si}')

            # Iconic 3x3 Warcraft II Gold-Beveled Command Card on left + Live Trackpad on right
            cy = top + 5.5 * u
            ch_avail = H - cy - 1.8 * u
            lw = cw * 0.48
            rx = x0 + lw + 1.2 * u
            rw = cw - lw - 1.2 * u
            c_gap = 0.7 * u
            cbw = (lw - 2 * c_gap) / 3
            cbh = (ch_avail - 2 * c_gap) / 3
            for idx, (clbl, ckey, ccmd, h_ic, o_ic) in enumerate(WC2_COMMANDS):
                ri, ci = divmod(idx, 3)
                cr = QRectF(x0 + ci * (cbw + c_gap), cy + ri * (cbh + c_gap), cbw, cbh)
                draw_bevel_slab(p, cr, slab_c, '#facc15', '#09090b', bw=2.2, rivets=True, rivet_hex=hi_c,
                                tex=panel_tex, tex_alpha=0.55)
                cameo = art.get(o_ic if horde else h_ic)
                if cameo is not None and not cameo.isNull():
                    # Authentic Blizzard 46x38 cameo inset frame!
                    iw_c = min(cbw - 1.6 * u, cbh * 0.54 * (46.0 / 38.0))
                    ih_c = iw_c * (38.0 / 46.0)
                    ic_r = QRectF(cr.center().x() - iw_c * 0.5, cr.y() + cbh * 0.09, iw_c, ih_c)
                    draw_bevel_slab(p, QRectF(ic_r.x() - 2, ic_r.y() - 2, ic_r.width() + 4, ic_r.height() + 4),
                                    '#09090b', '#b45309', '#fef08a', bw=1.4)
                    draw_pix(p, cameo, ic_r, fit='stretch')
                    w.text(p, f'{clbl} {ckey}', cr.x() + 0.3 * u, ic_r.bottom() + 0.35 * u,
                           ('d', 1.38, 700), qcol('#fef08a'), cbw - 0.6 * u, 1)
                else:
                    w.text(p, clbl, cr.x() + 0.4 * u, cr.y() + cbh * 0.20, ('d', 1.62, 700), qcol('#fef08a'), cbw - 0.8 * u, 1)
                    w.text(p, ckey, cr.x() + 0.4 * u, cr.y() + cbh * 0.58, ('m', 1.22, 700), qcol(sub_c), cbw - 0.8 * u, 1)
                w.hit(cr, lambda s=ccmd: self.send_cmd(s), name=f'wc2:cmd:{idx}')

            tp_wc = QRectF(rx, cy, rw, ch_avail)
            self.draw_trackpad_surface(p, tp_wc, '#161412', hi_c, '#090807', '#facc15',
                                       'KRIEGSRAT-ZEIGER & RAHMENWAHL', drag_label='Auswahl')
            cur_ic = art.get('orc_cursor' if horde else 'human_cursor')
            if cur_ic is not None and not cur_ic.isNull():
                draw_pix(p, cur_ic, QRectF(tp_wc.center().x() - 1.8 * u, tp_wc.center().y() - 4.3 * u, 3.6 * u, 3.6 * u), alpha=0.55)
        else:
            x0, cw = 2.2 * u, W - 4.4 * u
            area = QRectF(x0, top, cw, H - top - 1.8 * u)

            def draw_f(ty):
                cy2 = ty
                for cid, title, desc in WC2_CAMPAIGNS:
                    on = self.is_done(cid)
                    r = QRectF(x0, cy2, cw, 6.4 * u)
                    if r.bottom() >= area.top() and r.top() <= area.bottom():
                        draw_bevel_slab(p, r, '#1a3322' if on else slab_c,
                                        '#4ade80' if on else hi_c, '#09090b', bw=1.8)
                        w.text(p, ('✓  ' if on else '⚔  ') + title, r.x() + 1.5 * u, r.y() + 0.75 * u,
                               ('d', 1.88, 700), qcol('#86efac' if on else '#fef08a'), cw - 3.0 * u)
                        w.text(p, desc, r.x() + 1.5 * u, r.y() + 3.5 * u, ('u', 1.42, 400), qcol('#e2e8f0'), cw - 3.0 * u)
                        w.hit(r, lambda k=cid: self.toggle_done(k), name=f'wc2:{cid}')
                    cy2 += 7.1 * u
                return cy2

            w.scroller(p, 'wc2_camp', area, draw_f)
        return True


# =====================================================================================================================
# 4. HEROES OF MIGHT & MAGIC II: GOLD ('homm2') — Royal Stained-Glass, Gilded Filigree, Corner Gems & Royal Pad
# =====================================================================================================================
H2_COMMANDS = (
    ('NÄCHSTER HELD', 'Durchschalten [H]', 'KEY:h', 'btn_hero'),
    ('PFAD REITEN', 'Bewegen [M]', 'KEY:m', 'btn_move'),
    ('ZAUBERBUCH', 'Magie wirken [C]', 'KEY:c', 'book'),
    ('KÖNIGREICH', 'Übersicht [K]', 'KEY:k', 'btn_kingdom'),
    ('NÄCHSTE BURG', 'Städte [T]', 'KEY:t', 'ic_town'),
    ('ZUG BEENDEN', 'Neue Runde [E]', 'KEY:e', 'btn_end'),
    ('OBELISK-KARTE', 'Puzzle [P]', 'KEY:p', 'btn_puzzle'),
    ('GRABEN', 'Artefakt [D]', 'KEY:d', 'ic_dig'),
    ('AUTO-KAMPF', 'Gefecht [A]', 'KEY:a', 'ic_sword'),
    ('SPEICHERN', 'Sichern [Strg+S]', 'KEY:Control_L+s', 'btn_save'),
    ('LADEN', 'Spielstand [Strg+L]', 'KEY:Control_L+l', 'btn_load'),
    ('OPTIONEN', 'System [Esc]', 'KEY:Escape', 'btn_menu'),
)

H2_CAMPAIGNS = (
    ('h2_rol', 'Roland Ironfist · Krone des Lichts', 'Ritter, Zauberinnen & Zwerge im Erbfolgekrieg von Enroth'),
    ('h2_arc', 'Archibald Ironfist · Thron der Schatten', 'Hexer (Schwarze Drachen!), Nekromanten & Barbaren'),
    ('h2_pol1', 'The Price of Loyalty', 'Feldzug um Kraegers Aufstand & das Artefakt der Macht'),
    ('h2_pol2', 'Descendants', 'Aufstieg einer Herrscher-Dynastie über Generationen'),
    ('h2_pol3', 'Wizard’s Isle', 'Die magischen Inseln und der Konflikt der Erzmagier'),
    ('h2_pol4', 'The Voyage Home', 'Schiffbruch und Rückkehr durch feindliche Küstenlande'),
)


class Homm2Deck(_GameStyleDeck):
    KEY = 'homm2'
    USE_RTS_UDP = True
    TABS = ('Königs-Konsole', 'Chronik von Enroth', 'Werkzeuge')

    def _draw_gem(self, p, cx, cy, r, fill_hex):
        poly = QPolygonF([QPointF(cx, cy - r), QPointF(cx + r, cy), QPointF(cx, cy + r), QPointF(cx - r, cy)])
        p.setPen(QPen(qcol('#fef08a'), 1.5))
        p.setBrush(qcol(fill_hex))
        p.drawPolygon(poly)

    def paint(self, p):
        w, u = self.w, self.w.u
        W, H = w.width(), w.height()
        self.pad_rect = QRectF()
        art = get_art('homm2')
        p.fillRect(0, 0, W, H, qcol('#150c22'))
        outer = QRectF(0.7 * u, 0.7 * u, W - 1.4 * u, H - 1.4 * u)
        draw_bevel_slab(p, outer, '#1f1233', '#facc15', '#4c1d95', bw=2.6)
        for gx, gy, gc in ((2.1 * u, 2.1 * u, '#ef4444'), (W - 2.1 * u, 2.1 * u, '#3b82f6'),
                           (2.1 * u, H - 2.1 * u, '#10b981'), (W - 2.1 * u, H - 2.1 * u, '#ec4899')):
            self._draw_gem(p, gx, gy, 1.1 * u, gc)

        hdr = QRectF(2.2 * u, 1.4 * u, W - 4.4 * u, 9.5 * u)
        draw_bevel_slab(p, hdr, '#2b1846', '#fde047', '#78350f', bw=2.2)
        if 'crest' in art or 'book' in art:
            draw_pix(p, art.get('book') or art.get('crest'), QRectF(3.0 * u, 1.9 * u, 4.4 * u, 4.2 * u))
        else:
            self._draw_gem(p, 5.2 * u, 4.1 * u, 1.5 * u, '#ef4444')
        w.text(p, 'HEROES OF MIGHT AND MAGIC II  ·  GOLD', 8.0 * u, 1.8 * u, ('d', 2.02, 700, .04), qcol('#fef08a'), hdr.width() - 29.5 * u)
        w.text(p, 'FHEROES2  ·  KÖNIGLICHES ABENTEUER- & ZAUBERPULT', 8.0 * u, 4.35 * u, ('d', 1.28, 700, .04), qcol('#ddd6fe'), hdr.width() - 29.5 * u)
        # Real Heroes II 7-Resource Crest Strip (Wood, Mercury, Ore, Sulfur, Crystal, Gems, Gold) in top-right of header!
        if 'res_6' in art:
            rx0 = hdr.right() - 22.8 * u
            for ri in range(7):
                ric = art.get(f'res_{ri}')
                if ric is not None and not ric.isNull():
                    draw_pix(p, ric, QRectF(rx0 + ri * 3.15 * u, 2.05 * u, 2.85 * u, 2.85 * u))

        tw = (hdr.width() - 2.8 * u) / len(self.TABS)
        for i, lbl in enumerate(self.TABS):
            tr = QRectF(hdr.x() + 1.4 * u + i * tw + 0.3 * u, 6.6 * u, tw - 0.6 * u, 3.6 * u)
            on = (i == self.tab)
            draw_bevel_slab(p, tr, '#eab308' if on else '#3b215e', '#fef9c3' if on else '#a855f7', '#713f12', bw=1.8)
            self.txt_mid(p, lbl.upper(), tr, ('d', 1.60, 700, .04), qcol('#1a0d2e' if on else '#fef3c7'))
            w.hit(tr, lambda i=i: self.set_tab(i), name=f'h2:tab:{i}')

        top = hdr.bottom() + 1.1 * u
        if self.is_tools_tab():
            self.paint_tools_embedded(p, top, '#150c22')
            return True
        if self.tab == 0:
            x0, cw = 2.2 * u, W - 4.4 * u
            lw = cw * 0.56
            rx = x0 + lw + 1.2 * u
            rw = cw - lw - 1.2 * u
            gap = 0.7 * u
            bw = (lw - 2 * gap) / 3
            bh = (H - top - 2.2 * u - 3 * gap) / 4
            for idx, (lbl, sub, cmd, ic_key) in enumerate(H2_COMMANDS):
                ri, ci = divmod(idx, 3)
                br = QRectF(x0 + ci * (bw + gap), top + ri * (bh + gap), bw, bh)
                draw_bevel_slab(p, br, '#2f1b4c', '#eab308', '#140924', bw=1.9, rivets=True, rivet_hex='#facc15')
                ic = art.get(ic_key)
                if ic is not None and not ic.isNull():
                    draw_pix(p, ic, QRectF(br.x() + 0.7 * u, br.y() + bh * 0.08, bw - 1.4 * u, bh * 0.46))
                    w.text(p, lbl, br.x() + 0.35 * u, br.y() + bh * 0.57, ('d', 1.40, 700), qcol('#fef08a'), bw - 0.7 * u, 1)
                    w.text(p, sub, br.x() + 0.35 * u, br.y() + bh * 0.78, ('u', 1.04, 500), qcol('#e9d5ff'), bw - 0.7 * u, 1)
                else:
                    w.text(p, lbl, br.x() + 0.5 * u, br.y() + bh * 0.16, ('d', 1.56, 700), qcol('#fef08a'), bw - 1.0 * u, 1)
                    w.text(p, sub, br.x() + 0.5 * u, br.y() + bh * 0.55, ('u', 1.18, 500), qcol('#e9d5ff'), bw - 1.0 * u, 1)
                w.hit(br, lambda s=cmd: self.send_cmd(s), name=f'h2:cmd:{idx}')

            tp_h2 = QRectF(rx, top, rw, H - top - 2.2 * u)
            if 'sunmoon' in art:
                ban_r = QRectF(rx, top, rw, 3.6 * u)
                draw_bevel_slab(p, ban_r, '#140924', '#eab308', '#090412', bw=1.6)
                draw_pix(p, art['sunmoon'], QRectF(ban_r.x() + 2, ban_r.y() + 2, ban_r.width() - 4, ban_r.height() - 4), fit='stretch')
                tp_h2 = QRectF(rx, top + 4.3 * u, rw, H - (top + 4.3 * u) - 2.2 * u)
            self.draw_trackpad_surface(p, tp_h2, '#221338', '#eab308', '#10071c', '#facc15',
                                       'ABENTEUERKARTE & SCHLACHTFELD-MAUS', drag_label='Halten / Info')
        else:
            x0, cw = 2.4 * u, W - 4.8 * u
            area = QRectF(x0, top, cw, H - top - 2.2 * u)

            def draw_c(ty):
                cy2 = ty
                for cid, title, desc in H2_CAMPAIGNS:
                    on = self.is_done(cid)
                    r = QRectF(x0, cy2, cw, 6.4 * u)
                    if r.bottom() >= area.top() and r.top() <= area.bottom():
                        draw_bevel_slab(p, r, '#1d3829' if on else '#332248', '#4ade80' if on else '#eab308', '#12081f', bw=1.8)
                        w.text(p, ('✓  ' if on else '👑  ') + title, r.x() + 1.5 * u, r.y() + 0.75 * u,
                               ('d', 1.88, 700), qcol('#86efac' if on else '#fef08a'), cw - 3.0 * u)
                        w.text(p, desc, r.x() + 1.5 * u, r.y() + 3.5 * u, ('u', 1.42, 400), qcol('#f3e8ff'), cw - 3.0 * u)
                        w.hit(r, lambda k=cid: self.toggle_done(k), name=f'h2:{cid}')
                    cy2 += 7.1 * u
                return cy2

            w.scroller(p, 'h2_camp', area, draw_c)
        return True


# =====================================================================================================================
# 5. STAR WARS: DARK FORCES ('darkforces') — Imperial Durasteel Octagonal Armor & Green Phosphor Scanline CRT Datapad
# =====================================================================================================================
DF_WEAPONS = (
    ('1', 'FÄUSTE', 'Nahkampf'),
    ('2', 'BRYAR-PISTOLE', 'Präzisions-Blaster'),
    ('3', 'E-11 GEWEHR', 'Sturmtruppen-Blaster'),
    ('4', 'DETONATOR', 'Thermaldetonator'),
    ('5', 'REPEATER', 'Schnellfeuer'),
    ('6', 'FUSION CUTTER', '4-Rohr-Werfer'),
    ('7', 'I.M. MINEN', 'Annäherungsmine'),
    ('8', 'PACKERED MÖRSER', 'Granatwerfer'),
    ('9', 'CONCUSSION', 'Schockwellen'),
    ('0', 'ASSAULT CANNON', 'Plasmakanone'),
)

DF_GEAR = (
    ('F5', 'HEADLAMP', 'Stirnlampe', 'KEY:F5', 'g_lamp'),
    ('F6', 'IR-GOGGLES', 'Nachtsicht', 'KEY:F6', 'g_goggles'),
    ('F7', 'ICE CLEATS', 'Eisstiefel', 'KEY:F7', 'g_cleats'),
    ('F8', 'GAS MASK', 'Atemschutz', 'KEY:F8', 'g_mask'),
    ('F1', 'REBEL PDA', 'Missionsziele', 'KEY:F1', 'g_pda'),
    ('TAB', 'AUTOMAP', 'Vektorkarte', 'KEY:Tab', None),
)

DF_MISSIONS = (
    ('df_m01', 'SEC-01 · Secret Base (Danuta)', 'Todesstern-Pläne für die Rebellenallianz stehlen'),
    ('df_m02', 'SEC-02 · Talay: Tak Base', 'Massaker der Dark Trooper untersuchen'),
    ('df_m03', 'SEC-03 · Anoat City', 'Waffenkonstrukteur Moff Rebus in der Kanalisation stellen'),
    ('df_m04', 'SEC-04 · Research Facility (Fest)', 'Phrik-Metall-Probe im Gebirge erbeuten'),
    ('df_m05', 'SEC-05 · Gromas Mines', 'Phrik-Förderanlage sprengen (Phase-1 Dark Trooper)'),
    ('df_m06', 'SEC-06 · Detention Center (Orinackra)', 'Crix Madine aus imperialem Hochsicherheitstrakt befreien'),
    ('df_m07', 'SEC-07 · Ramsees Hed (Cal-Seti)', 'Peilsender am Schmugglerschiff anbringen'),
    ('df_m08', 'SEC-08 · Robotics Facility (Anteevy)', 'Eis-Fertigungsstraße zerstören (F7 Ice Cleats nutzen!)'),
    ('df_m09', 'SEC-09 · Nar Shaddaa', 'Schmugglermond · Navigationskarte nach Coruscant bergen'),
    ('df_m10', 'SEC-10 · Jabba’s Ship', 'Unbewaffnet aus Jabbas Kellhound entkommen'),
    ('df_m11', 'SEC-11 · Imperial City (Coruscant)', 'ISO-Datentresor knacken (Phase-2 Dark Trooper)'),
    ('df_m12', 'SEC-12 · Fuel Station (Ergo)', 'Schmugglerschiff zur Arc Hammer kapern'),
    ('df_m13', 'SEC-13 · The Executor', 'Darth Vaders Flaggschiff infiltrieren'),
    ('df_m14', 'SEC-14 · The Arc Hammer (Finale)', 'General Mohc im Phase-3 Dark-Trooper-Exoskelett besiegen!'),
)


class DarkForcesDeck(_GameStyleDeck):
    KEY = 'darkforces'
    TABS = ('CRT-Arsenal', '14 Sektoren', 'Werkzeuge')

    def __init__(self, w):
        super().__init__(w)
        self._gear_led = set()

    def paint(self, p):
        w, u = self.w, self.w.u
        W, H = w.width(), w.height()
        art = get_art('darkforces')
        # Imperial brushed durasteel outer armor + recessed green phosphor CRT screen
        p.fillRect(0, 0, W, H, qcol('#191e24'))
        crt = QRectF(1.4 * u, 1.1 * u, W - 2.8 * u, H - 2.2 * u)
        self.chamfer_box(p, crt, 1.8 * u, qcol('#04110b'), qcol('#34d399', 0.72), 2.2)

        hdr = QRectF(2.6 * u, 1.8 * u, W - 5.2 * u, 8.8 * u)
        self.chamfer_box(p, hdr, 1.0 * u, qcol('#071d13'), qcol('#22c55e', 0.55), 1.5)
        tx_df = 4.0 * u
        df_max_w = hdr.width() - 6.0 * u
        if 'status_l' in art:
            draw_pix(p, art['status_l'], QRectF(3.3 * u, 2.2 * u, 7.2 * u, 3.8 * u))
            tx_df = 11.1 * u
        if 'status_r' in art:
            draw_pix(p, art['status_r'], QRectF(hdr.right() - 7.8 * u, 2.2 * u, 6.4 * u, 3.8 * u))
            df_max_w = (hdr.right() - 8.3 * u) - tx_df
        tele = self.live_telemetry()
        w.text(p, '◈ REBEL TACTICAL DATAPAD // KYLE KATARN', tx_df, 2.3 * u, ('m', 1.54, 700), qcol('#4ade80'), df_max_w)
        if tele:
            am = int(tele.get('ammo', -1))
            am_s = 'INF' if am < 0 else f'{am:03d}'
            w.text(p, f"● LIVE  //  SHIELDS {int(tele.get('shields', 0)):03d}  ·  HEALTH {int(tele.get('hp', 0)):03d}  ·  AMMO {am_s}",
                   tx_df, 4.55 * u, ('m', 1.18, 700), qcol('#fde047'), df_max_w)
        else:
            w.text(p, 'THE FORCE ENGINE · IMPERIAL DARK TROOPER OPS', tx_df, 4.55 * u, ('m', 1.16, 600), qcol('#facc15'), df_max_w)

        tw = (hdr.width() - 2.4 * u) / len(self.TABS)
        for i, lbl in enumerate(self.TABS):
            tr = QRectF(hdr.x() + 1.2 * u + i * tw + 0.3 * u, 6.5 * u, tw - 0.6 * u, 3.3 * u)
            on = (i == self.tab)
            self.chamfer_box(p, tr, 0.55 * u, qcol('#22c55e') if on else qcol('#062417'), qcol('#4ade80'), 1.4)
            self.txt_mid(p, lbl.upper(), tr, ('m', 1.38, 700), qcol('#03120a' if on else '#86efac'))
            w.hit(tr, lambda i=i: self.set_tab(i), name=f'df:tab:{i}')

        top = hdr.bottom() + 1.1 * u
        if self.is_tools_tab():
            self.paint_tools_embedded(p, top, '#04110b')
            return True
        if self.tab == 0:
            x0, cw = 2.6 * u, W - 5.2 * u
            # Top F5-F8 + PDA/Automap LED Hardware Switches with real SPRITES.GOB gear icons
            gap = 0.7 * u
            gw = (cw - 5 * gap) / 6
            for gi, (gkey, glbl, gsub, gcmd, g_ic) in enumerate(DF_GEAR):
                gr = QRectF(x0 + gi * (gw + gap), top, gw, 6.4 * u)
                lit = gkey in self._gear_led
                self.chamfer_box(p, gr, 0.65 * u, qcol('#14532d' if lit else '#061c12'),
                                 qcol('#facc15' if lit else '#22c55e', 0.8), 1.5)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(qcol('#facc15' if lit else '#166534'))
                p.drawEllipse(QPointF(gr.right() - 1.2 * u, gr.top() + 1.1 * u), 0.42 * u, 0.42 * u)
                w.text(p, f'[{gkey}]', gr.x() + 0.65 * u, gr.y() + 0.45 * u, ('m', 1.12, 700), qcol('#facc15'), gw - 2.2 * u)
                gic = art.get(g_ic) if g_ic else None
                if gic is not None and not gic.isNull():
                    draw_pix(p, gic, QRectF(gr.x() + 0.8 * u, gr.y() + 1.65 * u, gw - 1.6 * u, 2.35 * u))
                    w.text(p, glbl, gr.x() + 0.35 * u, gr.y() + 4.25 * u, ('d', 1.34, 700), qcol('#ecfdf5'), gw - 0.7 * u, 1)
                else:
                    w.text(p, glbl, gr.x() + 0.5 * u, gr.y() + 2.35 * u, ('d', 1.52, 700), qcol('#ecfdf5'), gw - 1.0 * u, 1)
                    w.text(p, gsub, gr.x() + 0.5 * u, gr.y() + 4.3 * u, ('u', 1.12, 500), qcol('#86efac'), gw - 1.0 * u, 1)

                def _gpress(gk=gkey, gc=gcmd):
                    if gk.startswith('F') and gk != 'F1':
                        self._gear_led.symmetric_difference_update({gk})
                    self.send_cmd(gc)

                w.hit(gr, _gpress, name=f'df:gear:{gi}')

            # 2x5 Octagonal Weapon Matrix with real TEXTURES.GOB / SPRITES.GOB weapon sprites!
            wy = top + 7.3 * u
            ww = (cw - 4 * gap) / 5
            wh = (H - wy - 2.6 * u - gap) / 2
            act_slot = str(tele.get('wpn', '')) if tele else ''
            for wi, (wnum, wname, wsub) in enumerate(DF_WEAPONS):
                ri, ci = divmod(wi, 5)
                wr = QRectF(x0 + ci * (ww + gap), wy + ri * (wh + gap), ww, wh)
                is_act = (wnum == act_slot)
                self.chamfer_box(p, wr, 0.85 * u, qcol('#14432a' if is_act else '#072216'),
                                 qcol('#facc15' if is_act else '#34d399', 0.95 if is_act else 0.65), 2.3 if is_act else 1.6)
                slot_lbl = f'SLOT {wnum}  ● AKTIV' if is_act else f'SLOT {wnum}'
                w.text(p, slot_lbl, wr.x() + 0.8 * u, wr.y() + 0.6 * u, ('m', 1.14, 700),
                       qcol('#fde047' if is_act else '#facc15'), ww - 1.6 * u)
                wic = art.get(f'w{wnum}')
                if wic is not None and not wic.isNull():
                    draw_pix(p, wic, QRectF(wr.x() + 1.0 * u, wr.y() + wh * 0.18, ww - 2.0 * u, wh * 0.46))
                    w.text(p, wname, wr.x() + 0.5 * u, wr.y() + wh * 0.67, ('d', 1.56, 700), qcol('#ecfdf5'), ww - 1.0 * u, 1)
                    w.text(p, wsub, wr.x() + 0.5 * u, wr.y() + wh * 0.83, ('u', 1.08, 400), qcol('#6ee7b7'), ww - 1.0 * u, 1)
                else:
                    w.text(p, wname, wr.x() + 0.6 * u, wr.y() + wh * 0.36, ('d', 1.68, 700), qcol('#ecfdf5'), ww - 1.2 * u, 1)
                    w.text(p, wsub, wr.x() + 0.6 * u, wr.y() + wh * 0.66, ('u', 1.18, 400), qcol('#6ee7b7'), ww - 1.2 * u, 1)
                w.hit(wr, lambda n=wnum: self.send_cmd(f'KEY:{n}'), name=f'df:wpn:{wnum}')
        else:
            x0, cw = 2.6 * u, W - 5.2 * u
            area = QRectF(x0, top, cw, H - top - 2.4 * u)

            def draw_m(ty):
                cy2 = ty
                for cid, title, desc in DF_MISSIONS:
                    on = self.is_done(cid)
                    r = QRectF(x0, cy2, cw, 6.2 * u)
                    if r.bottom() >= area.top() and r.top() <= area.bottom():
                        self.chamfer_box(p, r, 0.65 * u, qcol('#0f3822' if on else '#071c12'),
                                         qcol('#facc15' if on else '#22c55e', 0.65), 1.4)
                        w.text(p, ('[CLEAR] ' if on else '[ACTIVE] ') + title, r.x() + 1.4 * u, r.y() + 0.7 * u,
                               ('m', 1.52, 700), qcol('#fde047' if on else '#4ade80'), cw - 2.8 * u)
                        w.text(p, desc, r.x() + 1.4 * u, r.y() + 3.4 * u, ('u', 1.38, 400), qcol('#d1fae5'), cw - 2.8 * u)
                        w.hit(r, lambda k=cid: self.toggle_done(k), name=f'df:{cid}')
                    cy2 += 6.9 * u
                return cy2

            w.scroller(p, 'df_miss', area, draw_m)

        draw_crt_scanlines(p, crt, '#4ade80', 0.065)
        return True


# =====================================================================================================================
# 6. BLOOD: ONE UNIT WHOLE BLOOD ('blood') — Caleb's Gothic Cabal Crypt, Tarnished Brass & Crimson Blood Altar
# =====================================================================================================================
BLOOD_WEAPONS = (
    ('1', 'PITCHFORK', 'Mistgabel'),
    ('2', 'FLARE GUN', 'Leuchtpistole'),
    ('3', 'SAWED-OFF', 'Doppelläufige Flinte'),
    ('4', 'TOMMY GUN', 'Trommel-MP'),
    ('5', 'NAPALM', 'Flammenwerfer'),
    ('6', 'DYNAMITE', 'TNT-Bündel'),
    ('7', 'AEROSOL CAN', 'Sprühdose + Feuer'),
    ('8', 'TESLA CANNON', 'Blitzkanone'),
    ('9', 'LIFE LEECH', 'Seelensauger'),
    ('0', 'VOODOO DOLL', 'Voodoo-Puppe'),
)

BLOOD_EPISODES = (
    ('bl_e1', 'Episode I · The Way of All Flesh', 'Caleb steigt aus dem Grab ("I live… again!") -> Cheogh zerschmettern'),
    ('bl_e2', 'Episode II · Even Death May Die', 'Arktisches Geisterschiff, Overlook Hotel & Spinnenkönigin Shial'),
    ('bl_e3', 'Episode III · Farewell to Arms', 'Brennende Schützengräben, Zeppeline & Höllenhund Cerberus'),
    ('bl_e4', 'Episode IV · Dead Reckoning', 'Hall of the Epiphany & Endkampf gegen Tchernobog'),
    ('bl_cp', 'Cryptic Passage & Plasma Pak', 'Verlorene Karpaten-Schlösser & Cabal-Nachfolge'),
)


class BloodDeck(_GameStyleDeck):
    KEY = 'blood'
    TABS = ('Cabal-Altar', 'Episoden', 'Werkzeuge')

    def _draw_drop(self, p, cx, cy, s):
        path = QPainterPath()
        path.moveTo(cx, cy - s * 1.25)
        path.cubicTo(cx + s * 1.1, cy - s * 0.1, cx + s * 0.9, cy + s * 1.1, cx, cy + s * 1.1)
        path.cubicTo(cx - s * 0.9, cy + s * 1.1, cx - s * 1.1, cy - s * 0.1, cx, cy - s * 1.25)
        p.setPen(QPen(qcol('#fca5a5'), 1.2))
        p.setBrush(qcol('#dc2626'))
        p.drawPath(path)

    def paint(self, p):
        w, u = self.w, self.w.u
        W, H = w.width(), w.height()
        art = get_art('blood')
        p.fillRect(0, 0, W, H, qcol('#0f0405'))
        draw_bevel_slab(p, QRectF(0.7 * u, 0.7 * u, W - 1.4 * u, H - 1.4 * u),
                        '#1a0709', '#b45309', '#050102', bw=2.5, rivets=True, rivet_hex='#dc2626',
                        tex=art.get('darkstone'), tex_alpha=0.50)

        hdr = QRectF(1.8 * u, 1.4 * u, W - 3.6 * u, 9.6 * u)
        draw_bevel_slab(p, hdr, '#26080b', '#dc2626', '#090203', bw=2.2, rivets=True, rivet_hex='#d97706',
                        tex=art.get('stone'), tex_alpha=0.22)
        if 'crest' in art:
            draw_pix(p, art['crest'], QRectF(2.7 * u, 1.8 * u, 4.3 * u, 4.4 * u))
        else:
            self._draw_drop(p, 4.8 * u, 4.0 * u, 1.4 * u)
        tele = self.live_telemetry()
        sb_w = 22.0 * u if 'statusbar' in art else 0.0
        bl_tw = hdr.width() - sb_w - 8.2 * u
        w.text(p, 'BLOOD · ONE UNIT WHOLE BLOOD', 7.6 * u, 1.8 * u, ('d', 2.08, 700, .04), qcol('#fecaca'), bl_tw)
        if tele:
            am = int(tele.get('ammo', -1))
            am_s = '∞' if am < 0 else str(am)
            w.text(p, f"● LIVE  ·  ❤ {tele.get('hp', 0)} HP   ·   🛡 {tele.get('armor', 0)} ARMOR   ·   ✦ {am_s} AMMO",
                   7.6 * u, 4.4 * u, ('d', 1.28, 700, .04), qcol('#fde047'), bl_tw)
        else:
            w.text(p, '“I LIVE… AGAIN!” · CALEB’S CABAL ARSENAL', 7.6 * u, 4.4 * u, ('d', 1.26, 700, .04), qcol('#f59e0b'), bl_tw)
        # Real Monolith 320x56 Gargoyle-Skull ARMOR / HEALTH / AMMO Gothic Status Bar (Tile 2200) in top-right!
        if 'statusbar' in art:
            sb_h = sb_w * (56.0 / 320.0)
            draw_pix(p, art['statusbar'], QRectF(hdr.right() - sb_w - 1.4 * u, 1.85 * u, sb_w, sb_h), fit='stretch')

        tw = (hdr.width() - 2.8 * u) / len(self.TABS)
        for i, lbl in enumerate(self.TABS):
            tr = QRectF(hdr.x() + 1.4 * u + i * tw + 0.3 * u, 6.7 * u, tw - 0.6 * u, 3.6 * u)
            on = (i == self.tab)
            draw_bevel_slab(p, tr, '#991b1b' if on else '#22080a', '#fca5a5' if on else '#92400e', '#090203', bw=1.8)
            self.txt_mid(p, lbl.upper(), tr, ('d', 1.62, 700, .04), qcol('#fef2f2' if on else '#fcd34d'))
            w.hit(tr, lambda i=i: self.set_tab(i), name=f'bl:tab:{i}')

        top = hdr.bottom() + 1.0 * u
        if self.is_tools_tab():
            self.paint_tools_embedded(p, top, '#0f0405')
            return True
        if self.tab == 0:
            x0, cw = 2.2 * u, W - 4.4 * u
            gap = 0.75 * u
            inv_btns = (
                ('◀ RELIC', 'KEY:bracketleft', 'rel_medkit'),
                ('NUTZEN', 'KEY:Return', 'rel_crystal'),
                ('RELIC ▶', 'KEY:bracketright', 'rel_beast'),
                ('KARTE', 'KEY:Tab', 'rel_boots'),
                ('F6 SAVE', 'KEY:F6', 'skull'),
                ('F9 LOAD', 'KEY:F9', 'crest'),
            )
            iw = (cw - 5 * gap) / 6
            for ii, (ilbl, icmd, rik) in enumerate(inv_btns):
                ir = QRectF(x0 + ii * (iw + gap), top, iw, 5.3 * u)
                draw_bevel_slab(p, ir, '#2e0a0d', '#d97706', '#0f0304', bw=1.8, tex=art.get('darkstone'), tex_alpha=0.45)
                ric = art.get(rik)
                if ric is not None and not ric.isNull():
                    draw_pix(p, ric, QRectF(ir.x() + 0.5 * u, ir.y() + 0.6 * u, 3.2 * u, 4.1 * u))
                    w.text(p, ilbl, ir.x() + 3.8 * u, ir.y() + 1.65 * u, ('d', 1.34, 700), qcol('#fde68a'), iw - 4.1 * u, 1)
                else:
                    self.txt_mid(p, ilbl, ir, ('d', 1.48, 700), qcol('#fde68a'))
                w.hit(ir, lambda s=icmd: self.send_cmd(s), name=f'bl:inv:{ii}')

            wy = top + 6.2 * u
            ww = (cw - 4 * gap) / 5
            wh = (H - wy - 2.2 * u - gap) / 2
            act_slot = str(tele.get('wpn', '')) if tele else ''
            for wi, (wnum, wname, wsub) in enumerate(BLOOD_WEAPONS):
                ri, ci = divmod(wi, 5)
                wr = QRectF(x0 + ci * (ww + gap), wy + ri * (wh + gap), ww, wh)
                is_act = (wnum == act_slot)
                draw_bevel_slab(p, wr, '#4c0d13' if is_act else '#24080b',
                                '#fde047' if is_act else '#dc2626', '#090203',
                                bw=2.5 if is_act else 2.0, rivets=True, rivet_hex='#fde047' if is_act else '#b45309',
                                tex=art.get('darkstone'), tex_alpha=0.40 if is_act else 0.55)
                w.text(p, f'[{wnum}] ● AKTIV' if is_act else f'[{wnum}]', wr.x() + 0.8 * u, wr.y() + 0.55 * u,
                       ('d', 1.40, 700), qcol('#fde047' if is_act else '#f59e0b'), ww - 1.6 * u)
                wic = art.get(f'w{wnum}')
                if wic is not None and not wic.isNull():
                    draw_pix(p, wic, QRectF(wr.x() + 0.9 * u, wr.y() + wh * 0.16, ww - 1.8 * u, wh * 0.48))
                    w.text(p, wname, wr.x() + 0.4 * u, wr.y() + wh * 0.67, ('d', 1.60, 700), qcol('#fef2f2'), ww - 0.8 * u, 1)
                    w.text(p, wsub, wr.x() + 0.4 * u, wr.y() + wh * 0.83, ('u', 1.08, 400), qcol('#fca5a5'), ww - 0.8 * u, 1)
                else:
                    w.text(p, wname, wr.x() + 0.5 * u, wr.y() + wh * 0.36, ('d', 1.72, 700), qcol('#fef2f2'), ww - 1.0 * u, 1)
                    w.text(p, wsub, wr.x() + 0.5 * u, wr.y() + wh * 0.66, ('u', 1.18, 400), qcol('#fca5a5'), ww - 1.0 * u, 1)
                w.hit(wr, lambda n=wnum: self.send_cmd(f'KEY:{n}'), name=f'bl:wpn:{wnum}')
        else:
            x0, cw = 2.2 * u, W - 4.4 * u
            area = QRectF(x0, top, cw, H - top - 2.2 * u)

            def draw_e(ty):
                cy2 = ty
                for cid, title, desc in BLOOD_EPISODES:
                    on = self.is_done(cid)
                    r = QRectF(x0, cy2, cw, 6.4 * u)
                    if r.bottom() >= area.top() and r.top() <= area.bottom():
                        draw_bevel_slab(p, r, '#3f0d12' if on else '#220709', '#f59e0b' if on else '#991b1b', '#090203', bw=1.8)
                        w.text(p, ('✓  ' if on else '🩸  ') + title, r.x() + 1.5 * u, r.y() + 0.75 * u,
                               ('d', 1.88, 700), qcol('#fde68a' if on else '#fecaca'), cw - 3.0 * u)
                        w.text(p, desc, r.x() + 1.5 * u, r.y() + 3.5 * u, ('u', 1.42, 400), qcol('#e7e5e4'), cw - 3.0 * u)
                        w.hit(r, lambda k=cid: self.toggle_done(k), name=f'bl:{cid}')
                    cy2 += 7.1 * u
                return cy2

            w.scroller(p, 'bl_eps', area, draw_e)
        return True


# =====================================================================================================================
# 7. DUKE NUKEM 3D: ATOMIC EDITION ('duke3d') — 3D Realms EDF Titanium Steel, Hazard Stripes & Atomic Trefoil Console
# =====================================================================================================================
DUKE_WEAPONS = (
    ('1', 'MIGHTY FOOT', 'Stiefel-Tritt'),
    ('2', 'PISTOL', '9mm Automatik'),
    ('3', 'SHOTGUN', 'Pump-Action'),
    ('4', 'RIPPER', '3-Rohr-Chaingun'),
    ('5', 'RPG', 'Raketenwerfer'),
    ('6', 'PIPEBOMB', 'Rohrbombe + Zünder'),
    ('7', 'SHRINKER', 'Schrumpfstrahler'),
    ('8', 'DEVASTATOR', 'Zwillings-Raketen'),
    ('9', 'TRIPBOMB', 'Laser-Wandmine'),
    ('0', 'FREEZER', 'Eiskanone'),
)

DUKE_EPISODES = (
    ('dk_e1', 'Episode 1 · L.A. Meltdown', 'Hollywood Holocaust & Red Light District -> Battlelord'),
    ('dk_e2', 'Episode 2 · Lunar Apocalypse', 'Spaceport & Dark Side -> Overlord im Orbit'),
    ('dk_e3', 'Episode 3 · Shrapnel City', 'Raw Meat, Bank Roll & Stadium -> Cycloid Emperor'),
    ('dk_e4', 'Episode 4 · The Birth (Atomic Edition)', 'Area 51, Pigsty & Derelict -> Alien Queen'),
)


class Duke3dDeck(_GameStyleDeck):
    KEY = 'duke3d'
    TABS = ('EDF-Arsenal', '4 Episoden', 'Werkzeuge')

    def _draw_nuke(self, p, cx, cy, r):
        p.setPen(QPen(qcol('#111317'), 1.5))
        p.setBrush(qcol('#facc15'))
        p.drawEllipse(QPointF(cx, cy), r, r)
        p.setBrush(qcol('#111317'))
        for a0 in (0, 120, 240):
            path = QPainterPath(QPointF(cx, cy))
            path.arcTo(QRectF(cx - r * 0.86, cy - r * 0.86, r * 1.72, r * 1.72), a0, 60)
            path.closeSubpath()
            p.drawPath(path)
        p.setBrush(qcol('#facc15'))
        p.drawEllipse(QPointF(cx, cy), r * 0.28, r * 0.28)
        p.setBrush(qcol('#111317'))
        p.drawEllipse(QPointF(cx, cy), r * 0.14, r * 0.14)

    def paint(self, p):
        w, u = self.w, self.w.u
        W, H = w.width(), w.height()
        art = get_art('duke3d')
        p.fillRect(0, 0, W, H, qcol('#14171c'))
        draw_hazard_bar(p, QRectF(0, 0, W, 1.15 * u), stripe_w=1.8 * u)
        draw_hazard_bar(p, QRectF(0, H - 1.15 * u, W, 1.15 * u), stripe_w=1.8 * u)

        hdr = QRectF(1.6 * u, 1.7 * u, W - 3.2 * u, 9.4 * u)
        draw_bevel_slab(p, hdr, '#222730', '#64748b', '#0b0d10', bw=2.2, rivets=True, rivet_hex='#94a3b8')
        if 'atomic' in art:
            draw_pix(p, art['atomic'], QRectF(2.7 * u, 2.1 * u, 4.4 * u, 4.4 * u))
        else:
            self._draw_nuke(p, 4.9 * u, 4.3 * u, 2.0 * u)
        tele = self.live_telemetry()
        sb_w = 22.0 * u if 'statusbar' in art else 0.0
        dk_tw = hdr.width() - sb_w - 8.6 * u
        w.text(p, 'DUKE NUKEM 3D · ATOMIC EDITION', 7.8 * u, 2.05 * u, ('d', 2.08, 700, .04), qcol('#facc15'), dk_tw)
        if tele:
            am = int(tele.get('ammo', 0))
            w.text(p, f"● LIVE  //  HP {tele.get('hp', 0)}  ·  ARMOR {tele.get('armor', 0)}  ·  AMMO {am}",
                   7.8 * u, 4.6 * u, ('m', 1.18, 700), qcol('#4ade80'), dk_tw)
        else:
            w.text(p, 'EDF ARSENAL · 3D REALMS BUILD HUD', 7.8 * u, 4.6 * u, ('m', 1.12, 700), qcol('#ef4444'), dk_tw)
        # Real 3D Realms Duke Nukem 3D bottom statusbar (Tile 2462) mounted in top-right of header!
        if 'statusbar' in art:
            sb = art['statusbar']
            sb_h = min(4.3 * u, sb_w * (sb.height() / max(1.0, float(sb.width()))))
            draw_pix(p, sb, QRectF(hdr.right() - sb_w - 1.4 * u, 2.05 * u, sb_w, sb_h), fit='stretch')

        tw = (hdr.width() - 2.8 * u) / len(self.TABS)
        for i, lbl in enumerate(self.TABS):
            tr = QRectF(hdr.x() + 1.4 * u + i * tw + 0.3 * u, 6.8 * u, tw - 0.6 * u, 3.5 * u)
            on = (i == self.tab)
            draw_bevel_slab(p, tr, '#eab308' if on else '#181c23', '#fef08a' if on else '#475569', '#090b0e', bw=1.8)
            self.txt_mid(p, lbl.upper(), tr, ('d', 1.62, 700, .04), qcol('#090b0e' if on else '#f1f5f9'))
            w.hit(tr, lambda i=i: self.set_tab(i), name=f'dk:tab:{i}')

        top = hdr.bottom() + 1.0 * u
        if self.is_tools_tab():
            self.paint_tools_embedded(p, top, '#14171c')
            return True
        if self.tab == 0:
            x0, cw = 2.0 * u, W - 4.0 * u
            gap = 0.75 * u
            inv_btns = (
                ('◀ ITEM', 'KEY:bracketleft', 'it_medkit'),
                ('NUTZEN', 'KEY:Return', 'it_jetpack'),
                ('ITEM ▶', 'KEY:bracketright', 'it_holoduke'),
                ('KARTE', 'KEY:Tab', 'it_steroids'),
                ('F6 SAVE', 'KEY:F6', 'it_nvg'),
                ('F9 LOAD', 'KEY:F9', 'atomic'),
            )
            iw = (cw - 5 * gap) / 6
            for ii, (ilbl, icmd, iik) in enumerate(inv_btns):
                ir = QRectF(x0 + ii * (iw + gap), top, iw, 5.2 * u)
                draw_bevel_slab(p, ir, '#272d38', '#eab308', '#0d1014', bw=1.8)
                iic = art.get(iik)
                if iic is not None and not iic.isNull():
                    draw_pix(p, iic, QRectF(ir.x() + 0.5 * u, ir.y() + 0.65 * u, 3.2 * u, 3.9 * u))
                    w.text(p, ilbl, ir.x() + 3.85 * u, ir.y() + 1.65 * u, ('d', 1.34, 700), qcol('#fde047'), iw - 4.2 * u, 1)
                else:
                    self.txt_mid(p, ilbl, ir, ('d', 1.46, 700), qcol('#fde047'))
                w.hit(ir, lambda s=icmd: self.send_cmd(s), name=f'dk:inv:{ii}')

            wy = top + 6.1 * u
            ww = (cw - 4 * gap) / 5
            wh = (H - wy - 2.6 * u - gap) / 2
            act_slot = str(tele.get('wpn', '')) if tele else ''
            for wi, (wnum, wname, wsub) in enumerate(DUKE_WEAPONS):
                ri, ci = divmod(wi, 5)
                wr = QRectF(x0 + ci * (ww + gap), wy + ri * (wh + gap), ww, wh)
                is_act = (wnum == act_slot)
                draw_bevel_slab(p, wr, '#2d3724' if is_act else '#1e232c',
                                '#facc15' if is_act else '#64748b', '#0a0c0f',
                                bw=2.5 if is_act else 2.0, rivets=True, rivet_hex='#fde047' if is_act else '#eab308')
                led_r = QRectF(wr.x() + 0.8 * u, wr.y() + 0.65 * u, (7.6 if is_act else 3.3) * u, 2.1 * u)
                p.fillRect(led_r, qcol('#090a0d'))
                self.txt_mid(p, f'{wnum} AKTIV' if is_act else wnum, led_r, ('m', 1.24 if is_act else 1.38, 700),
                             qcol('#4ade80' if is_act else '#ef4444'))
                wic = art.get(f'w{wnum}')
                if wic is not None and not wic.isNull():
                    draw_pix(p, wic, QRectF(wr.x() + 0.9 * u, wr.y() + wh * 0.18, ww - 1.8 * u, wh * 0.46))
                    w.text(p, wname, wr.x() + 0.4 * u, wr.y() + wh * 0.67, ('d', 1.60, 700), qcol('#facc15'), ww - 0.8 * u, 1)
                    w.text(p, wsub, wr.x() + 0.4 * u, wr.y() + wh * 0.83, ('u', 1.08, 500), qcol('#cbd5e1'), ww - 0.8 * u, 1)
                else:
                    w.text(p, wname, wr.x() + 0.5 * u, wr.y() + wh * 0.39, ('d', 1.72, 700), qcol('#facc15'), ww - 1.0 * u, 1)
                    w.text(p, wsub, wr.x() + 0.5 * u, wr.y() + wh * 0.68, ('u', 1.18, 500), qcol('#cbd5e1'), ww - 1.0 * u, 1)
                w.hit(wr, lambda n=wnum: self.send_cmd(f'KEY:{n}'), name=f'dk:wpn:{wnum}')
        else:
            x0, cw = 2.0 * u, W - 4.0 * u
            area = QRectF(x0, top, cw, H - top - 2.6 * u)

            def draw_e(ty):
                cy2 = ty
                for cid, title, desc in DUKE_EPISODES:
                    on = self.is_done(cid)
                    r = QRectF(x0, cy2, cw, 6.6 * u)
                    if r.bottom() >= area.top() and r.top() <= area.bottom():
                        draw_bevel_slab(p, r, '#1f3626' if on else '#222730', '#4ade80' if on else '#eab308', '#0a0c0f', bw=1.8)
                        w.text(p, ('✓  ' if on else '☢  ') + title, r.x() + 1.5 * u, r.y() + 0.8 * u,
                               ('d', 1.90, 700), qcol('#86efac' if on else '#facc15'), cw - 3.0 * u)
                        w.text(p, desc, r.x() + 1.5 * u, r.y() + 3.6 * u, ('u', 1.44, 400), qcol('#e2e8f0'), cw - 3.0 * u)
                        w.hit(r, lambda k=cid: self.toggle_done(k), name=f'dk:{cid}')
                    cy2 += 7.3 * u
                return cy2

            w.scroller(p, 'dk_eps', area, draw_e)
        return True


# =====================================================================================================================
# 8. STAR WARS: X-WING CD ('xwing') — Incom T-65 Rebel Cockpit MFD, Vector Targeting Scope, ELS Bars & S-Foils
# =====================================================================================================================
XWING_LEFT = (
    ('LASER-RATE', 'Aufladung [F9]', 'KEY:F9', '#ef4444'),
    ('SCHILD-RATE', 'Aufladung [F10]', 'KEY:F10', '#22c55e'),
    ('LASER → SCHILD', 'Transfer [\']', 'KEY:apostrophe', '#38bdf8'),
    ('SCHILD → LASER', 'Transfer [;]', 'KEY:semicolon', '#fb923c'),
    ('SCHILD-WINKEL', 'Bug / Heck [S]', 'KEY:s', '#4ade80'),
    ('S-FOILS FLÜGEL', 'Öffnen [V]', 'KEY:v', '#facc15'),
)

XWING_RIGHT = (
    ('NÄCHSTER FEIND', 'Zielerfassung [R]', 'KEY:r', '#facc15'),
    ('ANGREIFER!', 'Wer feuert? [E]', 'KEY:e', '#ef4444'),
    ('FEUER-KOPPEL', '1× / 2× / 4× [X]', 'KEY:x', '#fb923c'),
    ('WAFFE WECHSELN', 'Laser / Torp. [W]', 'KEY:w', '#38bdf8'),
    ('VOLLGAS 100 %', 'Max. Schub [⌫]', 'KEY:BackSpace', '#4ade80'),
    ('HYPERRAUM!', 'Sprung [H]', 'KEY:h', '#e2e8f0'),
)

XWING_TOURS = (
    ('xw_t1', 'Tour I · A New Ally', 'Patrouillen, Frachter-Inspektion & Geleitschutz der Allianz'),
    ('xw_t2', 'Tour II · The Great Search', 'Jagd auf imperiale Konvois & Todesstern-Pläne'),
    ('xw_t3', 'Tour III · The Gathering Storm', 'Schlacht von Yavin -> Grabenflug am Todesstern!'),
    ('xw_t4', 'Tour IV · Imperial Pursuit', 'Evakuierung von Yavin IV auf der Suche nach Hoth'),
    ('xw_t5', 'Tour V · B-Wing Heavy Assault', 'Slayn & Korpil B-Wing gegen imperiale Sternzerstörer'),
)


class XwingDeck(_GameStyleDeck):
    KEY = 'xwing'
    TABS = ('T-65 Cockpit', 'Tours of Duty', 'Werkzeuge')

    def _draw_targeting_mfd(self, p, rect, u, art=None):
        w = self.w
        art = art or {}
        self.chamfer_box(p, rect, 1.2 * u, qcol('#030d08'), qcol('#22c55e', 0.8), 2.0)
        cx, cy = rect.center().x(), rect.top() + rect.height() * 0.43
        rad = min(rect.width(), rect.height()) * 0.31

        # Forward & Aft Deflector Shield Arcs (classic X-Wing green dual-crescent HUD)
        p.setPen(QPen(qcol('#22c55e'), 2.8))
        p.drawArc(QRectF(cx - rad, cy - rad, rad * 2, rad * 2), 25 * 16, 130 * 16)
        p.setPen(QPen(qcol('#4ade80', 0.72), 2.8))
        p.drawArc(QRectF(cx - rad, cy - rad, rad * 2, rad * 2), 205 * 16, 130 * 16)

        # Real 1993 LucasArts T-65 X-Wing Hologram Schematic Blueprint from BLUEPRNT.LFD!
        bp = art.get('blueprint')
        if bp is not None and not bp.isNull():
            draw_pix(p, bp, QRectF(rect.x() + 1.4 * u, cy - rad * 0.72, rect.width() - 2.8 * u, rad * 1.44))
        else:
            p.setPen(QPen(qcol('#facc15'), 1.8))
            p.drawLine(QPointF(cx - rad * 0.62, cy - rad * 0.42), QPointF(cx + rad * 0.62, cy + rad * 0.42))
            p.drawLine(QPointF(cx - rad * 0.62, cy + rad * 0.42), QPointF(cx + rad * 0.62, cy - rad * 0.42))
            p.setBrush(qcol('#030d08'))
            p.drawEllipse(QPointF(cx, cy), rad * 0.20, rad * 0.20)
        p.setPen(QPen(qcol('#facc15'), 1.8))
        for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            bx, by = cx + sx * rad * 0.80, cy + sy * rad * 0.64
            p.drawLine(QPointF(bx, by), QPointF(bx - sx * 1.1 * u, by))
            p.drawLine(QPointF(bx, by), QPointF(bx, by - sy * 1.1 * u))

        w.text(p, 'CMD // T-65 HOLO-BLUEPRINT & ELS', rect.x() + 0.6 * u, rect.y() + 0.7 * u,
               ('m', 1.04, 700), qcol('#4ade80'), rect.width() - 1.2 * u, 1)

        # Bottom ELS (Energy Level System) Laser / Shield / Beam / Engine vertical bars
        els_y = rect.bottom() - 7.6 * u
        els = (('LSR', '#ef4444', 4), ('SHD', '#22c55e', 4), ('ENG', '#facc15', 3))
        ew = (rect.width() - 4.0 * u) / 3
        for ei, (elbl, ecol, segs) in enumerate(els):
            ex = rect.x() + 2.0 * u + ei * ew
            for s in range(4):
                sr = QRectF(ex + 1.0 * u, els_y + (3 - s) * 1.05 * u, ew - 2.0 * u, 0.8 * u)
                p.fillRect(sr, qcol(ecol if s < segs else '#14261c'))
            w.text(p, elbl, ex, els_y + 4.5 * u, ('m', 1.18, 700), qcol(ecol), ew, 1)

        draw_crt_scanlines(p, rect, '#22c55e', 0.08)

    def paint(self, p):
        w, u = self.w, self.w.u
        W, H = w.width(), w.height()
        art = get_art('xwing')
        p.fillRect(0, 0, W, H, qcol('#0b0f12'))
        shroud = QRectF(0.8 * u, 0.8 * u, W - 1.6 * u, H - 1.6 * u)
        self.chamfer_box(p, shroud, 1.6 * u, qcol('#151c22'), qcol('#475569'), 2.2)

        hdr = QRectF(2.0 * u, 1.5 * u, W - 4.0 * u, 9.2 * u)
        self.chamfer_box(p, hdr, 1.0 * u, qcol('#091318'), qcol('#fb923c', 0.8), 1.8)
        w.text(p, 'INCOM T-65 X-WING  ·  FLIGHT AVIONICS', 3.4 * u, 1.9 * u, ('d', 2.4, 700, .05), qcol('#fb923c'), hdr.width() - 3.6 * u)
        w.text(p, 'REBEL ALLIANCE STARFIGHTER COMMAND  ·  ELS & FIRE CONTROL', 3.4 * u, 4.55 * u, ('m', 1.22, 700), qcol('#4ade80'), hdr.width() - 3.6 * u)

        tw = (hdr.width() - 2.8 * u) / len(self.TABS)
        for i, lbl in enumerate(self.TABS):
            tr = QRectF(hdr.x() + 1.4 * u + i * tw + 0.3 * u, 6.5 * u, tw - 0.6 * u, 3.4 * u)
            on = (i == self.tab)
            self.chamfer_box(p, tr, 0.55 * u, qcol('#fb923c') if on else qcol('#132029'), qcol('#fdba74'), 1.4)
            self.txt_mid(p, lbl.upper(), tr, ('d', 1.58, 700, .04), qcol('#090d10' if on else '#fed7aa'))
            w.hit(tr, lambda i=i: self.set_tab(i), name=f'xw:tab:{i}')

        top = hdr.bottom() + 1.1 * u
        if self.is_tools_tab():
            self.paint_tools_embedded(p, top, '#0b0f12')
            return True
        if self.tab == 0:
            x0, cw = 2.0 * u, W - 4.0 * u
            avail_h = H - top - 2.0 * u
            side_w = cw * 0.31
            mid_w = cw - 2 * side_w - 2.0 * u
            gap = 0.65 * u
            bh = (avail_h - 5 * gap) / 6

            for li, (llbl, lsub, lcmd, lcol) in enumerate(XWING_LEFT):
                lr = QRectF(x0, top + li * (bh + gap), side_w, bh)
                self.chamfer_box(p, lr, 0.6 * u, qcol('#0d161c'), qcol(lcol, 0.8), 1.6)
                w.text(p, llbl, lr.x() + 0.8 * u, lr.y() + bh * 0.14, ('d', 1.60, 700), qcol(lcol), side_w - 1.6 * u, 1)
                w.text(p, lsub, lr.x() + 0.8 * u, lr.y() + bh * 0.54, ('m', 1.16, 600), qcol('#cbd5e1'), side_w - 1.6 * u, 1)
                w.hit(lr, lambda s=lcmd: self.send_cmd(s), name=f'xw:l:{li}')

            mfd_r = QRectF(x0 + side_w + 1.0 * u, top, mid_w, avail_h)
            self._draw_targeting_mfd(p, mfd_r, u, art)

            rx = mfd_r.right() + 1.0 * u
            for ri, (rlbl, rsub, rcmd, rcol) in enumerate(XWING_RIGHT):
                rr = QRectF(rx, top + ri * (bh + gap), side_w, bh)
                self.chamfer_box(p, rr, 0.6 * u, qcol('#0d161c'), qcol(rcol, 0.8), 1.6)
                w.text(p, rlbl, rr.x() + 0.8 * u, rr.y() + bh * 0.14, ('d', 1.60, 700), qcol(rcol), side_w - 1.6 * u, 1)
                w.text(p, rsub, rr.x() + 0.8 * u, rr.y() + bh * 0.54, ('m', 1.16, 600), qcol('#cbd5e1'), side_w - 1.6 * u, 1)
                w.hit(rr, lambda s=rcmd: self.send_cmd(s), name=f'xw:r:{ri}')
        else:
            x0, cw = 2.2 * u, W - 4.4 * u
            area = QRectF(x0, top, cw, H - top - 2.2 * u)

            def draw_t(ty):
                cy2 = ty
                for cid, title, desc in XWING_TOURS:
                    on = self.is_done(cid)
                    r = QRectF(x0, cy2, cw, 6.4 * u)
                    if r.bottom() >= area.top() and r.top() <= area.bottom():
                        self.chamfer_box(p, r, 0.65 * u, qcol('#0c2919' if on else '#0e171f'),
                                         qcol('#4ade80' if on else '#fb923c', 0.8), 1.5)
                        w.text(p, ('✓  ' if on else '✦  ') + title, r.x() + 1.5 * u, r.y() + 0.75 * u,
                               ('d', 1.88, 700), qcol('#86efac' if on else '#fdba74'), cw - 3.0 * u)
                        w.text(p, desc, r.x() + 1.5 * u, r.y() + 3.5 * u, ('u', 1.42, 400), qcol('#e2e8f0'), cw - 3.0 * u)
                        w.hit(r, lambda k=cid: self.toggle_done(k), name=f'xw:{cid}')
                    cy2 += 7.1 * u
                return cy2

            w.scroller(p, 'xw_tours', area, draw_t)
        return True


# =====================================================================================================================
# 9. WORMS REINFORCEMENTS CD ('worms') — Team17 1995 Emerald Steel Scoreboard, 20 Original Weapon Cameos, Fuse & Pad
# =====================================================================================================================
WORMS_ARSENAL = (
    ('BAZOOKA', '[F1]', ('KEY:F1',), 'w0'),
    ('LENKRAKETE', '[2×F1]', ('KEY:F1', 'KEY:F1'), 'w1'),
    ('GRANATE', '[F2]', ('KEY:F2',), 'w2'),
    ('SPLITTER', '[2×F2]', ('KEY:F2', 'KEY:F2'), 'w3'),
    ('BANANE!', '[3×F2]', ('KEY:F2', 'KEY:F2', 'KEY:F2'), 'w19'),
    ('FLINTE', '[F3]', ('KEY:F3',), 'w4'),
    ('UZI', '[2×F3]', ('KEY:F3', 'KEY:F3'), 'w5'),
    ('FEUERFAUST', '[F4]', ('KEY:F4',), 'w6'),
    ('DRAGONBALL', '[2×F4]', ('KEY:F4', 'KEY:F4'), 'w7'),
    ('DYNAMIT', '[F5]', ('KEY:F5',), 'w8'),
    ('MINE', '[2×F5]', ('KEY:F5', 'KEY:F5'), 'w9'),
    ('SCHAF!', '[3×F5]', ('KEY:F5', 'KEY:F5', 'KEY:F5'), 'w20'),
    ('LUFTANGRIFF', '[F6]', ('KEY:F6',), 'w10'),
    ('TELEPORT', '[2×F6]', ('KEY:F6', 'KEY:F6'), 'w11'),
    ('BRENNER', '[F7]', ('KEY:F7',), 'w12'),
    ('BOHRER', '[2×F7]', ('KEY:F7', 'KEY:F7'), 'w13'),
    ('NINJA-SEIL', '[F8]', ('KEY:F8',), 'w14'),
    ('BUNGEE', '[2×F8]', ('KEY:F8', 'KEY:F8'), 'w15'),
    ('TRÄGER', '[F9]', ('KEY:F9',), 'w16'),
    ('KAMIKAZE', '[F10]', ('KEY:F10',), 'w17'),
)

WORMS_TIPS = (
    ('wm_t1', 'Wind-Physik & Bazooka-Bogen', 'Auf die WIND-Anzeige achten: Hoher Bogen nutzt Rückenwind doppelt!'),
    ('wm_t2', 'Granaten-Zünder (1–5 Sek. + Max/Min Bounce)', 'Mit [1]–[5] Zündzeit setzen, mit [−]/[+] Abpraller regeln.'),
    ('wm_t3', 'Ninja-Seil-Schwung (F8)', 'Mit [▲]/[▼] Seil kürzen/verlängern, mit [◀]/[▶] über Abgründe schwingen -> [Space] Dynamit!'),
    ('wm_t4', 'Reinforcements-Geheimwaffen', 'Bananenbombe (3×F2), Schaf (3×F5, zweites Space = Explosion!) & Brieftaube.'),
    ('wm_t5', 'Sprung & Rückwärtssalto', '[Enter] = Vorwärtssprung · [2× Backspace] = hoher Rückwärtssalto auf Klippen.'),
)


class WormsDeck(_GameStyleDeck):
    KEY = 'worms'
    TABS = ('Waffen-Arsenal', 'Taktik & Gelände', 'Werkzeuge')

    def __init__(self, w):
        super().__init__(w)
        self._fuse = 3

    def paint(self, p):
        w, u = self.w, self.w.u
        W, H = w.width(), w.height()
        self.pad_rect = QRectF()
        art = get_art('worms')

        p.fillRect(0, 0, W, H, qcol('#071a12'))
        draw_bevel_slab(p, QRectF(0.6 * u, 0.6 * u, W - 1.2 * u, H - 1.2 * u),
                        '#0b291c', '#22c55e', '#03110a', bw=2.5, rivets=True, rivet_hex='#ef4444')

        hdr = QRectF(1.6 * u, 1.3 * u, W - 3.2 * u, 9.6 * u)
        draw_bevel_slab(p, hdr, '#0f3826', '#4ade80', '#04140d', bw=2.2, rivets=True, rivet_hex='#facc15')
        sb_w = 24.5 * u if 'statusbar' in art else 0.0
        tw_max = hdr.width() - sb_w - 3.6 * u
        w.text(p, 'WORMS  ·  REINFORCEMENTS CD', 3.0 * u, 1.75 * u, ('d', 2.22, 700, .05), qcol('#ef4444'), tw_max)
        w.text(p, 'TEAM17 ORIGINAL ARSENAL  ·  ZÜNDER 1–5 SEK. & ZIEL-MAUS', 3.0 * u, 4.4 * u, ('d', 1.24, 700, .04), qcol('#86efac'), tw_max)
        if 'statusbar' in art:
            sb_h = sb_w * (32.0 / 320.0) * 1.45
            draw_pix(p, art['statusbar'], QRectF(hdr.right() - sb_w - 1.3 * u, 1.85 * u, sb_w, sb_h), fit='stretch')

        tw = (hdr.width() - 2.8 * u) / len(self.TABS)
        for i, lbl in enumerate(self.TABS):
            tr = QRectF(hdr.x() + 1.4 * u + i * tw + 0.3 * u, 6.6 * u, tw - 0.6 * u, 3.6 * u)
            on = (i == self.tab)
            draw_bevel_slab(p, tr, '#dc2626' if on else '#0b2b1e', '#fca5a5' if on else '#22c55e', '#04120b', bw=1.8)
            self.txt_mid(p, lbl.upper(), tr, ('d', 1.60, 700, .04), qcol('#ffffff' if on else '#bbf7d0'))
            w.hit(tr, lambda i=i: self.set_tab(i), name=f'wm:tab:{i}')

        top = hdr.bottom() + 0.9 * u
        if self.is_tools_tab():
            self.paint_tools_embedded(p, top, '#071a12')
            return True
        if self.tab == 0:
            x0, cw = 1.8 * u, W - 3.6 * u
            # Top fuse 1-5s + bounce +/- + Jump/Backflip/Fire/Skip bar
            gap = 0.55 * u
            fuse_items = [
                *( (f'{s}s', f'KEY:{s}', s) for s in (1, 2, 3, 4, 5) ),
                ('MIN −', 'KEY:KP_Subtract', None),
                ('MAX +', 'KEY:KP_Add', None),
                ('SPRUNG ↵', 'KEY:Return', None),
                ('SALTO ⌫', 'KEY:BackSpace', None),
                ('FEUER ␣', 'KEY:space', None),
            ]
            fbw = (cw - (len(fuse_items) - 1) * gap) / len(fuse_items)
            for fi, (flbl, fcmd, fsec) in enumerate(fuse_items):
                fr = QRectF(x0 + fi * (fbw + gap), top, fbw, 4.3 * u)
                act = (fsec is not None and self._fuse == fsec)
                is_fire = ('FEUER' in flbl)
                fill = '#eab308' if act else ('#b91c1c' if is_fire else '#123c2a')
                draw_bevel_slab(p, fr, fill, '#fef08a' if (act or is_fire) else '#4ade80', '#04120c', bw=1.6)
                self.txt_mid(p, flbl, fr, ('d', 1.32, 700), qcol('#090d0b' if act else '#f8fafc'))

                def _tap_fuse(c=fcmd, sc=fsec):
                    if sc is not None:
                        self._fuse = sc
                    self.send_cmd(c)

                w.hit(fr, _tap_fuse, name=f'wm:fuse:{fi}')

            # Left: 4x5 Original 24x12 Team17 Weapon Matrix · Right: Aim/Camera Trackpad + Skip/Surrender
            wy = top + 5.1 * u
            avail_h = H - wy - 1.6 * u
            lw = cw * 0.62
            rx = x0 + lw + 1.0 * u
            rw = cw - lw - 1.0 * u
            w_gap = 0.55 * u
            wbw = (lw - 3 * w_gap) / 4
            wbh = (avail_h - 4 * w_gap) / 5
            for wi, (wlbl, wkey, wseq, wic_k) in enumerate(WORMS_ARSENAL):
                ri, ci = divmod(wi, 4)
                wr = QRectF(x0 + ci * (wbw + w_gap), wy + ri * (wbh + w_gap), wbw, wbh)
                draw_bevel_slab(p, wr, '#0e3323', '#4ade80', '#04120b', bw=1.8)
                wic = art.get(wic_k)
                if wic is not None and not wic.isNull():
                    iw_p = min(wbw - 1.4 * u, wbh * 0.46 * 2.0)
                    ih_p = iw_p * 0.5
                    ic_r = QRectF(wr.center().x() - iw_p * 0.5, wr.y() + wbh * 0.10, iw_p, ih_p)
                    draw_pix(p, wic, ic_r, fit='stretch')
                    w.text(p, wlbl, wr.x() + 0.25 * u, ic_r.bottom() + 0.22 * u, ('d', 1.24, 700), qcol('#fef08a'), wbw - 0.5 * u, 1)
                    w.text(p, wkey, wr.x() + 0.25 * u, wr.bottom() - 1.45 * u, ('m', 0.94, 700), qcol('#86efac'), wbw - 0.5 * u, 1)
                else:
                    self.txt_mid(p, f'{wlbl} {wkey}', wr, ('d', 1.34, 700), qcol('#fef08a'))
                w.hit(wr, lambda sq=wseq, nm=wlbl: self.send_seq(sq, nm), name=f'wm:w:{wi}')

            # Right top: Skip Go & White Flag + Camera/Menu Trackpad
            uw = (rw - w_gap) / 2
            for ui_i, (ulbl, useq, uic_k) in enumerate((('AUSSETZEN', ('KEY:F11',), 'w21'), ('WAFFEN-MENÜ', ('CLICK:3',), 'w22'))):
                ur = QRectF(rx + ui_i * (uw + w_gap), wy, uw, 4.5 * u)
                draw_bevel_slab(p, ur, '#143d2b', '#facc15', '#04120b', bw=1.7)
                uic = art.get(uic_k)
                if uic is not None and not uic.isNull():
                    draw_pix(p, uic, QRectF(ur.x() + 0.5 * u, ur.y() + 1.0 * u, 3.6 * u, 1.8 * u), fit='stretch')
                    w.text(p, ulbl, ur.x() + 4.3 * u, ur.y() + 1.3 * u, ('d', 1.26, 700), qcol('#fef08a'), uw - 4.6 * u, 1)
                else:
                    self.txt_mid(p, ulbl, ur, ('d', 1.36, 700), qcol('#fef08a'))
                w.hit(ur, lambda sq=useq: self.send_seq(sq), name=f'wm:u:{ui_i}')

            tp_wm = QRectF(rx, wy + 5.2 * u, rw, avail_h - 5.2 * u)
            self.draw_trackpad_surface(p, tp_wm, '#092117', '#4ade80', '#030d08', '#facc15',
                                       'KAMERA-SCHWENK & LUFTANGRIFF-ZIEL', drag_label='Zielen')
        else:
            x0, cw = 2.0 * u, W - 4.0 * u
            area = QRectF(x0, top, cw, H - top - 1.8 * u)

            def draw_wt(ty):
                cy2 = ty
                for cid, title, desc in WORMS_TIPS:
                    on = self.is_done(cid)
                    r = QRectF(x0, cy2, cw, 6.4 * u)
                    if r.bottom() >= area.top() and r.top() <= area.bottom():
                        draw_bevel_slab(p, r, '#16422d' if on else '#0f2e20', '#facc15' if on else '#22c55e', '#04120b', bw=1.8)
                        w.text(p, ('✓  ' if on else '💣  ') + title, r.x() + 1.5 * u, r.y() + 0.75 * u,
                               ('d', 1.84, 700), qcol('#fde047' if on else '#bbf7d0'), cw - 3.0 * u)
                        w.text(p, desc, r.x() + 1.5 * u, r.y() + 3.5 * u, ('u', 1.38, 400), qcol('#e2e8f0'), cw - 3.0 * u)
                        w.hit(r, lambda k=cid: self.toggle_done(k), name=f'wm:{cid}')
                    cy2 += 7.1 * u
                return cy2

            w.scroller(p, 'wm_tips', area, draw_wt)
        return True


# =====================================================================================================================
# 10. THEME PARK CD ('themepark') — Bullfrog 1994 Carnival Lawn, Original MPANEL Icons, Inspector & Build Trackpad
# =====================================================================================================================
TP_ACTIONS = (
    ('GEHWEGE', 'Wege bauen [F1]', 'KEY:F1', 'ic_path'),
    ('WARTELINIE', 'Anstehen [F2]', 'KEY:F2', 'ic_queue'),
    ('ATTRAKTION', 'Fahrgeschäfte [F3]', 'KEY:F3', 'ic_rides'),
    ('BUDEN & SHOPS', 'Verkauf [F4]', 'KEY:F4', 'ic_shops'),
    ('PARK-DEKO', 'Bäume & Zierde [F5]', 'KEY:F5', 'ic_scenery'),
    ('PERSONAL', 'Einstellen [S]', 'KEY:s', 'ic_staff'),
    ('FORSCHUNG', 'Labor-Budget [R]', 'KEY:r', 'ic_research'),
    ('FINANZEN', 'Kredit & Aktien [F]', 'KEY:f', 'ic_finance'),
    ('LAGER & WAREN', 'Bestellung [G]', 'KEY:g', 'ic_money'),
    ('WELTKARTE', 'Auktionen [M]', 'KEY:m', 'ic_map'),
    ('BESUCHER-INFO', 'Stimmung [I]', 'KEY:i', 'ic_mood'),
    ('OPTIONEN', 'Speichern [Esc]', 'KEY:Escape', 'ic_ticket'),
)

TP_TIPS = (
    ('tp_1', 'Pommes + Salz → Cola-Umsatzboom', 'Salzanteil bei Pommes leicht erhöhen -> Besucher kaufen direkt daneben Softdrinks!'),
    ('tp_2', 'Mechaniker-Patrouillen & Rauch-Warnung', 'Sobald eine Attraktion dunkel raucht: Mechaniker sofort hinziehen, sonst explodiert sie!'),
    ('tp_3', 'Warteschlangen-Kurven + Entertainer', 'Lange Schlangen in Schlangenlinien legen und einen Entertainer am Eingang postieren.'),
    ('tp_4', 'Forschung früh auf Achterbahnen & Bus', 'Bessere Parkbusse bringen doppelt so viele zahlende Gäste durchs Haupttor.'),
    ('tp_5', 'Tarif- & Lieferverhandlungen', 'Handschlag genau vor dem roten Wut-Balken stoppen für maximale Marge.'),
)


class ThemeParkDeck(_GameStyleDeck):
    KEY = 'themepark'
    TABS = ('Park-Inspektor', 'Bullfrog-Ratgeber', 'Werkzeuge')

    def paint(self, p):
        w, u = self.w, self.w.u
        W, H = w.width(), w.height()
        self.pad_rect = QRectF()
        art = get_art('themepark')

        p.fillRect(0, 0, W, H, qcol('#1a330e'))
        draw_bevel_slab(p, QRectF(0.6 * u, 0.6 * u, W - 1.2 * u, H - 1.2 * u),
                        '#2d5418', '#a3e635', '#112208', bw=2.5, rivets=True, rivet_hex='#facc15',
                        tex=art.get('grass'), tex_alpha=0.42)

        hdr = QRectF(1.6 * u, 1.3 * u, W - 3.2 * u, 9.6 * u)
        draw_bevel_slab(p, hdr, '#1e3a8a', '#60a5fa', '#0c193d', bw=2.2, rivets=True, rivet_hex='#facc15')
        tx_tp = 2.8 * u
        if 'bullfrog' in art:
            draw_pix(p, art['bullfrog'], QRectF(2.7 * u, 1.75 * u, 3.6 * u, 4.5 * u))
            tx_tp = 7.0 * u
        logo_w = 18.0 * u if 'logo' in art else 0.0
        w.text(p, 'THEME PARK  ·  CD-ROM EDITION', tx_tp, 1.75 * u, ('d', 2.28, 700, .05), qcol('#fef08a'), hdr.width() - tx_tp - logo_w - 2.0 * u)
        w.text(p, 'BULLFROG 1994  ·  PARK-BAUPULT & MANAGEMENT-MAUS', tx_tp, 4.4 * u, ('d', 1.28, 700, .05), qcol('#93c5fd'), hdr.width() - tx_tp - logo_w - 2.0 * u)
        if 'logo' in art:
            draw_pix(p, art['logo'], QRectF(hdr.right() - logo_w - 1.4 * u, 2.0 * u, logo_w, 3.4 * u), fit='stretch')

        tw = (hdr.width() - 2.8 * u) / len(self.TABS)
        for i, lbl in enumerate(self.TABS):
            tr = QRectF(hdr.x() + 1.4 * u + i * tw + 0.3 * u, 6.6 * u, tw - 0.6 * u, 3.6 * u)
            on = (i == self.tab)
            draw_bevel_slab(p, tr, '#eab308' if on else '#1d4ed8', '#fef08a' if on else '#93c5fd', '#172554', bw=1.8)
            self.txt_mid(p, lbl.upper(), tr, ('d', 1.60, 700, .04), qcol('#111827' if on else '#ffffff'))
            w.hit(tr, lambda i=i: self.set_tab(i), name=f'tp:tab:{i}')

        top = hdr.bottom() + 1.0 * u
        if self.is_tools_tab():
            self.paint_tools_embedded(p, top, '#1a330e')
            return True
        if self.tab == 0:
            x0, cw = 1.9 * u, W - 3.8 * u
            lw = cw * 0.56
            rx = x0 + lw + 1.2 * u
            rw = cw - lw - 1.2 * u
            gap = 0.7 * u
            bw = (lw - 2 * gap) / 3
            bh = (H - top - 1.8 * u - 3 * gap) / 4
            for idx, (lbl, sub, cmd, ic_k) in enumerate(TP_ACTIONS):
                ri, ci = divmod(idx, 3)
                br = QRectF(x0 + ci * (bw + gap), top + ri * (bh + gap), bw, bh)
                draw_bevel_slab(p, br, '#1e40af', '#93c5fd', '#0f172a', bw=2.0, rivets=True, rivet_hex='#facc15')
                ic = art.get(ic_k)
                if ic is not None and not ic.isNull():
                    draw_pix(p, ic, QRectF(br.x() + 0.8 * u, br.y() + bh * 0.09, bw - 1.6 * u, bh * 0.45))
                    w.text(p, lbl, br.x() + 0.35 * u, br.y() + bh * 0.57, ('d', 1.38, 700), qcol('#fef08a'), bw - 0.7 * u, 1)
                    w.text(p, sub, br.x() + 0.35 * u, br.y() + bh * 0.78, ('u', 1.02, 600), qcol('#dbeafe'), bw - 0.7 * u, 1)
                else:
                    self.txt_mid(p, lbl, br, ('d', 1.50, 700), qcol('#fef08a'))
                w.hit(br, lambda s=cmd: self.send_cmd(s), name=f'tp:act:{idx}')

            zw = (rw - gap) / 2
            for zi, (zl, zc) in enumerate((('PAUSE [P]', 'KEY:p'), ('TEMPO [Space]', 'KEY:space'))):
                zr = QRectF(rx + zi * (zw + gap), top, zw, 4.3 * u)
                draw_bevel_slab(p, zr, '#b45309' if zi else '#1e3a8a', '#fde047', '#0f172a', bw=1.8)
                self.txt_mid(p, zl, zr, ('d', 1.44, 700), qcol('#fef9c3'))
                w.hit(zr, lambda s=zc: self.send_cmd(s), name=f'tp:spd:{zi}')

            tp_r = QRectF(rx, top + 5.0 * u, rw, H - (top + 5.0 * u) - 1.8 * u)
            self.draw_trackpad_surface(p, tp_r, '#11264d', '#60a5fa', '#081226', '#facc15',
                                       'BULLFROG PARK-BAUZEIGER & WEGE', drag_label='Weg ziehen')
        else:
            x0, cw = 2.0 * u, W - 4.0 * u
            area = QRectF(x0, top, cw, H - top - 1.8 * u)

            def draw_tpt(ty):
                cy2 = ty
                for cid, title, desc in TP_TIPS:
                    on = self.is_done(cid)
                    r = QRectF(x0, cy2, cw, 6.4 * u)
                    if r.bottom() >= area.top() and r.top() <= area.bottom():
                        draw_bevel_slab(p, r, '#1d4d26' if on else '#1e3a8a', '#a3e635' if on else '#facc15', '#0b1736', bw=1.8)
                        w.text(p, ('✓  ' if on else '🎡  ') + title, r.x() + 1.5 * u, r.y() + 0.75 * u,
                               ('d', 1.84, 700), qcol('#bef264' if on else '#fef08a'), cw - 3.0 * u)
                        w.text(p, desc, r.x() + 1.5 * u, r.y() + 3.5 * u, ('u', 1.38, 400), qcol('#e2e8f0'), cw - 3.0 * u)
                        w.hit(r, lambda k=cid: self.toggle_done(k), name=f'tp:{cid}')
                    cy2 += 7.1 * u
                return cy2

            w.scroller(p, 'tp_tips', area, draw_tpt)
        return True


# =====================================================================================================================
# 11. CLASSIC MACINTOSH & INFOCOM ('mac_classic') — Apple System 7.5 Platinum Desktop, ⌘ Shortcuts & Infocom Parser
# =====================================================================================================================
MAC_SHORTCUTS = (
    ('⌘ O  ÖFFNEN', 'KEY:Alt_L+o'),
    ('⌘ W  FENSTER ZU', 'KEY:Alt_L+w'),
    ('⌘ S  SICHERN', 'KEY:Alt_L+s'),
    ('⌘ Q  BEENDEN', 'KEY:Alt_L+q'),
    ('⌘ Z  WIDERRUF', 'KEY:Alt_L+z'),
    ('⌘ E  AUSWERFEN', 'KEY:Alt_L+e'),
    ('⏎  OK / RETURN', 'KEY:Return'),
    ('⌫  LÖSCHEN', 'KEY:BackSpace'),
    ('ESC / ABBRUCH', 'KEY:Escape'),
)

INFOCOM_VERBS = (
    ('LOOK', 'LOOK\n', 'Raum ansehen'),
    ('INVENTORY', 'INVENTORY\n', 'Gepäck prüfen'),
    ('EXAMINE …', 'EXAMINE ', 'Untersuchen'),
    ('TAKE …', 'TAKE ', 'Aufheben'),
    ('OPEN …', 'OPEN ', 'Öffnen'),
    ('READ …', 'READ ', 'Lesen'),
    ('LIGHT LAMP', 'TURN ON LAMP\n', 'Laterne an'),
    ('TAKE ALL', 'TAKE ALL\n', 'Alles nehmen'),
    ('WAIT (Z)', 'Z\n', '1 Zug warten'),
    ('AGAIN (G)', 'G\n', 'Wiederholen'),
    ('SAVE', 'SAVE\n', 'Spiel sichern'),
    ('RESTORE', 'RESTORE\n', 'Spiel laden'),
)

INFOCOM_DIRS = (
    ('NW', 'NW\n'), ('▲ NORTH', 'N\n'), ('NE', 'NE\n'),
    ('◀ WEST', 'W\n'), ('UP ▲', 'U\n'), ('EAST ▶', 'E\n'),
    ('SW', 'SW\n'), ('▼ SOUTH', 'S\n'), ('SE', 'SE\n'),
    ('IN', 'IN\n'), ('DOWN ▼', 'D\n'), ('OUT', 'OUT\n'),
)


class MacClassicDeck(_GameStyleDeck):
    KEY = 'mac_classic'
    TABS = ('System 7 & Maus', 'Infocom-Parser', 'Werkzeuge')

    def __init__(self, w):
        super().__init__(w)
        if 'infocom' in str((w.RUN or {}).get('t') or '').lower():
            self.tab = 1

    def _draw_platinum_window(self, p, rect, title_txt, u):
        # Classic Macintosh System 7.5 Platinum window with 1px black frame, drop shadow, pinstripes & close/zoom boxes
        p.fillRect(QRectF(rect.x() + 3, rect.y() + 3, rect.width(), rect.height()), qcol('#000000', 0.45))
        p.fillRect(rect, qcol('#dedee6'))
        p.setPen(QPen(qcol('#111111'), 1.8))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(rect)

        tb = QRectF(rect.x() + 2, rect.y() + 2, rect.width() - 4, 3.1 * u)
        p.fillRect(tb, qcol('#ccccd6'))
        p.setPen(QPen(qcol('#8e8e98'), 1.0))
        yy = tb.y() + 4
        while yy < tb.bottom() - 3:
            p.drawLine(QPointF(tb.x() + 6, yy), QPointF(tb.right() - 6, yy))
            yy += 3
        p.setPen(QPen(qcol('#111111'), 1.4))
        p.drawLine(QPointF(rect.x(), tb.bottom()), QPointF(rect.right(), tb.bottom()))
        # Close box & Zoom box
        for bx in (tb.x() + 0.7 * u, tb.right() - 2.3 * u):
            box_r = QRectF(bx, tb.y() + 0.65 * u, 1.6 * u, 1.6 * u)
            p.fillRect(box_r, qcol('#efeff5'))
            p.setPen(QPen(qcol('#111111'), 1.3))
            p.drawRect(box_r)
        # Centered title pill
        tw_lbl = min(tb.width() - 8.0 * u, (len(title_txt) * 0.92 + 3.0) * u)
        tpill = QRectF(tb.center().x() - tw_lbl * 0.5, tb.y() + 0.2 * u, tw_lbl, tb.height() - 0.4 * u)
        p.fillRect(tpill, qcol('#ccccd6'))
        self.txt_mid(p, title_txt, tpill, ('d', 1.42, 700, .03), qcol('#111111'))

    def paint(self, p):
        w, u = self.w, self.w.u
        W, H = w.width(), w.height()
        self.pad_rect = QRectF()

        # Classic System 7 Desktop Lilac-Slate dithered backdrop + Top White Apple Menu Bar
        p.fillRect(0, 0, W, H, qcol('#5a6282'))
        mbar = QRectF(0, 0, W, 3.4 * u)
        p.fillRect(mbar, qcol('#f4f4f8'))
        p.setPen(QPen(qcol('#111111'), 1.8))
        p.drawLine(QPointF(0, mbar.bottom()), QPointF(W, mbar.bottom()))
        ap_img = mister_art.make_mac_sprite('apple_rainbow')
        draw_pix(p, ap_img, QRectF(1.4 * u, 0.55 * u, 2.1 * u, 2.1 * u))
        w.text(p, 'Ablage   Bearbeiten   Ansicht   Spezial   Infocom', 4.3 * u, 0.7 * u, ('u', 1.42, 700), qcol('#111111'), W * 0.6)
        w.text(p, 'Macintosh System 7.5', W - 21.0 * u, 0.7 * u, ('u', 1.38, 700), qcol('#333344'), 19.5 * u, 2)

        win = QRectF(1.4 * u, 4.3 * u, W - 2.8 * u, H - 5.5 * u)
        self._draw_platinum_window(p, win, 'MACINTOSH CLASSIC  ·  ADB-MAUS & Z-MACHINE', u)

        # Tabs inside Platinum Toolbar
        ty0 = win.y() + 4.0 * u
        tw = (win.width() - 3.6 * u) / len(self.TABS)
        for i, lbl in enumerate(self.TABS):
            tr = QRectF(win.x() + 1.8 * u + i * tw + 0.3 * u, ty0, tw - 0.6 * u, 3.5 * u)
            on = (i == self.tab)
            draw_bevel_slab(p, tr, '#262630' if on else '#efeff5', '#ffffff', '#71717a', bw=1.8)
            self.txt_mid(p, lbl.upper(), tr, ('d', 1.52, 700, .03), qcol('#ffffff' if on else '#111111'))
            w.hit(tr, lambda i=i: self.set_tab(i), name=f'mc:tab:{i}')

        top = ty0 + 4.4 * u
        if self.is_tools_tab():
            self.paint_tools_embedded(p, top, '#272936')
            return True
        if self.tab == 0:
            x0, cw = win.x() + 1.8 * u, win.width() - 3.6 * u
            lw = cw * 0.44
            rx = x0 + lw + 1.2 * u
            rw = cw - lw - 1.2 * u

            # Happy Mac Hero Card + 3x3 Macintosh ⌘ Command Grid
            card = QRectF(x0, top, lw, 6.2 * u)
            draw_bevel_slab(p, card, '#efeff5', '#ffffff', '#8e8e98', bw=1.8)
            hm = mister_art.make_mac_sprite('happy_mac')
            draw_pix(p, hm, QRectF(card.x() + 1.0 * u, card.y() + 0.8 * u, 4.2 * u, 4.6 * u))
            w.text(p, 'HAPPY MAC  ·  MINI vMAC', card.x() + 5.9 * u, card.y() + 0.95 * u, ('d', 1.62, 700), qcol('#111111'), lw - 6.6 * u)
            w.text(p, '⌘-Befehle & präzise Desktop-Maus', card.x() + 5.9 * u, card.y() + 3.45 * u, ('u', 1.22, 600), qcol('#3f3f46'), lw - 6.6 * u)

            gy = card.bottom() + 0.8 * u
            gap = 0.65 * u
            bw = (lw - 2 * gap) / 3
            bh = (win.bottom() - gy - 1.4 * u - 2 * gap) / 3
            for idx, (mlbl, mcmd) in enumerate(MAC_SHORTCUTS):
                ri, ci = divmod(idx, 3)
                br = QRectF(x0 + ci * (bw + gap), gy + ri * (bh + gap), bw, bh)
                draw_bevel_slab(p, br, '#f4f4f8', '#ffffff', '#71717a', bw=1.8)
                self.txt_mid(p, mlbl, br, ('d', 1.32, 700), qcol('#111111'))
                w.hit(br, lambda s=mcmd: self.send_cmd(s), name=f'mc:cmd:{idx}')

            tp_mc = QRectF(rx, top, rw, win.bottom() - top - 1.4 * u)
            self.draw_trackpad_surface(p, tp_mc, '#222430', '#a1a1aa', '#09090b', '#38bdf8',
                                       'APPLE DESKTOP BUS (ADB) MAUS-TRACKPAD', drag_label='Ziehen')
        else:
            # Infocom Z-Machine Parser Desk (1-Tap Verbs + Compass Rose)
            x0, cw = win.x() + 1.8 * u, win.width() - 3.6 * u
            lw = cw * 0.58
            rx = x0 + lw + 1.2 * u
            rw = cw - lw - 1.2 * u
            gap = 0.65 * u
            bw = (lw - 2 * gap) / 3
            bh = (win.bottom() - top - 1.4 * u - 3 * gap) / 4
            for idx, (vlbl, vphr, vsub) in enumerate(INFOCOM_VERBS):
                ri, ci = divmod(idx, 3)
                br = QRectF(x0 + ci * (bw + gap), top + ri * (bh + gap), bw, bh)
                draw_bevel_slab(p, br, '#faf6e8', '#ffffff', '#a8a29e', bw=1.8)
                w.text(p, vlbl, br.x() + 0.4 * u, br.y() + bh * 0.18, ('m', 1.34, 700), qcol('#1c1917'), bw - 0.8 * u, 1)
                w.text(p, vsub, br.x() + 0.4 * u, br.y() + bh * 0.58, ('u', 1.06, 600), qcol('#57534e'), bw - 0.8 * u, 1)
                w.hit(br, lambda ph=vphr, lb=vlbl: self.type_phrase(ph, f'> {lb}'), name=f'mc:vb:{idx}')

            # Right: Zork Brass Lantern Banner + 4x3 Compass Rose
            lan_r = QRectF(rx, top, rw, 5.4 * u)
            draw_bevel_slab(p, lan_r, '#292524', '#facc15', '#0c0a09', bw=1.8)
            lan = mister_art.make_mac_sprite('lantern')
            draw_pix(p, lan, QRectF(lan_r.x() + 0.9 * u, lan_r.y() + 0.7 * u, 3.8 * u, 4.0 * u))
            w.text(p, 'INFOCOM Z-MACHINE', lan_r.x() + 5.2 * u, lan_r.y() + 0.8 * u, ('m', 1.42, 700), qcol('#fde047'), rw - 5.8 * u)
            w.text(p, 'Zork · Planetfall · Hitchhiker', lan_r.x() + 5.2 * u, lan_r.y() + 3.0 * u, ('u', 1.16, 500), qcol('#e7e5e4'), rw - 5.8 * u)

            dy = lan_r.bottom() + 0.8 * u
            dw = (rw - 2 * gap) / 3
            dh = (win.bottom() - dy - 1.4 * u - 3 * gap) / 4
            for di, (dlbl, dphr) in enumerate(INFOCOM_DIRS):
                ri, ci = divmod(di, 3)
                dr = QRectF(rx + ci * (dw + gap), dy + ri * (dh + gap), dw, dh)
                is_cardinal = ('▲' in dlbl or '▼' in dlbl or '◀' in dlbl or '▶' in dlbl)
                draw_bevel_slab(p, dr, '#1e293b' if is_cardinal else '#f4f4f8', '#94a3b8', '#0f172a', bw=1.7)
                self.txt_mid(p, dlbl, dr, ('d', 1.38, 700), qcol('#fde047' if is_cardinal else '#111111'))
                w.hit(dr, lambda ph=dphr, lb=dlbl: self.type_phrase(ph, f'> {lb}'), name=f'mc:dir:{di}')
        return True


MISTER_DECK_MAP = {
    'settlers2': Settlers2Deck,
    'homm2': Homm2Deck,
    'warcraft2': Warcraft2Deck,
    'darkforces': DarkForcesDeck,
    'blood': BloodDeck,
    'duke3d': Duke3dDeck,
    'raze_fps': BloodDeck,
    'dm_runes': DmRunesDeck,
    'xwing': XwingDeck,
    'worms': WormsDeck,
    'themepark': ThemeParkDeck,
    'mac_classic': MacClassicDeck,
}


def Deck(w):
    run = w.RUN or {}
    port_info = run.get('port') if isinstance(run.get('port'), dict) else {}
    title_low = str(run.get('t') or '').lower()
    gid_low = str(run.get('id') or '').lower()
    if 'duke' in title_low or 'duke' in gid_low:
        return Duke3dDeck(w)
    if 'blood' in title_low or 'blood' in gid_low:
        return BloodDeck(w)
    key = (run.get('companion') or port_info.get('sub') or '').lower()
    if not key:
        for k in MISTER_DECK_MAP:
            if k in gid_low or k in title_low:
                key = k
                break
    cls = MISTER_DECK_MAP.get(key, Settlers2Deck)
    return cls(w)
