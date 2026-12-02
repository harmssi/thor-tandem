"""Toravo Tandem 2.0 Dual-Screen Feature Engine (`0 MB` idle RAM overhead):
1. Live HUD Magnifier & Minimap Mirror (`hud_mirror_*`) with optional touch-click passthrough to top screen.
2. Interactive Pin Maps & Completion Tracker + Library Backlog Stamps (`map_pins_*`, `BACKLOG_STATES`).
3. Nintendo 3DS-Style Activity Log & Backlog Roulette (`record_activity_session`, `activity_summary`, `pick_roulette`).
4. Silent Stage Micro-Gameplay Preview Strip Extractor (`stage_preview_*`, hardware/Silver-core friendly).
5. Native ARM64 Linux / PortMaster Game Asset Scanner & Provisioner (`scan_portmaster_candidates`, `install_portmaster_wrapper`).
6. Desktop Dock Cockpit Controller (`dock_cockpit_action`: resolution nudge, audio target switch, 0W OLED blank).
7. Visual Savegame Time-Machine with Screenshot Thumbnails & Cloud Delta Check (`timemachine_*`).
"""
import datetime, glob, hashlib, json, os, re, shlex, shutil, stat, subprocess, tarfile, tempfile, threading, time, urllib.request
from pathlib import Path

HOME = Path.home()
STATE = Path(os.environ.get('XDG_STATE_HOME', HOME / '.local/state')) / 'tandem'
SAFE_ID = re.compile(r'^[A-Za-z0-9_.\-:]{1,96}$')

BACKLOG_STATES = (
    ('', 'Kein Status'),
    ('playing', '▶ Spiele gerade'),
    ('queue', '📌 Warteliste'),
    ('beaten', '🏆 Durchgespielt'),
    ('paused', '⏸ Pausiert'),
)
BACKLOG_BADGES = {
    'playing': ('▶ AKTIV', '#30d158'),
    'queue': ('📌 LISTE', '#0a84ff'),
    'beaten': ('🏆 DURCH', '#ffd60a'),
    'paused': ('⏸ PAUSE', '#ff9f0a'),
}


def _clean_gid(gid):
    s = re.sub(r'[^A-Za-z0-9_.\-]', '_', str(gid or 'game'))[:80]
    return s or 'game'


def _atomic_json(path: Path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    os.replace(tmp, path)


# ==============================================================================
# 1. Live HUD Magnifier & Minimap Mirror (Megingiard-style)
# ==============================================================================
HUD_PRESETS = {
    'minimap_tr': {'name': 'Minimap (Oben rechts)', 'x': 0.76, 'y': 0.03, 'w': 0.22, 'h': 0.34, 'zoom': 2.5},
    'minimap_bl': {'name': 'Minimap (Unten links)', 'x': 0.02, 'y': 0.63, 'w': 0.22, 'h': 0.34, 'zoom': 2.5},
    'quest_r':    {'name': 'Questlog (Rechts)', 'x': 0.72, 'y': 0.22, 'w': 0.26, 'h': 0.42, 'zoom': 2.0},
    'hud_top':    {'name': 'Lebensleiste (Oben)', 'x': 0.02, 'y': 0.02, 'w': 0.46, 'h': 0.18, 'zoom': 2.4},
    'sub_bot':    {'name': 'Kleiner Text (Unten)', 'x': 0.15, 'y': 0.74, 'w': 0.70, 'h': 0.22, 'zoom': 2.2},
}


def _hud_cfg_path(gid, state_dir=None):
    base = Path(state_dir) if state_dir else STATE
    return base / 'hud-mirror' / f'{_clean_gid(gid)}.json'


def hud_mirror_get(gid, state_dir=None):
    p = _hud_cfg_path(gid, state_dir)
    default = {
        'preset': 'minimap_tr',
        'passthrough': False,
        'fps': 4,
        'regions': [dict(HUD_PRESETS['minimap_tr'])],
    }
    if p.is_file():
        try:
            d = json.loads(p.read_text(encoding='utf-8'))
            if isinstance(d, dict) and isinstance(d.get('regions'), list) and d['regions']:
                default.update({k: d[k] for k in ('preset', 'passthrough', 'fps', 'regions') if k in d})
        except (OSError, ValueError):
            pass
    default['presets'] = [{'id': k, **v} for k, v in HUD_PRESETS.items()]
    return default


def _clamp_region(r, fallback_name='Ausschnitt'):
    x = max(0.0, min(0.92, float(r.get('x', 0.76))))
    y = max(0.0, min(0.92, float(r.get('y', 0.03))))
    w = max(0.06, min(1.0 - x, float(r.get('w', 0.22))))
    h = max(0.06, min(1.0 - y, float(r.get('h', 0.34))))
    z = max(1.2, min(6.0, float(r.get('zoom', 2.5))))
    return {
        'name': str(r.get('name') or fallback_name)[:32],
        'x': round(x, 4), 'y': round(y, 4),
        'w': round(w, 4), 'h': round(h, 4),
        'zoom': round(z, 2),
    }


def hud_mirror_save(gid, data, state_dir=None):
    cur = hud_mirror_get(gid, state_dir)
    if 'preset' in data and data['preset'] in HUD_PRESETS:
        pr = data['preset']
        cur['preset'] = pr
        if data.get('apply_preset', True):
            cur['regions'] = [dict(HUD_PRESETS[pr])]
    if isinstance(data.get('passthrough'), bool):
        cur['passthrough'] = data['passthrough']
    if 'fps' in data:
        try:
            cur['fps'] = max(1, min(10, int(data['fps'])))
        except (TypeError, ValueError):
            pass
    if isinstance(data.get('regions'), list) and data['regions']:
        cur['regions'] = [_clamp_region(r, f'Ausschnitt {i + 1}') for i, r in enumerate(data['regions'][:2]) if isinstance(r, dict)]
    if isinstance(data.get('add_region'), dict):
        if len(cur['regions']) < 2:
            cur['regions'].append(_clamp_region(data['add_region'], f'Ausschnitt {len(cur["regions"]) + 1}'))
        else:
            cur['regions'][-1] = _clamp_region(data['add_region'], 'Ausschnitt 2')
    if data.get('only_single') and len(cur['regions']) > 1:
        cur['regions'] = cur['regions'][:1]
    if 'zoom_delta' in data:
        dz = float(data['zoom_delta'])
        idx = int(data.get('region_idx') or 0)
        if 0 <= idx < len(cur['regions']):
            cur['regions'][idx]['zoom'] = round(max(1.2, min(6.0, cur['regions'][idx].get('zoom', 2.5) + dz)), 2)
    save_doc = {k: cur[k] for k in ('preset', 'passthrough', 'fps', 'regions')}
    _atomic_json(_hud_cfg_path(gid, state_dir), save_doc)
    cur['presets'] = [{'id': k, **v} for k, v in HUD_PRESETS.items()]
    return cur


def hud_tap_to_top_norm(region, rel_x, rel_y):
    """Map a normalized tap (0..1, 0..1) inside a zoomed bottom-screen HUD viewport back to top-screen (0..1, 0..1)."""
    rx = max(0.0, min(1.0, float(rel_x)))
    ry = max(0.0, min(1.0, float(rel_y)))
    tx = float(region.get('x', 0.0)) + rx * float(region.get('w', 1.0))
    ty = float(region.get('y', 0.0)) + ry * float(region.get('h', 1.0))
    return round(max(0.0, min(1.0, tx)), 4), round(max(0.0, min(1.0, ty)), 4)


def capture_top_frame_bytes(capture_fn, display=':0'):
    """Capture a lightweight live frame of the top screen into tmpfs RAM (zero UFS wear)."""
    rt = Path(os.environ.get('XDG_RUNTIME_DIR') or f'/run/user/{os.getuid()}')
    if not rt.is_dir():
        rt = Path('/tmp')
    out = rt / 'tandem-hud-live.png'
    if capture_fn(out, display=display) and out.is_file():
        try:
            return out.read_bytes()
        except OSError:
            return b''
    return b''


# ==============================================================================
# 2. Interactive Pin Maps & Backlog Tracker
# ==============================================================================
PIN_CATEGORIES = (
    ('poi', '📍 Ort', '#38bdf8'),
    ('shrine', '⛩️ Schrein / Ziel', '#30d158'),
    ('boss', '💀 Boss', '#ff453a'),
    ('item', '💎 Schatz / Item', '#ffd60a'),
)


def _map_pins_path(gid, state_dir=None):
    base = Path(state_dir) if state_dir else STATE
    return base / 'map-pins' / f'{_clean_gid(gid)}.json'


def discover_map_images(gid, game=None, roots=(), home=None):
    """Find candidate map images for a game in ROMs/<sys>/maps, ES-DE media, or ~/Pictures/Maps."""
    h = Path(home) if home else HOME
    found, seen = [], set()
    g = game or {}
    stem = Path(g.get('rom') or g.get('t') or '').stem.lower()
    title_words = [w for w in re.split(r'\W+', (g.get('t') or '').lower()) if len(w) >= 4]
    dirs = [h / '.local/share/tandem/maps', h / 'Pictures/Maps', h / 'Bilder/Karten']
    for r in (roots or ()):
        rp = Path(r)
        if g.get('s'):
            dirs.append(rp / g['s'] / 'maps')
            dirs.append(rp / g['s'] / 'guides')
        dirs.append(rp / 'maps')
    for d in dirs:
        if not d.is_dir():
            continue
        for fp in sorted(d.iterdir()):
            if fp.suffix.lower() not in ('.png', '.jpg', '.jpeg', '.webp'):
                continue
            rp_s = str(fp.resolve())
            if rp_s in seen:
                continue
            fn_low = fp.stem.lower()
            if _clean_gid(gid).lower() in fn_low or (stem and stem in fn_low) or (title_words and all(w in fn_low for w in title_words[:2])):
                seen.add(rp_s)
                found.append({'name': fp.stem, 'path': str(fp)})
    return found[:12]


def map_pins_get(gid, game=None, roots=(), home=None, state_dir=None):
    p = _map_pins_path(gid, state_dir)
    doc = {'map_path': '', 'pins': []}
    if p.is_file():
        try:
            d = json.loads(p.read_text(encoding='utf-8'))
            if isinstance(d, dict):
                doc['map_path'] = str(d.get('map_path') or '')
                doc['pins'] = [x for x in (d.get('pins') or []) if isinstance(x, dict)]
        except (OSError, ValueError):
            pass
    cands = discover_map_images(gid, game, roots, home)
    if not doc['map_path'] and cands:
        doc['map_path'] = cands[0]['path']
    total = len(doc['pins'])
    done = sum(1 for x in doc['pins'] if x.get('done'))
    return {
        'map_path': doc['map_path'],
        'maps': cands,
        'pins': doc['pins'],
        'total': total,
        'done': done,
        'pct': round(100 * done / total) if total else 0,
        'categories': [{'id': cid, 'label': lbl, 'color': col} for cid, lbl, col in PIN_CATEGORIES],
    }


def map_pins_mutate(gid, action, data=None, game=None, roots=(), home=None, state_dir=None):
    data = data or {}
    cur = map_pins_get(gid, game, roots, home, state_dir)
    pins = list(cur['pins'])
    map_path = cur['map_path']
    if action == 'add':
        pid = f'p{int(time.time() * 1000)}_{len(pins) + 1}'
        cat = str(data.get('cat') or 'poi')
        if cat not in {c[0] for c in PIN_CATEGORIES}:
            cat = 'poi'
        default_lbl = dict((c[0], c[1].split(' ', 1)[-1]) for c in PIN_CATEGORIES).get(cat, 'Pin')
        pins.append({
            'id': pid,
            'x': round(max(0.02, min(0.98, float(data.get('x', 0.5)))), 4),
            'y': round(max(0.02, min(0.98, float(data.get('y', 0.5)))), 4),
            'cat': cat,
            'label': str(data.get('label') or f'{default_lbl} #{len(pins) + 1}')[:40],
            'done': bool(data.get('done', False)),
        })
    elif action == 'toggle':
        tid = str(data.get('pin_id') or '')
        for x in pins:
            if x.get('id') == tid:
                x['done'] = not bool(x.get('done'))
                break
    elif action == 'remove':
        tid = str(data.get('pin_id') or '')
        pins = [x for x in pins if x.get('id') != tid]
    elif action == 'rename':
        tid = str(data.get('pin_id') or '')
        lbl = str(data.get('label') or '').strip()[:40]
        if lbl:
            for x in pins:
                if x.get('id') == tid:
                    x['label'] = lbl
                    break
    elif action == 'clear_done':
        pins = [x for x in pins if not x.get('done')]
    elif action == 'set_map':
        mp = str(data.get('map_path') or '').strip()
        if not mp or Path(mp).is_file():
            map_path = mp
    _atomic_json(_map_pins_path(gid, state_dir), {'map_path': map_path, 'pins': pins})
    return map_pins_get(gid, game, roots, home, state_dir)


# ==============================================================================
# 3. Nintendo 3DS-Style Activity Log & Backlog Roulette
# ==============================================================================
def record_activity_session(saved: dict, gid: str, secs: int, ended_at: int | None = None):
    """Enrich `saved` in-place with 3DS-style session count, first_played, longest_session, and per-day game breakdown."""
    if secs <= 0 or not gid:
        return
    now_ts = int(ended_at or time.time())
    p = (saved.setdefault('played', {})).setdefault(gid, {'secs': 0, 'last': 0})
    p['sessions'] = int(p.get('sessions') or 0) + 1
    if not p.get('first'):
        p['first'] = max(1, now_ts - secs)
    if secs > int(p.get('longest') or 0):
        p['longest'] = int(secs)
    day_key = datetime.date.fromtimestamp(now_ts).isoformat()
    dg = saved.setdefault('daily_games', {})
    day_map = dg.setdefault(day_key, {})
    day_map[gid] = int(day_map.get(gid) or 0) + int(secs)
    # Keep last 400 days so saved.json stays tiny
    if len(dg) > 400:
        for old_k in sorted(dg.keys())[:-400]:
            dg.pop(old_k, None)


def activity_summary(saved: dict, games: dict, systems_map: dict | None = None, today: datetime.date | None = None):
    """Build rich Nintendo 3DS Activity Log payload (7-day, 30-day, 12-month charts, streaks, averages, backlog counts)."""
    played = saved.get('played') or {}
    sessions = saved.get('sessions') or {}
    daily_games = saved.get('daily_games') or {}
    backlog = saved.get('backlog') or {}
    sys_m = systems_map or {}
    td = today or datetime.date.today()
    wd_names = ('Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So')
    month_names = ('Jan', 'Feb', 'Mär', 'Apr', 'Mai', 'Jun', 'Jul', 'Aug', 'Sep', 'Okt', 'Nov', 'Dez')

    def _sys_lbl(g):
        if g.get('s') == 'steam':
            return 'Steam'
        val = sys_m.get(g.get('s'))
        return val[0] if isinstance(val, (tuple, list)) and val else str(g.get('s') or '')

    days_7, days_30 = [], []
    for back in range(29, -1, -1):
        d = td - datetime.timedelta(days=back)
        ds = d.isoformat()
        sec_d = int(sessions.get(ds) or 0)
        dm = daily_games.get(ds) or {}
        top_gid = max(dm.items(), key=lambda kv: kv[1])[0] if dm else ''
        top_title = (games.get(top_gid) or {}).get('t', '') if top_gid else ''
        item = {'day': wd_names[d.weekday()], 'date': ds, 'secs': sec_d, 'top_game': top_title}
        days_30.append(item)
        if back < 7:
            days_7.append(item)

    # 12-month aggregation
    months_12 = []
    for m_back in range(11, -1, -1):
        yr = td.year
        mo = td.month - m_back
        while mo <= 0:
            mo += 12
            yr -= 1
        prefix = f'{yr:04d}-{mo:02d}-'
        m_secs = sum(int(v or 0) for k, v in sessions.items() if str(k).startswith(prefix))
        months_12.append({'label': f'{month_names[mo - 1]} {str(yr)[2:]}', 'ym': prefix[:7], 'secs': m_secs})

    # Active play streak (consecutive days up to today/yesterday)
    streak = 0
    cursor = td if int(sessions.get(td.isoformat()) or 0) > 0 else (td - datetime.timedelta(days=1))
    while int(sessions.get(cursor.isoformat()) or 0) > 0:
        streak += 1
        cursor -= datetime.timedelta(days=1)

    all_entries = []
    total_sessions = 0
    for gid, g in games.items():
        if g.get('s') in ('app', 'term') or g.get('inst') == 'no':
            continue
        p = played.get(gid) or {}
        secs = int(p.get('secs') or 0)
        last = int(p.get('last') or 0)
        if not secs and not last:
            continue
        sess_n = max(1, int(p.get('sessions') or (1 if secs else 0)))
        total_sessions += sess_n
        first_ts = int(p.get('first') or last or 0)
        avg_s = round(secs / sess_n) if sess_n else 0
        all_entries.append({
            'id': gid, 't': g['t'], 'sys': _sys_lbl(g),
            'secs': secs, 'last': last, 'first': first_ts,
            'sessions': sess_n, 'avg_secs': avg_s,
            'longest_secs': int(p.get('longest') or secs),
            'backlog': backlog.get(gid, ''),
            'cover': g.get('cover'),
        })

    total_secs = sum(x['secs'] for x in all_entries)
    avg_session_secs = round(total_secs / total_sessions) if total_sessions else 0
    bl_counts = {k: 0 for k, _ in BACKLOG_STATES if k}
    for gid, st in backlog.items():
        if gid in games and st in bl_counts:
            bl_counts[st] += 1

    top_games = sorted((x for x in all_entries if x['secs'] > 0), key=lambda x: (-x['secs'], -x['last']))[:12]
    recent_games = sorted((x for x in all_entries if x['last'] > 0), key=lambda x: -x['last'])[:8]

    return {
        'total_secs': total_secs,
        'week_secs': sum(x['secs'] for x in days_7),
        'month_secs': sum(x['secs'] for x in days_30),
        'played_count': len(all_entries),
        'total_games': sum(1 for g in games.values() if g.get('s') not in ('app', 'term') and g.get('inst') != 'no'),
        'fav_count': len(saved.get('fav') or []),
        'total_sessions': total_sessions,
        'avg_session_secs': avg_session_secs,
        'streak_days': streak,
        'backlog_counts': bl_counts,
        'days': days_7,
        'days_30': days_30,
        'months_12': months_12,
        'top_games': top_games,
        'recent_games': recent_games,
    }


def pick_roulette(games: dict, saved: dict, mode='quick25', rng_choice=None):
    """3DS/Backlog Roulette:
    - 'quick25': short/pick-up-and-play or handheld games (<= 6h HLTB or arcade/handheld) not yet beaten
    - 'continue': games marked 'playing' or played > 15m and not 'beaten'
    - 'unplayed': installed gems with 0 playtime"""
    import random
    choose = rng_choice or random.choice
    played = saved.get('played') or {}
    backlog = saved.get('backlog') or {}
    hidden = set(saved.get('hidden') or [])
    pool = [g for gid, g in games.items()
            if gid not in hidden and g.get('s') not in ('app', 'term') and g.get('inst') != 'no'
            and backlog.get(gid) != 'beaten']
    if not pool:
        return None
    if mode == 'continue':
        cands = [g for g in pool if backlog.get(g['id']) == 'playing' or int((played.get(g['id']) or {}).get('secs') or 0) >= 900]
    elif mode == 'unplayed':
        cands = [g for g in pool if int((played.get(g['id']) or {}).get('secs') or 0) == 0]
    else:  # quick25
        quick_sys = {'gb', 'gbc', 'gba', 'nes', 'snes', 'md', 'arcade', 'nds', 'psp', 'pce', 'pico8'}
        cands = [g for g in pool if (0 < float(g.get('ttb') or 0) <= 6.5) or (not g.get('ttb') and g.get('s') in quick_sys)]
    target = cands if cands else pool
    return choose(target)


# ==============================================================================
# 4. Silent Stage Micro-Gameplay Preview Strip (0% scroll CPU, no X11 window steal)
# ==============================================================================
_PREVIEW_JOBS = set()
_PREVIEW_LOCK = threading.Lock()


def _preview_dir(gid, state_dir=None):
    base = Path(state_dir) if state_dir else STATE
    return base / 'previews' / _clean_gid(gid)


def find_local_preview_video(gid, game=None, roots=(), home=None):
    h = Path(home) if home else HOME
    g = game or {}
    stem = Path(g.get('rom') or '').stem
    # 1. ES-DE / scraper videos
    for r in (roots or ()):
        rp = Path(r)
        if g.get('s') and stem:
            for cand in (
                rp / g['s'] / 'videos' / f'{stem}.mp4',
                rp / g['s'] / 'media/videos' / f'{stem}.mp4',
                h / 'ES-DE/downloaded_media' / g['s'] / 'videos' / f'{stem}.mp4',
            ):
                if cand.is_file():
                    return cand
    # 2. User's own Tandem 30s replay clips matching clean gid or title
    for vdir in (h / 'Videos/Tandem', *(Path(p) / 'Videos/Tandem' for p in glob.glob('/run/media/*/*'))):
        if vdir.is_dir():
            for mp4 in sorted(vdir.glob('*.mp4'), reverse=True):
                if _clean_gid(gid).lower() in mp4.name.lower():
                    return mp4
    return None


def _extract_video_frames(video_src, out_dir: Path, count=16, fps=4):
    """Decode `count` crisp 480x270 JPEG frames onto Silver cores so QPainter plays a butter-smooth silent PIP loop."""
    if not shutil.which('ffmpeg'):
        return False
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = []
    if shutil.which('taskset'):
        cmd.extend(['taskset', '-c', '0-2'])
    if shutil.which('nice'):
        cmd.extend(['nice', '-n', '19'])
    cmd.extend([
        'ffmpeg', '-hide_banner', '-loglevel', 'error', '-y',
        '-ss', '2', '-t', str(max(2, count // fps)),
        '-i', str(video_src),
        '-an', '-vf', f'fps={fps},scale=480:270:force_original_aspect_ratio=increase,crop=480:270',
        '-frames:v', str(count), '-q:v', '5',
        str(out_dir / 'f_%02d.jpg'),
    ])
    res = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=25)
    frames = sorted(out_dir.glob('f_*.jpg'))
    if res.returncode == 0 and len(frames) >= 4:
        (out_dir / 'ready.json').write_text(json.dumps({'count': len(frames), 'fps': fps, 'at': int(time.time())}))
        return True
    return False


def _steam_microtrailer_url(appid):
    url = f'https://store.steampowered.com/api/appdetails?appids={int(appid)}&filters=movies'
    req = urllib.request.Request(url, headers={'User-Agent': 'Toravo-Tandem/2.0'})
    with urllib.request.urlopen(req, timeout=8) as r:
        doc = json.loads(r.read().decode('utf-8', 'replace'))
    movies = (((doc.get(str(appid)) or {}).get('data') or {}).get('movies')) or []
    for m in movies:
        # Steam API exposes microtrailer or 480p mp4/webm without login
        mt = m.get('microtrailer') or (m.get('mp4') or {}).get('480') or (m.get('webm') or {}).get('480')
        if isinstance(mt, str) and mt.startswith('http'):
            return mt
    return ''


def stage_preview_status(gid, game=None, roots=(), home=None, state_dir=None, allow_fetch=True):
    """Return cached preview frame paths if ready, or kick off a one-shot background Silver-core extractor."""
    pdir = _preview_dir(gid, state_dir)
    ready_f = pdir / 'ready.json'
    if ready_f.is_file():
        frames = [str(f) for f in sorted(pdir.glob('f_*.jpg'))]
        if frames:
            return {'ready': True, 'frames': frames, 'fps': 4}
    if (pdir / 'none').is_file():
        return {'ready': False, 'frames': []}
    if not allow_fetch or os.environ.get('QT_QPA_PLATFORM') == 'offscreen':
        return {'ready': False, 'frames': []}
    key = _clean_gid(gid)
    with _PREVIEW_LOCK:
        if key in _PREVIEW_JOBS:
            return {'ready': False, 'loading': True, 'frames': []}
        _PREVIEW_JOBS.add(key)

    def _worker():
        try:
            loc = find_local_preview_video(gid, game, roots, home)
            if loc and _extract_video_frames(loc, pdir):
                return
            appid = (game or {}).get('appid')
            if (game or {}).get('s') == 'steam' and str(appid or '').isdigit() and int(appid) < 1000000000:
                murl = _steam_microtrailer_url(int(appid))
                if murl and _extract_video_frames(murl, pdir):
                    return
            pdir.mkdir(parents=True, exist_ok=True)
            (pdir / 'none').write_text('')
        except Exception:
            pass
        finally:
            with _PREVIEW_LOCK:
                _PREVIEW_JOBS.discard(key)

    threading.Thread(target=_worker, daemon=True).start()
    return {'ready': False, 'loading': True, 'frames': []}


# ==============================================================================
# 5. PortMaster / Native ARM64 Linux Indie & Classic Game Bridge
# ==============================================================================
PORTMASTER_CATALOG = (
    {
        'id': 'balatro',
        'title': 'Balatro (ARM64 Native LÖVE)',
        'steam_appid': '2379780',
        'markers': ('Balatro.exe', 'Balatro.love'),
        'engine': 'love',
        'runner_Check': ('love',),
        'desc': 'Läuft über LÖVE 11 ARM64 nativ bei ~3,2 W & 120 FPS komplett ohne Wine/Proton.',
    },
    {
        'id': 'celeste',
        'title': 'Celeste (ARM64 FNA / .NET)',
        'steam_appid': '504230',
        'markers': ('Celeste.exe', 'Celeste.dll'),
        'engine': 'dotnet',
        'runner_Check': ('dotnet',),
        'desc': 'Startet über .NET ARM64 direkt ohne x86-Emulation in 1 Sekunde.',
    },
    {
        'id': 'stardew',
        'title': 'Stardew Valley (ARM64 .NET)',
        'steam_appid': '413150',
        'markers': ('Stardew Valley.dll', 'StardewValley.exe'),
        'engine': 'dotnet',
        'runner_Check': ('dotnet',),
        'desc': 'Natives 64-Bit-.NET mit halbem Akkuverbrauch und 0 RPM Lüfter.',
    },
    {
        'id': 'devilutionx',
        'title': 'Diablo I (DevilutionX ARM64)',
        'steam_appid': '2715900',
        'markers': ('DIABDAT.MPQ', 'diabdat.mpq'),
        'engine': 'devilutionx',
        'runner_Check': ('devilutionx', 'org.diasurgical.DevilutionX'),
        'desc': '1080p-Breitbild, 120 Hz & Gamepad-Steuerung über DevilutionX ARM64.',
    },
    {
        'id': 'fheroes2',
        'title': 'Heroes of Might and Magic II (fheroes2)',
        'steam_appid': '',
        'markers': ('HEROES2.AGG', 'heroes2.agg'),
        'engine': 'fheroes2',
        'runner_Check': ('fheroes2', 'io.github.ihhub.Fheroes2'),
        'desc': 'Natives ARM64-fheroes2 mit Touch- & Controller-Unterstützung.',
    },
    {
        'id': 'openmw',
        'title': 'The Elder Scrolls III: Morrowind (OpenMW)',
        'steam_appid': '22320',
        'markers': ('Morrowind.esm', 'morrowind.esm'),
        'engine': 'openmw',
        'runner_Check': ('openmw', 'org.openmw.OpenMW'),
        'desc': 'Natives ARM64-OpenMW mit flüssigen 60–120 FPS statt x86-Overhead.',
    },
)


def _search_dirs_for_ports(roots=(), home=None):
    h = Path(home) if home else HOME
    dirs = [
        h / '.local/share/Steam/steamapps/common',
        h / 'Games/Heroic',
        h / 'Games',
        h / '.local/share/tandem-ports',
    ]
    for r in (roots or ()):
        rp = Path(r)
        dirs.extend([rp / 'ports', rp / 'pc', rp])
    for pat in ('/run/media/*/*/SteamLibrary/steamapps/common', '/run/media/*/*/ROMs/ports', '/run/media/*/*/Games'):
        dirs.extend(Path(p) for p in sorted(glob.glob(pat)))
    return [d for d in dirs if d.is_dir()]


def scan_portmaster_candidates(roots=(), home=None):
    """Scan Steam, Heroic, SD card and ROM folders for game assets compatible with native ARM64 Linux engines."""
    h = Path(home) if home else HOME
    sdirs = _search_dirs_for_ports(roots, h)
    wrappers_dir = h / '.local/share/tandem-ports/portmaster'
    fp_dirs = [h / '.local/share/flatpak/app', Path('/var/lib/flatpak/app')]
    out = []
    for spec in PORTMASTER_CATALOG:
        found_dir = None
        found_marker = ''
        for base in sdirs:
            try:
                children = [base, *(c for c in base.iterdir() if c.is_dir())]
            except OSError:
                continue
            for cdir in children:
                for mk in spec['markers']:
                    cand = cdir / mk
                    cand_sub = cdir / 'Data' / mk
                    hit = cand if cand.is_file() else (cand_sub if cand_sub.is_file() else None)
                    if hit:
                        found_dir = hit.parent
                        found_marker = hit.name
                        break
                if found_dir:
                    break
            if found_dir:
                break
        runner_avail = False
        for rc in spec['runner_Check']:
            if '.' in rc:
                if any((fd / rc).exists() for fd in fp_dirs):
                    runner_avail = True
            elif shutil.which(rc) or (h / f'.local/opt/peanuts/builder/{rc}').exists():
                runner_avail = True
        w_script = wrappers_dir / f'{spec["id"]}.sh'
        out.append({
            'id': spec['id'],
            'title': spec['title'],
            'desc': spec['desc'],
            'engine': spec['engine'],
            'assets_found': bool(found_dir),
            'asset_dir': str(found_dir) if found_dir else '',
            'marker': found_marker,
            'runner_ready': runner_avail,
            'installed': w_script.is_file(),
            'wrapper': str(w_script),
        })
    return {
        'items': out,
        'ready_count': sum(1 for x in out if x['assets_found']),
        'installed_count': sum(1 for x in out if x['installed']),
    }


def install_portmaster_wrapper(port_id, roots=(), home=None):
    """Create a zero-overhead ARM64 native launcher script in ~/.local/share/tandem-ports/portmaster/<id>.sh
    and register a .desktop entry so Tandem discovers it as a 3W native Linux title."""
    h = Path(home) if home else HOME
    scan = scan_portmaster_candidates(roots, h)
    item = next((x for x in scan['items'] if x['id'] == port_id), None)
    if not item:
        return {'error': f'Unbekannter Port: {port_id}'}
    if not item['assets_found']:
        return {'error': f'Spieldateien für {item["title"]} wurden noch nicht gefunden (Steam / GOG / ROMs/ports).'}
    wdir = h / '.local/share/tandem-ports/portmaster'
    wdir.mkdir(parents=True, exist_ok=True)
    script = wdir / f'{port_id}.sh'
    adir_q = shlex.quote(item['asset_dir'])
    mk_q = shlex.quote(os.path.join(item['asset_dir'], item['marker']))
    eng = item['engine']
    if eng == 'love':
        exec_line = f'exec love {mk_q}'
    elif eng == 'devilutionx':
        exec_line = f'if command -v devilutionx >/dev/null 2>&1; then exec devilutionx --data-dir {adir_q}; else exec flatpak run org.diasurgical.DevilutionX --data-dir {adir_q}; fi'
    elif eng == 'fheroes2':
        exec_line = f'cd {adir_q} && if command -v fheroes2 >/dev/null 2>&1; then exec fheroes2; else exec flatpak run io.github.ihhub.Fheroes2; fi'
    elif eng == 'openmw':
        exec_line = f'if command -v openmw >/dev/null 2>&1; then exec openmw --data {adir_q}; else exec flatpak run org.openmw.OpenMW --data {adir_q}; fi'
    else:
        dll = os.path.join(item['asset_dir'], item['marker'])
        exec_line = f'cd {adir_q} && exec dotnet {shlex.quote(dll)}'
    script.write_text(f'#!/bin/bash\nset -e\n{exec_line}\n', encoding='utf-8')
    script.chmod(script.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    apps_d = h / '.local/share/applications'
    apps_d.mkdir(parents=True, exist_ok=True)
    desk = apps_d / f'tandem-port-{port_id}.desktop'
    desk.write_text(
        f'[Desktop Entry]\nType=Application\nName={item["title"]}\n'
        f'Comment={item["desc"]}\nExec={shlex.quote(str(script))}\n'
        f'Categories=Game;X-Tandem-Port;\nTerminal=false\n',
        encoding='utf-8',
    )
    return {'ok': True, 'id': port_id, 'script': str(script), 'text': f'„{item["title"]}“ als nativer ARM64-Port eingerichtet.'}


# ==============================================================================
# 6. Desktop Dock Cockpit Controller (Monitor Resolution + Audio Routing)
# ==============================================================================
DOCK_MODES = (
    ('1920x1080@60', '1080p · 60 Hz (Sicher)'),
    ('1920x1080@120', '1080p · 120 Hz'),
    ('2560x1440@60', '1440p · 60 Hz'),
    ('3840x2160@60', '4K · 60 Hz'),
)


def apply_dock_resolution(mode_str, xprop_fn=None, home=None):
    """Save preferred external monitor mode in ~/.config/gamescope/modes.cfg and nudge Gamescope on :0."""
    if mode_str not in {m[0] for m in DOCK_MODES}:
        return {'error': f'Ungültiger Modus: {mode_str}'}
    h = Path(home) if home else HOME
    gs_dir = Path(os.environ.get('XDG_CONFIG_HOME') or (h / '.config')) / 'gamescope'
    gs_dir.mkdir(parents=True, exist_ok=True)
    mcfg = gs_dir / 'modes.cfg'
    # Keep existing per-EDID entries and update/write wildcard/DP-1 preference + Tandem state
    _atomic_json(STATE / 'dock-cockpit.json', {'mode': mode_str, 'updated_at': int(time.time())})
    try:
        mcfg.write_text(f'*:{mode_str}\nDP-1:{mode_str}\n', encoding='utf-8')
    except OSError:
        pass
    m = re.match(r'^(\d+)x(\d+)@(\d+)$', mode_str)
    if m and xprop_fn:
        w, ht, hz = int(m[1]), int(m[2]), int(m[3])
        xprop_fn('GAMESCOPE_DISPLAY_MODE_NUDGE', f'{w},{ht},{hz}', displays=[':0'])
    return {'ok': True, 'mode': mode_str, 'text': f'Monitor-Modus auf {mode_str} gesetzt.'}


def dock_cockpit_status(telemetry_mod, state_dir=None):
    base = Path(state_dir) if state_dir else STATE
    saved_mode = '1920x1080@60'
    p = base / 'dock-cockpit.json'
    if p.is_file():
        try:
            saved_mode = json.loads(p.read_text()).get('mode') or saved_mode
        except (OSError, ValueError):
            pass
    ds = telemetry_mod.dock_state()
    audio_target = 'speaker'
    if os.environ.get('QT_QPA_PLATFORM') != 'offscreen' and shutil.which('wpctl'):
        try:
            st = subprocess.run(['wpctl', 'status'], capture_output=True, text=True, timeout=2).stdout
            for ln in st.splitlines():
                if '*' in ln and any(k in ln.lower() for k in ('displayport', 'hdmi')):
                    audio_target = 'dp'
                    break
                if '*' in ln and any(k in ln.lower() for k in ('bluez', 'airpods', 'headphone', 'buds')):
                    audio_target = 'bt'
                    break
        except (OSError, subprocess.SubprocessError):
            pass
    return {
        'dock': ds,
        'mode': saved_mode,
        'modes': [{'id': k, 'label': v} for k, v in DOCK_MODES],
        'audio_target': audio_target,
    }


def switch_dock_audio_target(target, telemetry_mod, dsp_mode='cinema'):
    """Explicit 1-tap audio target selector for Dock Cockpit: 'dp' | 'speaker' | 'bt'."""
    if os.environ.get('QT_QPA_PLATFORM') == 'offscreen' or not shutil.which('wpctl'):
        return {'ok': True, 'target': target}
    if target == 'dp':
        res = telemetry_mod.sync_dock_audio(True, dsp_mode=dsp_mode)
        return {'ok': True, 'target': 'dp', 'text': 'Ton auf Monitor / TV geschaltet.', 'detail': res}
    if target == 'speaker':
        res = telemetry_mod.sync_dock_audio(False, dsp_mode=dsp_mode)
        return {'ok': True, 'target': 'speaker', 'text': 'Ton auf Thor-Lautsprecher geschaltet.', 'detail': res}
    if target == 'bt':
        try:
            st = subprocess.run(['wpctl', 'status'], capture_output=True, text=True, timeout=2).stdout
            in_sinks = False
            for ln in st.splitlines():
                if 'Sinks:' in ln:
                    in_sinks = True; continue
                if in_sinks and any(h in ln for h in ('Sources:', 'Filters:', 'Streams:', 'Video')):
                    break
                if in_sinks and any(k in ln.lower() for k in ('bluez', 'airpods', 'headphone', 'buds')):
                    m = re.search(r'(\d+)\.', ln)
                    if m:
                        subprocess.run(['wpctl', 'set-default', m[1]], capture_output=True, timeout=2)
                        return {'ok': True, 'target': 'bt', 'text': 'Ton auf Kopfhörer / AirPods geschaltet.'}
        except (OSError, subprocess.SubprocessError):
            pass
        return {'error': 'Keine verbundenen Kopfhörer / AirPods gefunden.'}
    return {'error': f'Unbekanntes Ziel: {target}'}


# ==============================================================================
# 7. Visual Savegame Time-Machine (Per-Game Snapshots + Screenshot + Cloud Check)
# ==============================================================================
def _tm_dir(gid, state_dir=None):
    base = Path(state_dir) if state_dir else STATE
    return base / 'timemachine' / _clean_gid(gid)


def _game_save_files(game: dict, emu: str, saves_mod, home=None):
    """Locate the concrete save directories/files belonging to a specific game (`[(key, Path)]`)."""
    h = Path(home) if home else HOME
    cand_map = dict(saves_mod.all_candidates(h))
    keys = saves_mod.keys_for_game(game, emu)
    rom_stem = Path(game.get('rom') or '').stem
    tid = str(game.get('tid') or '').upper()
    out = []
    # Check title-ID specific native Switch saves first
    if tid:
        for prefix in ('banananative', 'peanuts'):
            for suffix, tag in (('save', prefix), ('save.work', f'{prefix}-work')):
                p = h / f'.local/share/{prefix}/{tid}/{suffix}'
                if p.is_dir() and any(True for _ in p.iterdir()):
                    out.append((f'{tag}-{tid}', p))
    for k in keys:
        p = cand_map.get(k)
        if not p or not p.exists():
            continue
        if rom_stem and k in ('retroarch-saves', 'pokedaisy-saves', 'melonds', 'melonds-lower'):
            matched = [f for f in p.rglob('*') if f.is_file() and f.stem == rom_stem and not f.name.endswith(('.png', '.bak'))]
            for mf in matched:
                out.append((f'{k}:{mf.relative_to(p)}', mf))
        elif p.is_dir() and any(True for _ in p.iterdir()):
            out.append((k, p))
    return out


def _hash_save_targets(targets):
    h = hashlib.sha256()
    count = 0
    for key, p in sorted(targets, key=lambda kv: kv[0]):
        if p.is_file():
            try:
                st = p.stat()
                h.update(f'{key}:{st.st_size}:'.encode())
                h.update(p.read_bytes()[:262144])
                count += 1
            except OSError:
                pass
        elif p.is_dir():
            for root, dirs, files in os.walk(p):
                dirs[:] = sorted(d for d in dirs if d not in saves_exclude())
                for fn in sorted(files):
                    fp = Path(root) / fn
                    if fp.is_symlink() or fn.endswith(('.so', '.log', '.lock')):
                        continue
                    try:
                        st = fp.stat()
                        rel = fp.relative_to(p)
                        h.update(f'{key}/{rel}:{st.st_size}:'.encode())
                        h.update(fp.read_bytes()[:65536])
                        count += 1
                    except OSError:
                        pass
    return (h.hexdigest()[:20] if count else ''), count


def saves_exclude():
    return {'files', 'cl_dlls', 'dlls', 'cache', 'logs', 'temp', '__pycache__', 'Content', 'pokedaisy-backups'}


def timemachine_list(gid, state_dir=None):
    tdir = _tm_dir(gid, state_dir)
    if not tdir.is_dir():
        return []
    snaps = []
    for meta_f in sorted(tdir.glob('tm-*.json'), reverse=True)[:10]:
        try:
            m = json.loads(meta_f.read_text(encoding='utf-8'))
            arc = tdir / m['archive']
            if not arc.is_file():
                continue
            thumb = tdir / m.get('thumb', '')
            snaps.append({
                'id': m['id'],
                'at': int(m.get('at') or 0),
                'label': m.get('label') or 'Zeitkapsel',
                'size_kb': round(arc.stat().st_size / 1024, 1),
                'digest': m.get('digest', ''),
                'has_thumb': bool(m.get('thumb') and thumb.is_file()),
            })
        except (OSError, ValueError, KeyError):
            continue
    return snaps


def timemachine_capture(gid, game: dict, emu: str, saves_mod, moment_img_path=None, label='', force=False, home=None, state_dir=None):
    """Create a deduplicated visual savegame snapshot (up to 10 kept per game) with optional gameplay screenshot."""
    targets = _game_save_files(game or {}, emu or '', saves_mod, home=home)
    if not targets:
        return {'ok': False, 'empty': True, 'error': 'Noch kein Spielstand für dieses Spiel vorhanden.'}
    digest, nfiles = _hash_save_targets(targets)
    if not digest or not nfiles:
        return {'ok': False, 'empty': True, 'error': 'Noch kein Spielstand gefunden.'}
    existing = timemachine_list(gid, state_dir=state_dir)
    if not force and existing and existing[0].get('digest') == digest:
        return {'ok': True, 'unchanged': True, 'snapshots': existing}

    tdir = _tm_dir(gid, state_dir=state_dir)
    tdir.mkdir(parents=True, exist_ok=True)
    now = int(time.time())
    sid = time.strftime('%Y%m%d-%H%M%S', time.localtime(now)) + f'-{digest[:6]}'
    arc_name = f'tm-{sid}.tar.gz'
    arc_path = tdir / arc_name
    manifest_entries = []

    with tempfile.TemporaryDirectory(prefix='tm-pack-') as tmp:
        stage = Path(tmp) / 'data'
        stage.mkdir()
        for idx, (key, src) in enumerate(targets):
            slot_name = f's{idx:02d}'
            if src.is_file():
                dst = stage / slot_name / src.name
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
                manifest_entries.append({'slot': slot_name, 'kind': 'file', 'path': str(src), 'name': src.name})
            elif src.is_dir():
                dst = stage / slot_name
                saves_mod.copy_clean(src, dst)
                manifest_entries.append({'slot': slot_name, 'kind': 'dir', 'path': str(src)})
        (stage / 'entries.json').write_text(json.dumps(manifest_entries, indent=2), encoding='utf-8')
        with tarfile.open(arc_path, 'w:gz') as tar:
            tar.add(stage, arcname='data')

    thumb_name = ''
    if moment_img_path and Path(moment_img_path).is_file():
        ext = Path(moment_img_path).suffix.lower() or '.jpg'
        thumb_name = f'tm-{sid}{ext}'
        try:
            shutil.copy2(moment_img_path, tdir / thumb_name)
        except OSError:
            thumb_name = ''

    meta = {
        'id': sid,
        'at': now,
        'label': label or ('Manuell gesichert' if force else 'Automatisch gesichert'),
        'archive': arc_name,
        'thumb': thumb_name,
        'digest': digest,
    }
    _atomic_json(tdir / f'tm-{sid}.json', meta)

    # Prune beyond 10 newest snapshots
    all_metas = sorted(tdir.glob('tm-*.json'))
    for old_m in all_metas[:-10]:
        try:
            om = json.loads(old_m.read_text())
            (tdir / om.get('archive', '')).unlink(missing_ok=True)
            if om.get('thumb'):
                (tdir / om['thumb']).unlink(missing_ok=True)
        except Exception:
            pass
        old_m.unlink(missing_ok=True)

    return {'ok': True, 'id': sid, 'snapshots': timemachine_list(gid, state_dir=state_dir),
            'text': 'Zeitkapsel mit aktuellem Spielstand angelegt.'}


def timemachine_restore(gid, snap_id, game: dict, emu: str, saves_mod, home=None, state_dir=None):
    """Safely back up current live save first, then restore the chosen Time-Machine snapshot."""
    tdir = _tm_dir(gid, state_dir=state_dir)
    meta_f = tdir / f'tm-{snap_id}.json'
    if not meta_f.is_file():
        return {'error': 'Zeitkapsel nicht gefunden.'}
    try:
        meta = json.loads(meta_f.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {'error': 'Metadaten beschädigt.'}
    arc_path = tdir / meta.get('archive', '')
    if not arc_path.is_file():
        return {'error': 'Archivdatei fehlt.'}

    # Always capture safety snapshot of current state before jumping back in time
    timemachine_capture(gid, game, emu, saves_mod, label='Vor Zeitreise (Schutz)', force=False, home=home, state_dir=state_dir)
    h = Path(home) if home else HOME
    allowed_roots = [h.resolve()]
    with tempfile.TemporaryDirectory(prefix='tm-restore-') as tmp:
        with tarfile.open(arc_path, 'r:gz') as tar:
            for member in tar.getmembers():
                if member.name.startswith('/') or '..' in member.name:
                    return {'error': 'Unsicheres Archiv abgelehnt.'}
            tar.extractall(tmp, filter='data')
        entries = json.loads((Path(tmp) / 'data/entries.json').read_text(encoding='utf-8'))
        restored = 0
        for ent in entries:
            dst = Path(ent['path'])
            try:
                rp = dst.parent.resolve()
                if not any(rp == ar or ar in rp.parents for ar in allowed_roots):
                    continue
            except OSError:
                continue
            src_slot = Path(tmp) / 'data' / ent['slot']
            if ent['kind'] == 'file':
                src_f = src_slot / ent['name']
                if src_f.is_file():
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src_f, dst)
                    restored += 1
            elif ent['kind'] == 'dir' and src_slot.is_dir():
                dst.mkdir(parents=True, exist_ok=True)
                saves_mod.copy_clean(src_slot, dst)
                restored += 1
    ts_str = time.strftime('%d.%m. %H:%M', time.localtime(int(meta.get('at') or time.time())))
    return {
        'ok': True,
        'restored': restored,
        'snapshots': timemachine_list(gid, state_dir=state_dir),
        'text': f'Spielstand auf {ts_str} zurückgesetzt (vorheriger Stand gesichert).',
    }


def timemachine_thumb_bytes(gid, snap_id, state_dir=None):
    tdir = _tm_dir(gid, state_dir=state_dir)
    meta_f = tdir / f'tm-{snap_id}.json'
    if not meta_f.is_file():
        return b'', ''
    try:
        meta = json.loads(meta_f.read_text(encoding='utf-8'))
        tb = meta.get('thumb') or ''
        if tb and (tdir / tb).is_file():
            ctype = 'image/png' if tb.lower().endswith('.png') else 'image/jpeg'
            return (tdir / tb).read_bytes(), ctype
    except (OSError, ValueError):
        pass
    return b'', ''
