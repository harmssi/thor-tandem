"""Toravo Tandem 2.0 Bottom-Screen Companion Views (`0 MB` idle overhead):
- `HudMirrorView`: Megingiard-style live 2x-6x HUD / Minimap magnifier with preset selector, custom drag-box framing on top-screen preview, and optional 1:1 touch-click passthrough to the top screen.
- `InteractiveMapView`: Wii-U-GamePad-style zoomable/pannable tactical pin map with 4 pin categories, tap-to-check completion %, and custom map picker.
- `paint_timemachine`: Visual Savegame Time-Machine sub-view inside the `Stände` tab with gameplay moment thumbnails, 1-tap snapshot & safe time-travel restore.
"""
import time
from urllib.parse import quote
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen


def _ago_short(ts):
    if not ts:
        return 'nie'
    d = max(0, int(time.time() - ts))
    if d < 60:
        return 'gerade eben'
    if d < 3600:
        return f'vor {d // 60} Min.'
    if d < 86400:
        return f'vor {d // 3600} Std.'
    return time.strftime('%d.%m. %H:%M', time.localtime(ts))


class HudMirrorView:
    """Live HUD / Minimap magnifier on the bottom OLED with optional touch passthrough."""

    def __init__(self, deck):
        self.d = deck
        self.cfg = {'preset': 'minimap_tr', 'passthrough': False, 'fps': 4,
                    'regions': [{'name': 'Minimap (Oben rechts)', 'x': 0.76, 'y': 0.03, 'w': 0.22, 'h': 0.34, 'zoom': 2.5}],
                    'presets': []}
        self.loaded = False
        self.editing = False
        self.frame_img = None
        self.busy = False
        self.drag_box = None
        self.preview_rect = QRectF()
        self.view_rects = []  # [(QRectF, region_dict, idx)]
        self.timer = QTimer(deck.w)
        self.timer.timeout.connect(self._tick)

    def activate(self):
        if not self.loaded:
            self.loaded = True
            self.d._bg_get(f'api/hud_mirror?id={quote(self.d.gid)}', self._on_cfg)
        self._tick()
        fps = max(1, min(8, int(self.cfg.get('fps') or 4)))
        self.timer.start(int(1000 / fps))

    def deactivate(self):
        self.timer.stop()

    def close(self):
        self.timer.stop()
        self.frame_img = None

    def _on_cfg(self, r):
        if isinstance(r, dict) and 'regions' in r:
            self.cfg = r
            if self.timer.isActive():
                fps = max(1, min(8, int(self.cfg.get('fps') or 4)))
                self.timer.start(int(1000 / fps))
            self.d.w.update()

    def _save(self, body):
        payload = {'id': self.d.gid, **body}
        self.d._bg_post('api/hud_mirror', payload, self._on_cfg)

    def _tick(self):
        if self.busy:
            return
        self.busy = True

        def _got(raw):
            self.busy = False
            if raw:
                img = QImage()
                if img.loadFromData(raw):
                    self.frame_img = img
                    self.d.w.update()

        self.d._bg_get('api/hud_frame', _got, raw=True)

    def paint(self, p, y):
        ui = self.d._ui()
        w, u = self.d.w, self.d.w.u
        x0, cw = 2.6 * u, w.width() - 5.2 * u
        bot = self.d._quit_footer(p)

        # Top toolbar: Presets, Frame-Editor toggle, Touch-Passthrough toggle, Dual-Split toggle
        presets = self.cfg.get('presets') or [
            {'id': 'minimap_tr', 'name': 'Minimap OR'},
            {'id': 'minimap_bl', 'name': 'Minimap UL'},
            {'id': 'quest_r', 'name': 'Questlog'},
            {'id': 'hud_top', 'name': 'HUD Oben'},
        ]
        bx = x0
        for pr in presets[:4]:
            short = pr['name'].split(' (')[0]
            bw = w.width_of(short, ('u', 1.55, 600)) + 2.2 * u
            br = QRectF(bx, y, bw, 4.4 * u)
            on = (not self.editing and self.cfg.get('preset') == pr['id'])
            w.capsule(p, br, ui.faded(ui.FOCUS, .22) if on else ui.PANEL, ui.FOCUS if on else ui.LINE)
            w.text(p, short, br.x(), br.y(), ('u', 1.55, 700 if on else 600),
                   ui.FOCUS if on else ui.TEXT, bw, 1, 4.4 / 1.55)
            w.hit(br, lambda pid=pr['id']: (setattr(self, 'editing', False), self._save({'preset': pid, 'apply_preset': True})),
                  name='hud_pr:' + pr['id'])
            bx += bw + 0.7 * u

        # Right side controls: Rahmen ziehen + Touch-Durchreichung
        pt_on = bool(self.cfg.get('passthrough'))
        pt_lbl = '👆 Klick: An' if pt_on else '👆 Klick: Aus'
        pt_w = w.width_of(pt_lbl, ('u', 1.55, 600)) + 2.2 * u
        pt_r = QRectF(x0 + cw - pt_w, y, pt_w, 4.4 * u)
        w.capsule(p, pt_r, ui.faded(ui.LIVE, .22) if pt_on else ui.PANEL, ui.LIVE if pt_on else ui.LINE)
        w.text(p, pt_lbl, pt_r.x(), pt_r.y(), ('u', 1.55, 700 if pt_on else 600),
               ui.LIVE if pt_on else ui.MUTED, pt_w, 1, 4.4 / 1.55)
        w.hit(pt_r, lambda: self._save({'passthrough': not pt_on}), name='hud_passthrough')

        ed_lbl = '✓ Fertig' if self.editing else '📐 Rahmen ziehen'
        ed_w = w.width_of(ed_lbl, ('u', 1.55, 600)) + 2.2 * u
        ed_r = QRectF(pt_r.x() - ed_w - 0.7 * u, y, ed_w, 4.4 * u)
        w.capsule(p, ed_r, ui.FOCUS if self.editing else ui.RAISED, None if self.editing else ui.LINE)
        w.text(p, ed_lbl, ed_r.x(), ed_r.y(), ('u', 1.55, 700 if self.editing else 600),
               ui.INK if self.editing else ui.TEXT, ed_w, 1, 4.4 / 1.55)
        w.hit(ed_r, lambda: (setattr(self, 'editing', not self.editing), w.update()), name='hud_edit')

        y += 5.4 * u
        avail_h = max(16 * u, bot - y)
        self.view_rects = []

        if self.editing:
            # Draw full top-screen preview so finger drag frames the exact HUD / minimap region
            box_r = QRectF(x0, y, cw, avail_h)
            self.preview_rect = box_r
            w.box(p, box_r, 1.6 * u, QColor('#07090f'), ui.FOCUS)
            if self.frame_img and not self.frame_img.isNull():
                clip = QPainterPath()
                clip.addRoundedRect(box_r, 1.6 * u, 1.6 * u)
                p.save()
                p.setClipPath(clip)
                p.drawImage(box_r, self.frame_img)
                p.restore()
            else:
                w.text(p, 'Vorschau des oberen Bildschirms – ziehe mit dem Finger einen Rahmen um Minimap oder HUD.',
                       box_r.x() + 2 * u, box_r.center().y() - 2 * u, ('u', 1.8, 500), ui.MUTED, box_r.width() - 4 * u, 1)
            regs = self.cfg.get('regions') or []
            for reg in regs:
                rr = QRectF(box_r.x() + reg['x'] * box_r.width(), box_r.y() + reg['y'] * box_r.height(),
                            reg['w'] * box_r.width(), reg['h'] * box_r.height())
                p.setPen(QPen(ui.FOCUS, max(2.0, 0.28 * u)))
                p.setBrush(ui.faded(ui.FOCUS, 0.16))
                p.drawRoundedRect(rr, 0.8 * u, 0.8 * u)
            if self.drag_box:
                x1, y1, x2, y2 = self.drag_box
                dr = QRectF(min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1))
                p.setPen(QPen(ui.LIVE, max(2.0, 0.30 * u), Qt.PenStyle.DashLine))
                p.setBrush(ui.faded(ui.LIVE, 0.18))
                p.drawRect(dr)
            return

        self.preview_rect = QRectF()
        regions = (self.cfg.get('regions') or [dict(presets[0])])[:2]
        gap = 1.2 * u
        vw = (cw - (gap if len(regions) > 1 else 0)) / len(regions)
        for idx, reg in enumerate(regions):
            vr = QRectF(x0 + idx * (vw + gap), y, vw, avail_h)
            self.view_rects.append((vr, reg, idx))
            w.box(p, vr, 1.8 * u, QColor('#06080e'), ui.faded(ui.FOCUS, 0.42))
            if self.frame_img and not self.frame_img.isNull():
                iw, ih = self.frame_img.width(), self.frame_img.height()
                sx = int(reg['x'] * iw)
                sy = int(reg['y'] * ih)
                sw = max(16, int(reg['w'] * iw))
                sh = max(16, int(reg['h'] * ih))
                crop = self.frame_img.copy(sx, sy, min(sw, iw - sx), min(sh, ih - sy))
                clip = QPainterPath()
                clip.addRoundedRect(vr.adjusted(1, 1, -1, -1), 1.7 * u, 1.7 * u)
                p.save()
                p.setClipPath(clip)
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
                p.drawImage(vr, crop)
                p.restore()
            else:
                w.text(p, '🔍 Live-HUD-Lupe bereit\nStarte oder fokussiere oben dein Spiel – der gewählte Ausschnitt erscheint hier live vergrößert.',
                       vr.x() + 3 * u, vr.center().y() - 3.5 * u, ('u', 1.85, 500), ui.MUTED, vr.width() - 6 * u, 1)

            # Overlay badge + +/- zoom pills
            lbl = f'{reg.get("name", "HUD")} · {reg.get("zoom", 2.5):g}×'
            lw = w.width_of(lbl, ('u', 1.45, 700)) + 2.2 * u
            badge = QRectF(vr.x() + 1.1 * u, vr.y() + 1.1 * u, lw, 3.6 * u)
            w.capsule(p, badge, ui.rgba(8, 10, 16, 0.80), ui.rgba(255, 255, 255, 0.16))
            w.text(p, lbl, badge.x(), badge.y(), ('u', 1.45, 700), ui.FOCUS, lw, 1, 3.6 / 1.45)

        if len(regions) == 1:
            add_r = QRectF(x0 + cw - 15.5 * u, y + 1.1 * u, 14.4 * u, 3.6 * u)
            w.capsule(p, add_r, ui.rgba(8, 10, 16, 0.82), ui.LINE)
            w.text(p, '+ 2. Fenster', add_r.x(), add_r.y(), ('u', 1.45, 600), ui.TEXT, add_r.width(), 1, 3.6 / 1.45)
            w.hit(add_r, lambda: self._save({'add_region': {'name': 'HUD 2', 'x': 0.02, 'y': 0.02, 'w': 0.32, 'h': 0.22, 'zoom': 2.2}}),
                  name='hud_split2')
        else:
            one_r = QRectF(x0 + cw - 14.5 * u, y + 1.1 * u, 13.4 * u, 3.6 * u)
            w.capsule(p, one_r, ui.rgba(8, 10, 16, 0.82), ui.LINE)
            w.text(p, '1 Fenster', one_r.x(), one_r.y(), ('u', 1.45, 600), ui.TEXT, one_r.width(), 1, 3.6 / 1.45)
            w.hit(one_r, lambda: self._save({'only_single': True}), name='hud_split1')

    def press(self, pos):
        if pos is None:
            return self.release(getattr(self, '_last_pos', QPointF()))
        self._last_pos = pos
        if self.editing and self.preview_rect.contains(pos):
            self.drag_box = [pos.x(), pos.y(), pos.x(), pos.y()]
            return True
        if not self.editing and self.cfg.get('passthrough'):
            for vr, reg, _ in self.view_rects:
                if vr.contains(pos) and pos.y() > vr.y() + 5.0 * self.d.w.u:
                    rx = (pos.x() - vr.x()) / max(1.0, vr.width())
                    ry = (pos.y() - vr.y()) / max(1.0, vr.height())
                    tx = max(0.0, min(1.0, reg['x'] + rx * reg['w']))
                    ty = max(0.0, min(1.0, reg['y'] + ry * reg['h']))
                    self.d.w.haptic()
                    self.d._bg_post('api/hud_tap', {'x': round(tx, 4), 'y': round(ty, 4)})
                    return True
        return False

    def move(self, pos):
        self._last_pos = pos
        if self.drag_box is not None and not self.preview_rect.isEmpty():
            self.drag_box[2] = max(self.preview_rect.left(), min(self.preview_rect.right(), pos.x()))
            self.drag_box[3] = max(self.preview_rect.top(), min(self.preview_rect.bottom(), pos.y()))
            self.d.w.update()
            return True
        return False

    def release(self, pos):
        if self.drag_box is not None:
            x1, y1, x2, y2 = self.drag_box
            self.drag_box = None
            pr = self.preview_rect
            if pr.width() > 10 and pr.height() > 10 and abs(x2 - x1) > 18 and abs(y2 - y1) > 18:
                nx = (min(x1, x2) - pr.x()) / pr.width()
                ny = (min(y1, y2) - pr.y()) / pr.height()
                nw = abs(x2 - x1) / pr.width()
                nh = abs(y2 - y1) / pr.height()
                self.editing = False
                self._save({'regions': [{'name': 'Eigener Bereich', 'x': nx, 'y': ny, 'w': nw, 'h': nh, 'zoom': 2.5}]})
            self.d.w.update()
            return True
        return False


class InteractiveMapView:
    """Interactive Wii-U-style pin map & completion tracker on the bottom OLED."""

    def __init__(self, deck):
        self.d = deck
        self.state = {'map_path': '', 'maps': [], 'pins': [], 'total': 0, 'done': 0, 'pct': 0,
                      'categories': [{'id': 'poi', 'label': '📍 Ort', 'color': '#38bdf8'},
                                     {'id': 'shrine', 'label': '⛩️ Ziel', 'color': '#30d158'},
                                     {'id': 'boss', 'label': '💀 Boss', 'color': '#ff453a'},
                                     {'id': 'item', 'label': '💎 Item', 'color': '#ffd60a'}]}
        self.loaded = False
        self.cat = 'shrine'
        self.add_mode = False
        self.zoom = 1.0
        self.pan = QPointF(0.0, 0.0)
        self.pan_last = None
        self.pan_moved = 0.0
        self.map_img = None
        self.map_img_path = ''
        self.map_rect = QRectF()
        self.pin_hits = []  # [(QRectF, pin_dict)]

    def activate(self):
        if not self.loaded:
            self.loaded = True
            self.refresh()

    def refresh(self):
        self.d._bg_get(f'api/map_pins?id={quote(self.d.gid)}', self._on_state)

    def _on_state(self, r):
        if isinstance(r, dict) and 'pins' in r:
            self.state = r
            mp = r.get('map_path') or ''
            if mp != self.map_img_path:
                self.map_img_path = mp
                self.map_img = QImage(mp) if mp else None
            self.d.w.update()

    def _mutate(self, action, extra=None):
        body = {'id': self.d.gid, 'action': action, **(extra or {})}
        self.d._bg_post('api/map_pins', body, self._on_state)

    def paint(self, p, y):
        ui = self.d._ui()
        w, u = self.d.w, self.d.w.u
        x0, cw = 2.6 * u, w.width() - 5.2 * u
        bot = self.d._quit_footer(p)

        # Toolbar: + Pin setzen | Categories | Zoom | Progress badge
        add_lbl = '📍 Karte tippen…' if self.add_mode else '+ Pin setzen'
        aw = w.width_of(add_lbl, ('u', 1.6, 700)) + 2.4 * u
        ar = QRectF(x0, y, aw, 4.4 * u)
        w.capsule(p, ar, ui.FOCUS if self.add_mode else ui.RAISED, None if self.add_mode else ui.FOCUS)
        w.text(p, add_lbl, ar.x(), ar.y(), ('u', 1.6, 700), ui.INK if self.add_mode else ui.FOCUS, aw, 1, 4.4 / 1.6)
        w.hit(ar, lambda: (setattr(self, 'add_mode', not self.add_mode), w.update()), name='map_add_toggle')

        bx = ar.right() + 0.8 * u
        for c in (self.state.get('categories') or []):
            short = c['label'].split(' / ')[0]
            bw = w.width_of(short, ('u', 1.5, 600)) + 2.0 * u
            br = QRectF(bx, y, bw, 4.4 * u)
            sel = (self.cat == c['id'])
            col = QColor(c['color'])
            w.capsule(p, br, ui.faded(col, 0.24) if sel else ui.PANEL, col if sel else ui.LINE)
            w.text(p, short, br.x(), br.y(), ('u', 1.5, 700 if sel else 600),
                   col if sel else ui.TEXT, bw, 1, 4.4 / 1.5)
            w.hit(br, lambda cid=c['id']: (setattr(self, 'cat', cid), setattr(self, 'add_mode', True), w.update()),
                  name='map_cat:' + c['id'])
            bx += bw + 0.6 * u

        # Right side: Zoom - / 1:1 / + and Completion %
        rx = x0 + cw
        for zlbl, zfn in (('+', lambda: setattr(self, 'zoom', min(4.0, round(self.zoom * 1.35, 2)))),
                          ('1:1', lambda: (setattr(self, 'zoom', 1.0), setattr(self, 'pan', QPointF(0.0, 0.0)))),
                          ('−', lambda: setattr(self, 'zoom', max(1.0, round(self.zoom / 1.35, 2))))):
            zw = 4.6 * u if zlbl != '1:1' else 5.8 * u
            rx -= zw
            zr = QRectF(rx, y, zw, 4.4 * u)
            w.capsule(p, zr, ui.PANEL, ui.LINE)
            w.text(p, zlbl, zr.x(), zr.y(), ('u', 1.6, 700), ui.TEXT, zw, 1, 4.4 / 1.6)
            w.hit(zr, lambda zfn=zfn: (zfn(), w.update()), name='map_z:' + zlbl)
            rx -= 0.55 * u

        tot, dn, pct = self.state.get('total', 0), self.state.get('done', 0), self.state.get('pct', 0)
        if tot:
            plbl = f'✓ {dn}/{tot} ({pct} %)'
            pw = w.width_of(plbl, ('u', 1.5, 700)) + 2.0 * u
            rx -= pw
            if rx > bx:
                pr_r = QRectF(rx, y, pw, 4.4 * u)
                w.capsule(p, pr_r, ui.faded(ui.LIVE, 0.18), ui.faded(ui.LIVE, 0.5))
                w.text(p, plbl, pr_r.x(), pr_r.y(), ('u', 1.5, 700), ui.LIVE, pw, 1, 4.4 / 1.5)

        y += 5.4 * u
        mrect = QRectF(x0, y, cw, max(16 * u, bot - y))
        self.map_rect = mrect
        self.pin_hits = []
        w.box(p, mrect, 1.8 * u, QColor('#09101a'), ui.LINE)

        clip = QPainterPath()
        clip.addRoundedRect(mrect, 1.8 * u, 1.8 * u)
        p.save()
        p.setClipPath(clip)

        # Transformed world rect
        ww, wh = mrect.width() * self.zoom, mrect.height() * self.zoom
        max_px = max(0.0, (ww - mrect.width()) / 2)
        max_py = max(0.0, (wh - mrect.height()) / 2)
        px = max(-max_px, min(max_px, self.pan.x()))
        py = max(-max_py, min(max_py, self.pan.y()))
        self.pan = QPointF(px, py)
        world = QRectF(mrect.center().x() - ww / 2 + px, mrect.center().y() - wh / 2 + py, ww, wh)

        if self.map_img and not self.map_img.isNull():
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            p.drawImage(world, self.map_img)
        else:
            # Tactical cartographic radar grid when no custom image is placed in ROMs/<sys>/maps yet
            p.setPen(QPen(QColor(56, 189, 248, 26), max(1.0, 0.12 * u)))
            cols_g, rows_g = 12, 8
            for ci in range(1, cols_g):
                gx = world.x() + world.width() * ci / cols_g
                p.drawLine(QPointF(gx, world.top()), QPointF(gx, world.bottom()))
            for ri in range(1, rows_g):
                gy = world.y() + world.height() * ri / rows_g
                p.drawLine(QPointF(world.left(), gy), QPointF(world.right(), gy))
            p.setPen(QPen(QColor(56, 189, 248, 52), max(1.2, 0.18 * u)))
            p.drawLine(QPointF(world.center().x(), world.top()), QPointF(world.center().x(), world.bottom()))
            p.drawLine(QPointF(world.left(), world.center().y()), QPointF(world.right(), world.center().y()))
            if not self.state.get('pins'):
                w.text(p, '🗺️ Taktische Entdecker-Karte · Tippe oben auf „+ Pin setzen“, um Schreine, Bosse & Fundorte zu markieren\n(Eigene Kartenbilder in ~/Pictures/Maps oder ROMs/<System>/maps werden automatisch geladen)',
                       mrect.x() + 3 * u, mrect.bottom() - 5.2 * u, ('u', 1.5, 500), ui.MUTED, mrect.width() - 6 * u, 1)

        cat_colors = {c['id']: QColor(c['color']) for c in (self.state.get('categories') or [])}
        for pin in (self.state.get('pins') or []):
            cx = world.x() + float(pin.get('x', 0.5)) * world.width()
            cy = world.y() + float(pin.get('y', 0.5)) * world.height()
            done_p = bool(pin.get('done'))
            col = QColor('#64748b') if done_p else cat_colors.get(pin.get('cat'), ui.FOCUS)
            rad = 1.65 * u
            pr_hit = QRectF(cx - 2.3 * u, cy - 2.3 * u, 4.6 * u, 4.6 * u)
            self.pin_hits.append((pr_hit, pin))
            p.setPen(QPen(QColor('#ffffff') if not done_p else QColor('#94a3b8'), max(1.5, 0.22 * u)))
            p.setBrush(ui.faded(col, 0.45 if done_p else 0.92))
            p.drawEllipse(QPointF(cx, cy), rad, rad)
            mark = '✓' if done_p else '●'
            w.text(p, mark, cx - rad, cy - rad, ('u', 1.4, 700), QColor('#ffffff'), 2 * rad, 1, (2 * rad) / (1.4 * u))
            lbl = pin.get('label') or ''
            if lbl:
                lw = w.width_of(lbl, ('u', 1.35, 600)) + 1.4 * u
                lr = QRectF(cx - lw / 2, cy + rad + 0.3 * u, lw, 2.3 * u)
                w.capsule(p, lr, ui.rgba(6, 9, 15, 0.80))
                w.text(p, lbl, lr.x(), lr.y(), ('u', 1.35, 600), ui.MUTED if done_p else ui.TEXT, lw, 1, 2.3 / 1.35)
        p.restore()

        if dn > 0:
            clr_lbl = 'Erledigte ausblenden'
            cw_b = w.width_of(clr_lbl, ('u', 1.45, 600)) + 2.2 * u
            clr_r = QRectF(mrect.right() - cw_b - 1.1 * u, mrect.top() + 1.1 * u, cw_b, 3.5 * u)
            w.capsule(p, clr_r, ui.rgba(8, 10, 16, 0.82), ui.LINE)
            w.text(p, clr_lbl, clr_r.x(), clr_r.y(), ('u', 1.45, 600), ui.MUTED, cw_b, 1, 3.5 / 1.45)
            w.hit(clr_r, lambda: self._mutate('clear_done'), name='map_clear_done')

    def press(self, pos):
        if pos is None:
            return self.release(getattr(self, '_last_pos', QPointF()))
        self._last_pos = pos
        if not self.map_rect.contains(pos):
            return False
        self.pan_last = pos
        self.pan_moved = 0.0
        return True

    def move(self, pos):
        self._last_pos = pos
        if self.pan_last is None:
            return False
        dx, dy = pos.x() - self.pan_last.x(), pos.y() - self.pan_last.y()
        self.pan_moved += abs(dx) + abs(dy)
        self.pan_last = pos
        if self.zoom > 1.01 and self.pan_moved > 6:
            self.pan = QPointF(self.pan.x() + dx, self.pan.y() + dy)
            self.d.w.update()
            return True
        return False

    def release(self, pos):
        if self.pan_last is None:
            return False
        moved = self.pan_moved
        self.pan_last = None
        if moved > 14 or not self.map_rect.contains(pos):
            return False
        # Check if an existing pin was tapped -> toggle done!
        for hr, pin in reversed(self.pin_hits):
            if hr.contains(pos):
                self.d.w.haptic()
                self._mutate('toggle', {'pin_id': pin['id']})
                return True
        if self.add_mode:
            ww, wh = self.map_rect.width() * self.zoom, self.map_rect.height() * self.zoom
            wx0 = self.map_rect.center().x() - ww / 2 + self.pan.x()
            wy0 = self.map_rect.center().y() - wh / 2 + self.pan.y()
            nx = (pos.x() - wx0) / max(1.0, ww)
            ny = (pos.y() - wy0) / max(1.0, wh)
            self.add_mode = False
            self.d.w.haptic()
            self._mutate('add', {'x': nx, 'y': ny, 'cat': self.cat})
            return True
        return False


def paint_timemachine(deck, p, y, bot):
    """Render the Visual Savegame Time-Machine inside the `Stände` tab."""
    ui = deck._ui()
    w, u = deck.w, deck.w.u
    x0, cw = 2.6 * u, w.width() - 5.2 * u

    # Action header: 📸 Zeitkapsel jetzt anlegen
    cap_lbl = '📸 Jetzt Zeitkapsel sichern'
    cap_w = w.width_of(cap_lbl, ('u', 1.7, 700)) + 2.8 * u
    cap_r = QRectF(x0 + cw - cap_w, y - 5.6 * u, cap_w, 4.4 * u)
    w.capsule(p, cap_r, ui.FOCUS)
    w.text(p, cap_lbl, cap_r.x(), cap_r.y(), ('u', 1.7, 700), ui.INK, cap_w, 1, 4.4 / 1.7)

    def _do_cap():
        w.haptic()
        deck._bg_post('api/timemachine', {'id': deck.gid, 'action': 'capture', 'force': True},
                      lambda r: (setattr(deck, 'tm_snaps', (r or {}).get('snapshots') or getattr(deck, 'tm_snaps', [])),
                                 w.toast((r or {}).get('error') or (r or {}).get('text', 'Gesichert.')),
                                 w.update()))

    w.hit(cap_r, _do_cap, name='tm_capture')

    snaps = getattr(deck, 'tm_snaps', None)
    if snaps is None:
        deck.tm_snaps = []
        deck._bg_get(f'api/timemachine?id={quote(deck.gid)}',
                     lambda r: (setattr(deck, 'tm_snaps', (r or {}).get('snapshots') or []), w.update()))
        snaps = []

    area = QRectF(x0, y, cw, max(12 * u, bot - y))
    if not snaps:
        w.box(p, area, 1.8 * u, ui.PANEL, ui.LINE)
        w.text(p, '⏳ Noch keine Zeitkapseln für dieses Spiel.\nTandem sichert beim Beenden geänderte Spielstände samt Screenshot automatisch – oder tippe oben rechts auf „📸 Jetzt Zeitkapsel sichern“.',
               area.x() + 3 * u, area.center().y() - 3.5 * u, ('u', 1.8, 500), ui.MUTED, area.width() - 6 * u, 1)
        return

    card_h, gap = 12.6 * u, 1.2 * u

    def _draw_list(top):
        cy = top
        for idx, sn in enumerate(snaps):
            r = QRectF(x0, cy, cw, card_h)
            if r.bottom() >= area.top() and r.top() <= area.bottom():
                w.box(p, r, 1.6 * u, ui.PANEL, ui.faded(ui.FOCUS, 0.45) if idx == 0 else ui.LINE)
                tr = QRectF(x0 + 1.0 * u, cy + 1.0 * u, 17.5 * u, card_h - 2.0 * u)
                if sn.get('has_thumb'):
                    turl = f'/api/timemachine_thumb?id={quote(deck.gid)}&snap={quote(sn["id"])}'
                    img = w.images.get(turl, int(tr.width()), int(tr.height()))
                else:
                    img = None
                if img:
                    clip = QPainterPath()
                    clip.addRoundedRect(tr, 1.0 * u, 1.0 * u)
                    p.save(); p.setClipPath(clip); p.drawImage(tr.topLeft(), img); p.restore()
                else:
                    w.box(p, tr, 1.0 * u, ui.INK, ui.LINE)
                    w.text(p, '⏳ STAND', tr.x(), tr.y(), ('u', 1.45, 700), ui.MUTED, tr.width(), 1, tr.height() / 1.45)

                tx = tr.right() + 1.6 * u
                btn_w = 18.5 * u
                tw_txt = r.right() - tx - btn_w - 2.4 * u
                ts_lbl = time.strftime('%d.%m.%Y · %H:%M:%S', time.localtime(sn['at']))
                w.text(p, ts_lbl + ('  (Aktuellster)' if idx == 0 else ''), tx, cy + 1.6 * u,
                       ('u', 1.9, 700), ui.TEXT, tw_txt)
                w.text(p, f'{sn.get("label", "Zeitkapsel")}  ·  {_ago_short(sn["at"])}  ·  {sn.get("size_kb", 0):g} KB',
                       tx, cy + 5.0 * u, ('u', 1.6, 500), ui.LIVE if idx == 0 else ui.MUTED, tw_txt)

                br = QRectF(r.right() - btn_w - 1.2 * u, cy + (card_h - 4.8 * u) / 2, btn_w, 4.8 * u)
                w.capsule(p, br, ui.RAISED, ui.faded(ui.FOCUS, 0.55))
                w.text(p, '↺ Zeitreise hierhin', br.x(), br.y(), ('u', 1.6, 700), ui.FOCUS, btn_w, 1, 4.8 / 1.6)

                def _restore(sid=sn['id']):
                    w.haptic()
                    deck._bg_post('api/timemachine', {'id': deck.gid, 'action': 'restore', 'snap_id': sid},
                                  lambda res: (setattr(deck, 'tm_snaps', (res or {}).get('snapshots') or deck.tm_snaps),
                                               w.toast((res or {}).get('error') or (res or {}).get('text', '')),
                                               w.update()))

                w.hit(br, _restore, name=f'tm_restore:{sn["id"]}')
            cy += card_h + gap
        return cy

    w.scroller(p, 'utm_list', area, _draw_list)
