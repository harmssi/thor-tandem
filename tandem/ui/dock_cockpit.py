"""📺 Schreibtisch-Dock-Cockpit (`dock_cockpit.py`):
Turns the AYN Thor's bottom 3.92" OLED into a dedicated desk command console whenever an external monitor (`DP-1`)
is connected (or toggled manually from Quick Menu):
- Large desk clock & active game status
- Live CPU GHz · GPU MHz · Temp °C · Battery / Wattage gauges
- 1-Tap Monitor Resolution Selector (`1080p · 60 Hz Sicher`, `1080p · 120 Hz`, `1440p`, `4K`)
- 1-Tap Audio Output Switcher (`📺 Monitor / TV`, `🔊 Thor-Lautsprecher`, `🎧 Kopfhörer / AirPods`) + Volume slider
- `🌑 Unten schwarz (0 W)` OLED sleep button & `⊞ Normale Ansicht` toggle
"""
import time


def draw_dock_cockpit(win, p):
    ui = win._ui_self() if hasattr(win, '_ui_self') else __import__('tandem_ui')
    u, W, H = win.u, win.width(), win.height()
    QRectF, QPointF = ui.QRectF, ui.QPointF
    TEXT, MUTED, FOCUS, LIVE, WARN, PANEL, RAISED, LINE, INK = (
        ui.TEXT, ui.MUTED, ui.FOCUS, ui.LIVE, ui.WARN, ui.PANEL, ui.RAISED, ui.LINE, ui.INK
    )

    now = time.time()
    if now - getattr(win, '_dc_poll_at', 0) > 4.0:
        win._dc_poll_at = now
        win.call('api/dock_cockpit', then=lambda r: r and (setattr(win, 'DOCK_CP', r), win.update()))
        win.call('api/thor', then=lambda t: t and setattr(win, 'THOR', t))
    ui.QTimer.singleShot(1000, win.update)

    p.fillRect(0, 0, W, H, INK)
    ui.iisu_fx.draw_era_backdrop(win, p)
    x0, cw = 2.6 * u, W - 5.2 * u
    y = 2.2 * u

    # ---- Header: Desk Clock + Active Output Badge + Switch back to normal library/deck ----
    dc = getattr(win, 'DOCK_CP', None) or {}
    dock = dc.get('dock') or win.DOCK or {}
    outs = ', '.join(dock.get('outputs') or []) or 'Vorschau'
    hdr = QRectF(x0, y, cw, 11.2 * u)
    ui.iisu_fx.glass_card(win, p, hdr, 2.0 * u, accent_tint=0.10)
    win.text(p, ui.clock(), x0 + 2.4 * u, y + 1.3 * u, ('u', 5.2, 700, -.03), TEXT)
    run_lbl = f'▶ {win.RUN["t"]}' if win.RUN else '📺 Schreibtisch-Dock-Cockpit bereit'
    win.text(p, f'Externer Ausgang: {outs}  ·  {run_lbl}', x0 + 22.0 * u, y + 2.2 * u,
             ('u', 1.85, 700), FOCUS, cw - 42 * u)

    T = win.THOR or {}
    pw = T.get('power') or {}
    perf = pw.get('perf') or {}
    bat = win.BATT or {}
    tele_parts = []
    if perf.get('cpu_mhz'):
        cm = perf['cpu_mhz']
        pk = max(cm.values()) if isinstance(cm, dict) else max(cm)
        if pk:
            tele_parts.append(f'CPU {pk / 1000:.2f} GHz'.replace('.', ','))
    if perf.get('gpu_mhz'):
        tele_parts.append(f'GPU {perf["gpu_mhz"]} MHz')
    if pw.get('temp') is not None:
        tele_parts.append(f'{pw["temp"]} °C')
    if bat.get('level') is not None:
        tele_parts.append(f'Akku {bat["level"]} %' + (' ⚡' if bat.get('charging') else ''))
    win.text(p, '   ·   '.join(tele_parts) or 'Live-Telemetrie aktiv', x0 + 22.0 * u, y + 6.0 * u,
             ('u', 1.65, 500), LIVE if tele_parts else MUTED, cw - 42 * u)

    # Top-right buttons: Normal UI toggle & 0W Bottom Off
    btn_norm = QRectF(hdr.right() - 18.2 * u, y + 1.4 * u, 16.6 * u, 3.8 * u)
    win.capsule(p, btn_norm, RAISED, LINE)
    win.text(p, '⊞ Standard-Ansicht', btn_norm.x(), btn_norm.y(), ('u', 1.5, 600), TEXT, btn_norm.width(), 1, 3.8 / 1.5)
    win.hit(btn_norm, lambda: (setattr(win, 'DOCK_COCKPIT_HIDE', True), setattr(win, 'DOCK_COCKPIT_FORCE', False), win.update()),
            name='dc_hide')

    btn_off = QRectF(hdr.right() - 18.2 * u, y + 5.9 * u, 16.6 * u, 3.8 * u)
    win.capsule(p, btn_off, PANEL, LINE)
    win.text(p, '🌑 Unten aus (0 W)', btn_off.x(), btn_off.y(), ('u', 1.5, 600), MUTED, btn_off.width(), 1, 3.8 / 1.5)
    win.hit(btn_off, lambda: win.post('api/bottom_off', {'on': True}), name='dc_bottom_off')

    y += 12.8 * u

    # ---- Section 1: 1-Tap Monitor Resolution Selector ----
    win.text(p, 'MONITOR-AUFLÖSUNG & BILDWIEDERHOLRATE', x0 + 0.4 * u, y, ('u', 1.4, 700, .08), MUTED)
    y += 2.4 * u
    modes = dc.get('modes') or [
        {'id': '1920x1080@60', 'label': '1080p · 60 Hz (Sicher)'},
        {'id': '1920x1080@120', 'label': '1080p · 120 Hz'},
        {'id': '2560x1440@60', 'label': '1440p · 60 Hz'},
        {'id': '3840x2160@60', 'label': '4K · 60 Hz'},
    ]
    cur_m = dc.get('mode') or '1920x1080@60'
    gap = 1.1 * u
    mw = (cw - gap * (len(modes) - 1)) / len(modes)
    for i, m in enumerate(modes):
        mr = QRectF(x0 + i * (mw + gap), y, mw, 6.2 * u)
        sel = (cur_m == m['id'])
        win.box(p, mr, 1.5 * u, ui.faded(FOCUS, 0.22) if sel else PANEL, FOCUS if sel else LINE, 1.4 if sel else 1.0)
        win.text(p, m['label'], mr.x() + 0.6 * u, mr.y(), ('u', 1.62, 700 if sel else 600),
                 FOCUS if sel else TEXT, mw - 1.2 * u, 1, 6.2 / 1.62)

        def _pick_m(mid=m['id']):
            win.haptic()
            win.post('api/dock_cockpit', {'action': 'mode', 'mode': mid},
                     then=lambda r: (r and win.toast(r.get('error') or r.get('text', '')),
                                     setattr(win, '_dc_poll_at', 0), win.update()))

        win.hit(mr, _pick_m, name='dc_mode:' + m['id'])
    y += 7.8 * u

    # ---- Section 2: 1-Tap Audio Output Target ----
    win.text(p, 'TON-AUSGANG', x0 + 0.4 * u, y, ('u', 1.4, 700, .08), MUTED)
    y += 2.4 * u
    cur_aud = dc.get('audio_target') or 'speaker'
    aud_opts = (
        ('dp', '📺 Monitor / TV'),
        ('speaker', '🔊 Thor-Lautsprecher'),
        ('bt', '🎧 Kopfhörer / AirPods'),
    )
    aw = (cw - gap * 2) / 3
    for i, (aid, albl) in enumerate(aud_opts):
        ar = QRectF(x0 + i * (aw + gap), y, aw, 6.0 * u)
        sel = (cur_aud == aid)
        win.box(p, ar, 1.5 * u, ui.faded(LIVE, 0.20) if sel else PANEL, LIVE if sel else LINE, 1.4 if sel else 1.0)
        win.text(p, albl, ar.x() + 0.6 * u, ar.y(), ('u', 1.68, 700 if sel else 600),
                 LIVE if sel else TEXT, aw - 1.2 * u, 1, 6.0 / 1.68)

        def _pick_a(t_id=aid):
            win.haptic()
            win.post('api/dock_cockpit', {'action': 'audio', 'target': t_id},
                     then=lambda r: (r and win.toast(r.get('error') or r.get('text', '')),
                                     setattr(win, '_dc_poll_at', 0), win.update()))

        win.hit(ar, _pick_a, name='dc_aud:' + aid)
    y += 7.6 * u

    # ---- Section 3: Volume & Brightness Sliders + Quick Actions ----
    y = win.sliders(p, y)
    if H - y >= 6.8 * u:
        qbtns = [
            ('⚡ Schnellmenü', lambda: ui.quick_view.toggle(win)),
            ('📸 Screenshot', lambda: win.post('api/shot', then=lambda r: r and win.toast('Screenshot gespeichert.'))),
            ('⏪ 30s-Clip', lambda: win.post('api/replay', {'action': 'save'},
                                             then=lambda r: r and win.toast(r.get('error') or r.get('text', '')))),
        ]
        if win.RUN:
            qbtns.append(('✕ Spiel beenden', lambda: win.confirm_quit()))
        win.row_buttons(p, y, qbtns, cols=len(qbtns), f=('u', 1.72, 600))
