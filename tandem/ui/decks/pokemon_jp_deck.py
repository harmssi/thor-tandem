"""Dual-Screen Kanto-Pokédex & Game-Boy-DMG Live-Japanisch-Deck ('pokemon_jp')
für Pocket Monsters: Aka (Japan, Rev 1) auf dem AYN Thor:
- Oberer OLED: Japanisches Original-Modul (ROM CRC 0xB77BE1E0) in Gambatte / PokeDaisy
- Unterer OLED: Authentisches 1996er Kanto-Pokédex-Gehäuse mit DMG-01-Displayrahmen,
  doppelt pixelgerahmtem Gen-1-RPG-Dialogkasten (Kana + Wort-für-Wort-Romaji),
  ▶-Kampf-/Auswahlmenü, grünem Pokédex-LCD-Übersetzungsfeld & Trainer-Grammatik-Tafeln."""
import json, os, socket, threading, time, urllib.request
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QLinearGradient, QPainterPath, QPen, QRadialGradient
from decks.mister_art import draw_pix, get_pokemon_rom_tiles
from decks.native_base import CompanionBase, qcol

GLOSSAR = (
    ('たたかう', 'tatakau', 'Kämpfen'),
    ('どうぐ', 'dougu', 'Werkzeug / Beutel'),
    ('ポケモン', 'pokemon', 'Pokémon-Team'),
    ('にげる', 'nigeru', 'Fliehen'),
    ('ずかん', 'zukan', 'Pokédex (Lexikon)'),
    ('レポート', 'repooto', 'Bericht (Speichern)'),
    ('つよさをみる', 'tsuyosa o miru', 'Stärke / Status ansehen'),
    ('いれかえ', 'irekae', 'Reihenfolge tauschen'),
    ('あずける / ひきとる', 'azukeru / hikitoru', 'PC: Einlagern / Abholen'),
    ('かいにきた / うりにきた', 'kai ni kita / uri ni kita', 'Markt: Kaufen / Verkaufen'),
    ('こうげき / ぼうぎょ', 'kougeki / bougyo', 'Angriff / Verteidigung'),
    ('すばやさ / とくしゅ', 'subayasa / tokushu', 'Initiative / Spezial'),
)


def _lan_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(('10.192.50.1', 80))
            return s.getsockname()[0]
    except OSError:
        return '127.0.0.1'


class PokemonJpDeck(CompanionBase):
    KEY = 'pokemon_jp'
    TABS = ('Live-Dialog', 'Lexikon', 'Werkzeuge')
    SHELL_RED = '#b91c1c'
    SHELL_DARK = '#7f1d1d'
    SHELL_DEEP = '#3b0a0a'
    BEZEL = '#363942'
    BEZEL_DARK = '#23262d'
    GB_PAPER = '#f2f6e4'
    GB_PAPER_SHADE = '#dfe8c8'
    GB_INK = '#141a14'
    GB_MID = '#4c5c48'
    LCD_BG = '#132419'
    LCD_INK = '#dcfce7'
    LCD_GLOW = '#4ade80'
    ACCENT_GOLD = '#facc15'

    def __init__(self, w):
        super().__init__(w, self.KEY)
        self._alive = True
        self._lan = _lan_ip()
        self._big_romaji = False
        self._stand = {
            'zeilen': [],
            'wahl': [],
            'deutsch': '',
            'grammatik': [],
            'verlauf': [],
            'pfeil': False,
            'alt': False,
            'info': 'Verbinde mit Live-Erkennung (:8080) …',
        }
        if os.environ.get('QT_QPA_PLATFORM') != 'offscreen':
            threading.Thread(target=self._poll_loop, daemon=True).start()

    def _ra_cmd(self, name):
        self.w.haptic()
        if os.environ.get('QT_QPA_PLATFORM') == 'offscreen':
            return

        def work():
            try:
                req = urllib.request.Request(
                    f'{self.server}api/retroarch',
                    data=json.dumps({'name': name}).encode('utf-8'),
                    headers={'Content-Type': 'application/json', 'Origin': self.origin},
                    method='POST',
                )
                urllib.request.urlopen(req, timeout=2.5).read()
            except Exception:
                pass

        threading.Thread(target=work, daemon=True).start()

    def _scan_once(self):
        self.w.haptic()
        if os.environ.get('QT_QPA_PLATFORM') == 'offscreen':
            return

        def work():
            try:
                with urllib.request.urlopen('http://127.0.0.1:8080/stand', timeout=0.9) as r:
                    d = json.loads(r.read().decode('utf-8'))
                self._stand = d
                self.w.result.emit(lambda _: self.w.update(), None)
            except Exception:
                pass

        threading.Thread(target=work, daemon=True).start()

    def _toggle_romaji_size(self):
        self._big_romaji = not self._big_romaji
        self.w.haptic()
        self.w.update()

    def close(self):
        self._alive = False
        super().close()

    def _poll_loop(self):
        last_sig = None
        while self._alive:
            try:
                with urllib.request.urlopen('http://127.0.0.1:8080/stand', timeout=0.8) as r:
                    d = json.loads(r.read().decode('utf-8'))
                sig = (
                    d.get('deutsch'),
                    d.get('alt'),
                    d.get('pfeil'),
                    d.get('info'),
                    repr(d.get('zeilen')),
                    repr(d.get('wahl')),
                    len(d.get('verlauf') or ()),
                )
                if sig != last_sig:
                    last_sig = sig
                    self._stand = d
                    self.w.result.emit(lambda _: self.w.update(), None)
            except Exception:
                pass
            time.sleep(0.18)

    def _draw_pokeball_glyph(self, p, cx, cy, r, alpha=1.0):
        p.save()
        p.setPen(QPen(qcol(self.GB_INK, alpha), max(1.5, r * 0.18)))
        p.setBrush(QBrush(qcol('#dc2626', alpha)))
        p.drawEllipse(QPointF(cx, cy), r, r)
        # Bottom white half
        path = QPainterPath()
        path.moveTo(cx - r, cy)
        path.arcTo(QRectF(cx - r, cy - r, 2 * r, 2 * r), 180, 180)
        path.closeSubpath()
        p.fillPath(path, QBrush(qcol('#f8fafc', alpha)))
        p.drawEllipse(QPointF(cx, cy), r, r)
        p.drawLine(QPointF(cx - r, cy), QPointF(cx + r, cy))
        p.setBrush(QBrush(qcol('#f8fafc', alpha)))
        p.drawEllipse(QPointF(cx, cy), r * 0.34, r * 0.34)
        p.restore()

    def _draw_gb_dialog_frame(self, p, rect, u, alpha=1.0, paper=None):
        """Authentic 1996 Gen-1 Pokémon double-pixel dialog border with Pokéball corner pips."""
        fill = paper or self.GB_PAPER
        x, y, rw, rh = rect.x(), rect.y(), rect.width(), rect.height()
        px = max(2.0, round(0.22 * u))
        # Subtle drop shadow on DMG screen well
        p.fillRect(QRectF(x + px * 1.5, y + px * 1.5, rw, rh), qcol('#0b0f0c', 0.42 * alpha))
        # Outer cream paper slab
        p.fillRect(rect, qcol(fill, alpha))
        # Top & bottom subtle scanband shading
        p.fillRect(QRectF(x + px * 2, y + rh - px * 4, rw - px * 4, px * 2), qcol(self.GB_PAPER_SHADE, 0.75 * alpha))

        ink = qcol(self.GB_INK, alpha)
        mid = qcol(self.GB_MID, alpha)
        # Outer pixel border
        p.save()
        p.setPen(QPen(ink, px))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(QRectF(x + px * 0.5, y + px * 0.5, rw - px, rh - px))
        # Inner pixel border (Gen-1 double line)
        inset = px * 2.6
        p.setPen(QPen(ink, max(1.5, px * 0.85)))
        p.drawRect(QRectF(x + inset, y + inset, rw - 2 * inset, rh - 2 * inset))

        # 4 iconic Gen-1 corner Pokéball/square ornaments (from actual Japanese cartridge ROM 0x10E99 when present!)
        rom_t = get_pokemon_rom_tiles()
        c_tile = rom_t.get('corner_tl')
        cs = px * 3.2
        for cx, cy in (
            (x + px * 0.9, y + px * 0.9),
            (x + rw - px * 0.9 - cs, y + px * 0.9),
            (x + px * 0.9, y + rh - px * 0.9 - cs),
            (x + rw - px * 0.9 - cs, y + rh - px * 0.9 - cs),
        ):
            if c_tile is not None and not c_tile.isNull():
                p.fillRect(QRectF(cx, cy, cs, cs), qcol(fill, alpha))
                draw_pix(p, c_tile, QRectF(cx, cy, cs, cs), fit='stretch', alpha=alpha)
            else:
                p.fillRect(QRectF(cx, cy, cs, cs), ink)
                p.fillRect(QRectF(cx + px * 0.65, cy + px * 0.65, cs - px * 1.3, cs - px * 1.3), qcol('#dc2626', alpha))
                p.fillRect(QRectF(cx + px * 1.15, cy + px * 1.15, cs - px * 2.3, cs - px * 2.3), qcol(fill, alpha))
        # Mid-olive inner trim dots along horizontal bars
        p.fillRect(QRectF(x + inset + cs, y + px * 1.45, rw - 2 * (inset + cs), px * 0.55), mid)
        p.fillRect(QRectF(x + inset + cs, y + rh - px * 2.0, rw - 2 * (inset + cs), px * 0.55), mid)
        p.restore()

    def _draw_header(self, p, W, u):
        """1996 Kanto Red Pokédex upper casing with glowing blue crystal lens, R/Y/G LEDs & stepped hinge."""
        w = self.w
        hh = 7.4 * u
        g = QLinearGradient(0, 0, 0, hh)
        g.setColorAt(0.0, qcol('#dc2626'))
        g.setColorAt(0.55, qcol(self.SHELL_RED))
        g.setColorAt(1.0, qcol('#881313'))
        p.fillRect(QRectF(0, 0, W, hh), QBrush(g))
        # Top specular highlight ridge
        p.fillRect(QRectF(0, 0, W, 0.24 * u), qcol('#fca5a5', 0.45))

        # Iconic Kanto Pokédex stepped diagonal seam line!
        seam_l = hh - 0.25 * u
        seam_r = hh - 1.25 * u
        step_x1 = 15.8 * u
        step_x2 = 18.6 * u
        p.save()
        seam_path = QPainterPath()
        seam_path.moveTo(0, seam_l)
        seam_path.lineTo(step_x1, seam_l)
        seam_path.lineTo(step_x2, seam_r)
        seam_path.lineTo(W, seam_r)
        p.setPen(QPen(qcol(self.SHELL_DEEP), max(2.5, 0.34 * u)))
        p.drawPath(seam_path)
        hl_path = QPainterPath()
        hl_path.moveTo(0, seam_l - 0.24 * u)
        hl_path.lineTo(step_x1, seam_l - 0.24 * u)
        hl_path.lineTo(step_x2, seam_r - 0.24 * u)
        hl_path.lineTo(W, seam_r - 0.24 * u)
        p.setPen(QPen(qcol('#f87171', 0.42), max(1.0, 0.14 * u)))
        p.drawPath(hl_path)

        # Big Blue Crystal Sensor Lens (top-left)
        lcx, lcy, lr = 4.3 * u, 3.55 * u, 2.35 * u
        p.setPen(QPen(qcol(self.SHELL_DEEP), max(1.5, 0.2 * u)))
        p.setBrush(QBrush(qcol('#f1f5f9')))
        p.drawEllipse(QPointF(lcx, lcy), lr, lr)
        rg = QRadialGradient(QPointF(lcx - lr * 0.28, lcy - lr * 0.28), lr * 1.15)
        rg.setColorAt(0.0, qcol('#bae6fd'))
        rg.setColorAt(0.38, qcol('#38bdf8'))
        rg.setColorAt(0.82, qcol('#0284c7'))
        rg.setColorAt(1.0, qcol('#0c4a6e'))
        p.setPen(QPen(qcol('#082f49'), max(1.2, 0.14 * u)))
        p.setBrush(QBrush(rg))
        p.drawEllipse(QPointF(lcx, lcy), lr * 0.78, lr * 0.78)
        # Specular gleam on lens
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(qcol('#ffffff', 0.86)))
        p.drawEllipse(QPointF(lcx - lr * 0.3, lcy - lr * 0.3), lr * 0.24, lr * 0.17)
        w.hit(QRectF(lcx - lr, lcy - lr, 2 * lr, 2 * lr), self._scan_once, name='pkjp:lens_scan')

        # Three Kanto Status LEDs (Red, Yellow, Green)
        info = self._stand.get('info') or 'bereit'
        is_live = (info == 'bereit' and not self._stand.get('alt'))
        leds = (
            ('#ef4444', '#7f1d1d', not is_live),
            ('#facc15', '#713f12', bool(self._stand.get('alt'))),
            ('#22c55e', '#14532d', is_live),
        )
        for idx, (bright, dim, lit) in enumerate(leds):
            ex = 8.1 * u + idx * 1.85 * u
            ey = 1.65 * u
            er = 0.56 * u
            p.setPen(QPen(qcol(self.SHELL_DEEP), max(1.2, 0.13 * u)))
            p.setBrush(QBrush(qcol(bright if lit else dim)))
            p.drawEllipse(QPointF(ex, ey), er, er)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(qcol('#ffffff', 0.65 if lit else 0.22)))
            p.drawEllipse(QPointF(ex - er * 0.28, ey - er * 0.28), er * 0.28, er * 0.28)
        p.restore()

        # Moulded Pokédex Tactical Mode Buttons (right side)
        tw_tot = W * 0.36
        tx0 = W - tw_tot - 1.5 * u
        gap = 0.5 * u
        tw = (tw_tot - gap * (len(self.TABS) - 1)) / len(self.TABS)

        # Pokédex Title (clear left column) & Recessed Green Status Micro-LCD (middle column, zero overlap)
        w.text(p, 'KANTO DEX', 13.1 * u, 0.92 * u, ('m', 0.92, 700, 0.05), qcol('#fecaca', 0.88), 8.2 * u)
        w.text(p, 'ポケットモンスター 赤', 7.35 * u, 2.85 * u, ('u', 1.32, 800), qcol('#fffbeb'), 13.8 * u)
        lcd_x = 21.3 * u
        lcd_w = max(10.5 * u, tx0 - lcd_x - 0.85 * u)
        lcd_r = QRectF(lcd_x, 1.15 * u, lcd_w, 4.35 * u)
        w.box(p, lcd_r, 0.65 * u, qcol('#102016'), qcol('#450a0a'))
        live_tag = '● KANTO-SCAN AKTIV' if is_live else ('◌ SCAN BEREIT (:8080)' if '8080' in info else f'◌ {info}')
        w.text(p, live_tag, lcd_r.x() + 0.65 * u, lcd_r.y() + 0.52 * u,
               ('m', 0.96, 700), qcol('#4ade80' if is_live else self.ACCENT_GOLD), lcd_r.width() - 1.3 * u)
        w.text(p, f'Zoom {self._lan}:8080', lcd_r.x() + 0.65 * u, lcd_r.y() + 2.42 * u,
               ('m', 0.92, 600), qcol('#86efac', 0.9), lcd_r.width() - 1.3 * u)

        for idx, lbl in enumerate(self.TABS):
            on = self.tab == idx
            tr = QRectF(tx0 + idx * (tw + gap), 1.15 * u, tw, 4.3 * u)
            if on:
                w.box(p, tr, 0.75 * u, qcol('#0ea5e9'), qcol('#e0f2fe'))
                p.fillRect(QRectF(tr.x() + 0.8 * u, tr.y() + 0.45 * u, tr.width() - 1.6 * u, 0.25 * u),
                           qcol('#bae6fd', 0.85))
                tcol = qcol('#082f49')
            else:
                w.box(p, tr, 0.75 * u, qcol('#262932'), qcol('#450a0a'))
                tcol = qcol('#e2e8f0')
            w.text(p, lbl, tr.x(), tr.y() + 0.1 * u, ('u', 1.38, 800 if on else 600),
                   tcol, tr.width(), 1, tr.height() / (1.38 * u))
            w.hit(tr, lambda i=idx: self.set_tab(i), name=f'pkjp:tab:{idx}')
        return hh

    def _draw_dmg_bezel(self, p, W, H, top_y, u):
        """Draws the lower Kanto Pokédex red chassis + authentic Game Boy DMG-01 grey screen bezel."""
        w = self.w
        # Crimson Pokédex lower shell
        p.fillRect(QRectF(0, top_y, W, H - top_y), qcol(self.SHELL_DARK))
        p.fillRect(QRectF(0, top_y, 1.35 * u, H - top_y), qcol('#991b1b'))
        p.fillRect(QRectF(W - 1.35 * u, top_y, 1.35 * u, H - top_y), qcol('#651212'))

        # Game Boy DMG-01 dark lens bezel inset inside the Pokédex body (leaving bottom Pokédex hardware deck strip)
        deck_h = 4.6 * u
        bz = QRectF(1.35 * u, top_y + 0.45 * u, W - 2.7 * u, H - top_y - deck_h - 1.15 * u)
        w.box(p, bz, 1.45 * u, qcol(self.BEZEL), qcol(self.SHELL_DEEP))

        # Classic DMG-01 top stripe: magenta & navy double rule + "DOT MATRIX WITH KANTO TRANSLATOR"
        sx0 = bz.x() + 2.0 * u
        sw = bz.width() - 4.0 * u
        sy = bz.y() + 0.75 * u
        lbl = '  DOT MATRIX WITH KANTO LIVE-TRANSLATOR  '
        lw = 27.5 * u
        lx = bz.x() + (bz.width() - lw) * 0.5
        p.fillRect(QRectF(sx0, sy + 0.32 * u, lx - sx0 - 0.6 * u, 0.18 * u), qcol('#be185d'))
        p.fillRect(QRectF(sx0, sy + 0.66 * u, lx - sx0 - 0.6 * u, 0.18 * u), qcol('#1d4ed8'))
        p.fillRect(QRectF(lx + lw + 0.6 * u, sy + 0.32 * u, sx0 + sw - (lx + lw + 0.6 * u), 0.18 * u), qcol('#be185d'))
        p.fillRect(QRectF(lx + lw + 0.6 * u, sy + 0.66 * u, sx0 + sw - (lx + lw + 0.6 * u), 0.18 * u), qcol('#1d4ed8'))
        w.text(p, lbl.strip(), lx, sy - 0.1 * u, ('u', 1.02, 700, 0.08), qcol('#cbd5e1'), lw, 1)

        # Left DMG "BATTERY" red LED indicator
        bat_x = bz.x() + 1.15 * u
        bat_y = bz.y() + 5.8 * u
        p.save()
        p.setPen(QPen(qcol('#111827'), 1.2))
        p.setBrush(QBrush(qcol('#ef4444')))
        p.drawEllipse(QPointF(bat_x, bat_y), 0.42 * u, 0.42 * u)
        p.restore()
        w.text(p, 'BAT', bz.x() + 0.35 * u, bat_y + 0.65 * u, ('u', 0.82, 700), qcol('#94a3b8'), 1.7 * u, 1)

        # Lower Kanto Pokédex Moulded Tactile Switch Bar (Save / Load / Fast-Forward / Romaji+ / Scan)
        by = bz.bottom() + 0.55 * u
        bh = 3.9 * u
        btns = (
            ('↻ SCAN', 'scan', '#0284c7', self._scan_once),
            ('ROMAJI +', 'romaji', '#15803d' if self._big_romaji else '#262932', self._toggle_romaji_size),
            ('SPEICHERN', 'save', '#262932', lambda: self._ra_cmd('save')),
            ('LADEN', 'load', '#262932', lambda: self._ra_cmd('load')),
            ('⏩ TEMPO', 'ff', '#262932', lambda: self._ra_cmd('fast_forward')),
        )
        bgap = 0.8 * u
        bx0 = 1.65 * u
        bw = (W - 3.3 * u - bgap * (len(btns) - 1)) / len(btns)
        for i, (blbl, bkey, bcol, bfn) in enumerate(btns):
            br = QRectF(bx0 + i * (bw + bgap), by, bw, bh)
            w.box(p, br, 0.7 * u, qcol(bcol), qcol(self.SHELL_DEEP))
            w.text(p, blbl, br.x(), br.y() + 0.1 * u, ('u', 1.26, 800), qcol('#f8fafc'), br.width(), 1, bh / (1.26 * u))
            w.hit(br, bfn, name=f'pkjp:hw:{bkey}')

        # Recessed inner screen well
        well = QRectF(bz.x() + 2.25 * u, bz.y() + 1.85 * u, bz.width() - 3.6 * u, bz.height() - 2.75 * u)
        w.box(p, well, 0.9 * u, qcol(self.BEZEL_DARK), qcol('#14161b'))
        return well

    def _draw_live_tab(self, p, y, x0, cw, u):
        w = self.w
        st = self._stand
        alt = bool(st.get('alt'))
        alpha = 0.78 if alt else 1.0
        zeilen = st.get('zeilen') or []
        wahl = st.get('wahl') or []
        deutsch = (st.get('deutsch') or '').strip()
        grammatik = st.get('grammatik') or []

        # 1. Authentic 1996 Gen-1 Pokémon RPG Dialog Window (Kana + Word-by-Word Romaji)
        kasten_zeilen = [z for z in zeilen if z.get('kasten')] or zeilen
        n_rows = max(1, min(4, len(kasten_zeilen)))
        box_h = max(12.2 * u, (3.4 + n_rows * 4.95) * u)
        dlg_r = QRectF(x0, y, cw, box_h)
        self._draw_gb_dialog_frame(p, dlg_r, u, alpha=alpha)

        if kasten_zeilen:
            ry = y + 1.65 * u
            for z in kasten_zeilen[:4]:
                paare = z.get('paare') or [[z.get('kana', ''), z.get('romaji', '')]]
                px = x0 + 2.1 * u
                max_x = x0 + cw - 2.3 * u
                rom_fs = 1.44 if self._big_romaji else 1.24
                for kana_w, rom_w in paare:
                    seg_w = max(len(kana_w) * 2.52 * u, len(rom_w) * (1.32 if self._big_romaji else 1.18) * u, 3.5 * u) + 1.15 * u
                    if px + seg_w > max_x and px > x0 + 2.6 * u:
                        break
                    w.text(p, kana_w, px, ry, ('u', 2.38, 800), qcol(self.GB_INK, alpha), seg_w)
                    w.text(p, rom_w, px, ry + 2.68 * u, ('m', rom_fs, 700), qcol('#991b1b', alpha), seg_w)
                    px += seg_w
                if z.get('de') and not deutsch:
                    w.text(p, z['de'], x0 + cw - 24 * u, ry + 0.55 * u, ('u', 1.4, 700), qcol('#3f4f3c', alpha), 21.8 * u, 2)
                ry += 4.8 * u
            if st.get('pfeil') and not alt:
                rom_t = get_pokemon_rom_tiles()
                if 'cur_down' in rom_t:
                    draw_pix(p, rom_t['cur_down'], QRectF(x0 + cw - 3.6 * u, y + box_h - 3.2 * u, 1.9 * u, 1.9 * u))
                else:
                    w.text(p, '▼', x0 + cw - 3.6 * u, y + box_h - 3.35 * u, ('u', 1.85, 800), qcol('#dc2626'), 2.2 * u, 1)
        else:
            self._draw_pokeball_glyph(p, x0 + 4.4 * u, y + box_h * 0.5, 1.65 * u, alpha=0.92)
            w.text(p, 'オーキド博士の ポケモン図鑑 · Bereit für Dialogfenster!',
                   x0 + 7.2 * u, y + 2.85 * u, ('u', 1.85, 800), qcol(self.GB_INK), cw - 9.2 * u)
            w.text(p, 'Sprich im Spiel eine Person an, lies ein Schild oder öffne das Kampfmenü — Kana, Romaji & Deutsch erscheinen sofort.',
                   x0 + 7.2 * u, y + 5.75 * u, ('u', 1.34, 600), qcol('#3b4938'), cw - 9.2 * u, lh=1.25, lines=2)
        y += box_h + 1.05 * u

        # 2. Gen-1 Battle / Selection Cursor Box (▶ たたかう / ポケモン / どうぐ / にげる)
        if wahl:
            flat = [e for row in wahl for e in row]
            cols = min(2, max(1, max(len(r) for r in wahl)))
            rows = (len(flat) + cols - 1) // cols
            mh = (2.4 + rows * 4.25) * u
            mr = QRectF(x0, y, cw, mh)
            self._draw_gb_dialog_frame(p, mr, u, alpha=1.0, paper='#eef3dc')
            bw = (cw - 3.6 * u - (cols - 1) * 1.0 * u) / cols
            for i, e in enumerate(flat):
                r, c = divmod(i, cols)
                ex = x0 + 1.8 * u + c * (bw + 1.0 * u)
                ey = y + 1.2 * u + r * 4.25 * u
                active_opt = e.get('an') == '▶'
                er = QRectF(ex, ey, bw, 3.65 * u)
                if active_opt:
                    w.box(p, er, 0.45 * u, qcol('#dce7be'), qcol(self.GB_INK))
                else:
                    w.box(p, er, 0.45 * u, qcol('#f7faec', 0.7), qcol('#94a37e'))
                rom_t = get_pokemon_rom_tiles()
                cur_im = rom_t.get('cur_solid' if active_opt else ('cur_hollow' if e.get('an') else ''))
                if cur_im is not None and not cur_im.isNull():
                    draw_pix(p, cur_im, QRectF(ex + 0.65 * u, ey + 0.95 * u, 1.65 * u, 1.65 * u))
                    lbl = f"{e.get('kana', '')}  ({e.get('romaji', '')})"
                    w.text(p, lbl, ex + 2.55 * u, ey + 0.45 * u, ('u', 1.5, 800 if active_opt else 700),
                           qcol(self.GB_INK), bw * 0.56)
                else:
                    prefix = '▶ ' if active_opt else ('▷ ' if e.get('an') else '   ')
                    lbl = f"{prefix}{e.get('kana', '')}  ({e.get('romaji', '')})"
                    w.text(p, lbl, ex + 0.75 * u, ey + 0.45 * u, ('u', 1.5, 800 if active_opt else 700),
                           qcol(self.GB_INK), bw * 0.62)
                if e.get('de'):
                    tag_r = QRectF(ex + bw * 0.60, ey + 0.55 * u, bw * 0.37, 2.55 * u)
                    w.box(p, tag_r, 0.4 * u, qcol('#991b1b' if active_opt else '#364135'), None)
                    w.text(p, e['de'], tag_r.x(), tag_r.y() + 0.1 * u, ('u', 1.28, 700),
                           qcol('#fffbeb'), tag_r.width(), 1, tag_r.height() / (1.28 * u))
            y += mh + 1.05 * u

        # 3. Kanto Pokédex Backlit Green Dot-Matrix LCD Readout (German Translation)
        dh = 8.2 * u
        dr = QRectF(x0, y, cw, dh)
        w.box(p, dr, 0.85 * u, qcol(self.LCD_BG, alpha), qcol('#22c55e', 0.55 * alpha))
        # Subtle horizontal LCD scanlines
        for sy_off in range(1, int(dh / (0.55 * u))):
            ly = y + sy_off * 0.55 * u
            p.fillRect(QRectF(x0 + 0.4 * u, ly, cw - 0.8 * u, 1.0), qcol('#07120b', 0.26))
        hdr_lbl = 'POKÉDEX-ÜBERSETZUNG · DEUTSCH' + ('  [LETZTES FENSTER]' if alt and deutsch else '')
        w.text(p, hdr_lbl, x0 + 1.45 * u, y + 0.75 * u, ('m', 1.12, 700, 0.05), qcol(self.LCD_GLOW, alpha), cw - 3.0 * u)
        if deutsch:
            fs = 1.62 if len(deutsch) > 95 else 1.98
            w.text(p, deutsch, x0 + 1.45 * u, y + 2.65 * u, ('u', fs, 700), qcol(self.LCD_INK, alpha),
                   cw - 2.9 * u, lh=1.25, lines=2)
        else:
            w.text(p, 'Noch kein abgeschlossener Satz — die deutsche Komplettübersetzung erscheint hier live.',
                   x0 + 1.45 * u, y + 2.75 * u, ('u', 1.42, 600), qcol('#86efac', 0.72), cw - 2.9 * u, lh=1.25, lines=2)
        y += dh + 1.05 * u

        # 4. Kanto Trainer-Tafeln (おとくな けいじばん) — Grammar & Particle Cards
        if grammatik:
            w.text(p, 'おとくな けいじばん · TRAINER-SCHULE: GRAMMATIK & PARTIKELN',
                   x0 + 0.25 * u, y, ('u', 1.18, 800, 0.05), qcol(self.ACCENT_GOLD), cw)
            y += 1.85 * u
            for idx, item in enumerate(grammatik[:6]):
                stelle = item[0] if len(item) > 0 else ''
                titel = item[1] if len(item) > 1 else ''
                erkl = item[2] if len(item) > 2 else ''
                rom_s = item[3] if len(item) > 3 else ''
                gh = 4.5 * u
                gr = QRectF(x0, y, cw, gh)
                w.box(p, gr, 0.7 * u, qcol('#1c2029'), qcol('#4b5563'))
                # Left crimson Kanto badge stripe
                badge_r = QRectF(x0 + 0.6 * u, y + 0.65 * u, cw * 0.36, gh - 1.3 * u)
                w.box(p, badge_r, 0.45 * u, qcol('#7f1d1d'), qcol('#f87171', 0.45))
                head = f'{titel}' + (f'  [{stelle} · {rom_s}]' if stelle and stelle != titel else '')
                w.text(p, head, badge_r.x() + 0.8 * u, badge_r.y() + 0.35 * u,
                       ('u', 1.38, 800), qcol('#fef08a'), badge_r.width() - 1.6 * u)
                w.text(p, erkl, x0 + cw * 0.385, y + 0.75 * u,
                       ('u', 1.38, 600), qcol('#f1f5f9'), cw * 0.60 - 1.2 * u)
                y += gh + 0.68 * u
        elif not kasten_zeilen and not wahl:
            # Standby Kanto Battle & Menu Quick-Reference inside the DMG screen well
            w.text(p, 'ポケモン図鑑 · SOFORT-SPICKZETTEL FÜR KAMPF & STARTMENÜ',
                   x0 + 0.25 * u, y + 0.2 * u, ('u', 1.18, 800, 0.05), qcol(self.ACCENT_GOLD), cw)
            y += 2.1 * u
            cols = 3
            gap = 0.8 * u
            bw = (cw - gap * (cols - 1)) / cols
            bh = 5.3 * u
            for i, (jp, ro, de) in enumerate(GLOSSAR[:6]):
                r, c = divmod(i, cols)
                bx = x0 + c * (bw + gap)
                by = y + r * (bh + 0.75 * u)
                br = QRectF(bx, by, bw, bh)
                self._draw_gb_dialog_frame(p, br, u, alpha=0.95, paper='#edf2db')
                w.text(p, f'▶ {jp}', bx + 1.1 * u, by + 0.7 * u, ('u', 1.48, 800), qcol(self.GB_INK), bw - 2.2 * u)
                w.text(p, f'{ro}  ·  {de}', bx + 1.1 * u, by + 2.85 * u, ('u', 1.18, 700), qcol('#991b1b'), bw - 2.2 * u)
            y += 2 * (bh + 0.75 * u)
        return y + 1.2 * u

    def _draw_history_tab(self, p, y, x0, cw, u):
        w = self.w
        verlauf = self._stand.get('verlauf') or []
        w.text(p, 'レポート · DIALOG-VERLAUF (LETZTE SÄTZE)', x0 + 0.2 * u, y,
               ('u', 1.24, 800, 0.05), qcol(self.ACCENT_GOLD), cw)
        y += 1.95 * u
        if verlauf:
            for e in verlauf[:8]:
                vh = 6.9 * u
                vr = QRectF(x0, y, cw, vh)
                self._draw_gb_dialog_frame(p, vr, u, alpha=0.96)
                w.text(p, e.get('kana', ''), x0 + 1.7 * u, y + 0.75 * u, ('u', 1.52, 800), qcol(self.GB_INK), cw - 3.4 * u)
                w.text(p, e.get('romaji', ''), x0 + 1.7 * u, y + 2.65 * u, ('m', 1.22, 700), qcol('#991b1b'), cw - 3.4 * u)
                w.text(p, e.get('deutsch', ''), x0 + 1.7 * u, y + 4.35 * u, ('u', 1.42, 700), qcol('#1e3a29'), cw - 3.4 * u)
                y += vh + 0.8 * u
        else:
            vr = QRectF(x0, y, cw, 5.2 * u)
            self._draw_gb_dialog_frame(p, vr, u, alpha=0.95)
            w.text(p, 'Noch keine abgeschlossenen Dialogfenster im Protokoll.', x0 + 1.8 * u, y + 1.65 * u,
                   ('u', 1.45, 700), qcol('#3f4f3c'), cw - 3.6 * u)
            y += 6.1 * u

        y += 0.6 * u
        w.text(p, 'ポケモン図鑑 · KANTO-KAMPF- & MENÜ-LEXIKON (No.01 – No.12)', x0 + 0.2 * u, y,
               ('u', 1.24, 800, 0.05), qcol('#86efac'), cw)
        y += 1.95 * u
        cols = 2
        gap = 0.85 * u
        bw = (cw - gap) / 2
        bh = 4.9 * u
        for i, (jp, ro, de) in enumerate(GLOSSAR):
            r, c = divmod(i, cols)
            bx = x0 + c * (bw + gap)
            by = y + r * (bh + 0.7 * u)
            br = QRectF(bx, by, bw, bh)
            w.box(p, br, 0.7 * u, qcol('#17221b'), qcol('#2e4c38'))
            num_r = QRectF(bx + 0.65 * u, by + 0.65 * u, 4.1 * u, 1.85 * u)
            w.box(p, num_r, 0.35 * u, qcol('#991b1b'), None)
            w.text(p, f'No.{i + 1:02d}', num_r.x(), num_r.y() + 0.1 * u, ('m', 1.0, 700), qcol('#fef2f2'), num_r.width(), 1)
            w.text(p, f'{jp}  ({ro})', bx + 5.2 * u, by + 0.55 * u, ('u', 1.38, 800), qcol('#fef08a'), bw - 5.9 * u)
            w.text(p, de, bx + 1.0 * u, by + 2.68 * u, ('u', 1.35, 600), qcol('#dcfce7'), bw - 2.0 * u)
        rows = (len(GLOSSAR) + cols - 1) // cols
        return y + rows * (bh + 0.7 * u) + 1.5 * u

    def paint(self, p):
        w = self.w
        W, H, u = w.width(), w.height(), w.u
        p.fillRect(QRectF(0, 0, W, H), qcol(self.SHELL_DEEP))
        top_y = self._draw_header(p, W, u)
        if self.is_tools_tab():
            self.paint_tools_embedded(p, top_y, '#1a0b0d')
            return True

        well = self._draw_dmg_bezel(p, W, H, top_y, u)
        x0 = well.x() + 1.15 * u
        cw = well.width() - 2.3 * u
        area = QRectF(well.x(), well.y() + 0.35 * u, well.width(), well.height() - 0.7 * u)
        if self.tab == 0:
            w.scroller(p, 'pkjp_live', area, lambda sy: self._draw_live_tab(p, sy + 0.55 * u, x0, cw, u))
        else:
            w.scroller(p, 'pkjp_hist', area, lambda sy: self._draw_history_tab(p, sy + 0.55 * u, x0, cw, u))
        return True


def Deck(w):
    return PokemonJpDeck(w)
