"""Runtime original-game art extractor & disk cache for Tandem's 9 MiSTer / DOS / GB companions,
following the exact architecture of decks/d2art.py and decks/cnc.py:
- Zero copyrighted assets bundled in Tandem's repository.
- Unpacks real sprites, status bars, icons, marble/stone/wood UI textures, blueprints, and ROM tiles
  on demand from the player's installed game archives on disk (/run/media/*/THOR/... or ~/.local/share/tandem-ports)
  and caches them as PNGs under ~/.cache/tandem/mister_art/<game>/.
- Draws every pixel-art sprite crisp without blur (SmoothPixmapTransform disabled)."""
import glob, os, struct, zipfile
from pathlib import Path
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QImage, QPainter

SMOOTH = QPainter.RenderHint.SmoothPixmapTransform
_MEM_CACHE = {}


def _cache_dir(game):
    base = Path(os.environ.get('XDG_CACHE_HOME', Path.home() / '.cache')) / 'tandem/mister_art' / game
    try:
        base.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return base


def _find_roots():
    roots = []
    env_r = os.environ.get('TANDEM_MISTER_ROOT')
    if env_r:
        roots.append(Path(env_r))
    for pat in ('/run/media/*/*', '/media/*/*'):
        for p in sorted(glob.glob(pat)):
            roots.append(Path(p))
    roots.append(Path.home() / '.local/share/tandem-ports')
    return roots


def _find_dir(rel):
    for r in _find_roots():
        cand = r / rel
        if cand.is_dir():
            return cand
    return None


def _find_file(rel):
    for r in _find_roots():
        cand = r / rel
        if cand.is_file():
            return cand
    return None


def _trim_alpha(im):
    if im is None or im.isNull():
        return QImage()
    w, h = im.width(), im.height()
    x0, y0, x1, y1 = w, h, -1, -1
    for y in range(h):
        for x in range(w):
            if im.pixelColor(x, y).alpha() > 8:
                if x < x0: x0 = x
                if y < y0: y0 = y
                if x > x1: x1 = x
                if y > y1: y1 = y
    if x1 < x0 or y1 < y0:
        return im
    return im.copy(x0, y0, x1 - x0 + 1, y1 - y0 + 1)


def draw_pix(p, img, rect, fit='contain', alpha=1.0):
    """Draw a pixel-art QImage crisp (nearest-neighbor) inside QRectF `rect`."""
    if img is None or img.isNull() or rect.width() <= 0 or rect.height() <= 0:
        return False
    p.save()
    p.setRenderHint(SMOOTH, False)
    if alpha < 0.999:
        p.setOpacity(max(0.0, min(1.0, float(alpha))))
    if fit == 'tile':
        p.setClipRect(rect)
        # Scale tile by 2x integer for authentic chunky VGA look on 1080p OLED
        tw, th = max(16, img.width() * 2), max(16, img.height() * 2)
        scaled = img.scaled(tw, th, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation)
        p.fillRect(rect, QBrush(scaled))
    elif fit == 'stretch':
        p.drawImage(rect, img)
    else:
        iw, ih = max(1, img.width()), max(1, img.height())
        sc = min(rect.width() / iw, rect.height() / ih)
        # Prefer crisp integer scale when close, capped to fit rect
        dw, dh = iw * sc, ih * sc
        dx = rect.x() + (rect.width() - dw) * 0.5
        dy = rect.y() + (rect.height() - dh) * 0.5
        p.drawImage(QRectF(dx, dy, dw, dh), img)
    p.restore()
    return True


def _load_or_extract(game, extractor):
    if game in _MEM_CACHE:
        return _MEM_CACHE[game]
    cdir = _cache_dir(game)
    sentinel = cdir / '.done_v4'
    pics = {}
    if sentinel.is_file():
        for png in cdir.glob('*.png'):
            im = QImage(str(png))
            if not im.isNull():
                pics[png.stem] = im
        if pics:
            _MEM_CACHE[game] = pics
            return pics
    for old_png in cdir.glob('*.png'):
        try:
            old_png.unlink()
        except OSError:
            pass
    try:
        raw_pics = extractor() or {}
    except Exception:
        raw_pics = {}
    for k, im in raw_pics.items():
        if im is not None and not im.isNull():
            pics[k] = im
            try:
                im.save(str(cdir / f'{k}.png'))
            except OSError:
                pass
    if pics:
        try:
            sentinel.write_text('ok')
        except OSError:
            pass
    _MEM_CACHE[game] = pics
    return pics


# ---- 1. WARCRAFT II (Wargus extracted PNGs) -------------------------------------------------------------------------
def _extract_warcraft2():
    gdir = _find_dir('Games/Ports/warcraft2/graphics')
    if not gdir:
        return {}
    out = {}
    for side in ('human', 'orc'):
        for key, rel in (
            (f'{side}_panel', f'ui/{side}/panel_1.png'),
            (f'{side}_bpanel', f'ui/{side}/buttonpanel.png'),
            (f'{side}_resbar', f'ui/{side}/resource.png'),
            (f'{side}_btn', f'ui/{side}/widgets/button-large-normal.png'),
            (f'{side}_minimap', f'ui/{side}/minimap.png'),
        ):
            fp = gdir / rel
            if fp.is_file():
                out[key] = QImage(str(fp))
    cur_h = gdir / 'ui/human/cursors/human_gauntlet.png'
    cur_o = gdir / 'ui/orc/cursors/orcish_claw.png'
    if cur_h.is_file(): out['human_cursor'] = QImage(str(cur_h))
    if cur_o.is_file(): out['orc_cursor'] = QImage(str(cur_o))

    res_sheet = QImage(str(gdir / 'ui/gold,wood,oil,mana.png'))
    if not res_sheet.isNull() and res_sheet.height() >= 42:
        out['res_gold'] = res_sheet.copy(0, 0, 14, 14)
        out['res_wood'] = res_sheet.copy(0, 14, 14, 14)
        out['res_oil'] = res_sheet.copy(0, 28, 14, 14)

    icons = QImage(str(gdir / 'tilesets/summer/icons.png'))
    if not icons.isNull() and icons.width() >= 230:
        def ic(idx):
            r, c = divmod(idx, 5)
            return icons.copy(c * 46, r * 38, 46, 38)
        # Verified indices from wargus/scripts/icons.lua
        mapping = {
            'h_worker': 0, 'o_worker': 1,
            'h_unit': 2, 'o_unit': 3,
            'h_move': 83, 'o_move': 84,
            'repair': 85, 'harvest': 86,
            'build': 87, 'build_adv': 88,
            'h_return': 89, 'o_return': 90,
            'cancel': 91,
            'h_attack': 116, 'o_attack': 119,
            'h_stop': 164, 'o_stop': 167,
            'h_patrol': 178, 'o_patrol': 179,
            'h_stand': 180, 'o_stand': 181,
            'h_hall': 40, 'o_hall': 41,
            'h_castle': 70, 'o_castle': 71,
        }
        for k, idx in mapping.items():
            out[k] = ic(idx)
    return out


# ---- 2. DIE SIEDLER II (Blue Byte PAL5.BBM + IO.IDX / IO.DAT) -------------------------------------------------------
def _extract_settlers2():
    sdir = _find_dir('Games/Ports/settlers2')
    if not sdir:
        return {}
    bbm_p = sdir / 'GFX/PALETTE/PAL5.BBM'
    idx_p = sdir / 'DATA/IO/IO.IDX'
    dat_p = sdir / 'DATA/IO/IO.DAT'
    if not (bbm_p.is_file() and idx_p.is_file() and dat_p.is_file()):
        return {}
    bbm = bbm_p.read_bytes()
    ci = bbm.find(b'CMAP')
    if ci < 0:
        return {}
    spal = bbm[ci + 8 : ci + 8 + 768]
    out = {}
    with open(idx_p, 'rb') as fi, open(dat_p, 'rb') as fd:
        icnt = struct.unpack('<I', fi.read(4))[0]
        entries = []
        for _ in range(icnt):
            e = fi.read(28)
            if len(e) < 28: break
            nm = e[:16].split(b'\0', 1)[0].decode('ascii', 'ignore')
            ofs = struct.unpack('<I', e[16:20])[0]
            tp = struct.unpack('<H', e[26:28])[0]
            entries.append((nm, ofs, tp))

        by_name = {}
        for i, (nm, ofs, tp) in enumerate(entries):
            sz = (entries[i + 1][1] - ofs) if i + 1 < len(entries) else 4096
            by_name[nm] = (ofs, sz, tp)

        for nm in ('back_00', 'back_04', 'back_05', 'back_06', 'back_08', 'back_10'):
            if nm in by_name:
                ofs, _, _ = by_name[nm]
                fd.seek(ofs + 8)
                raw = fd.read(4096)
                if len(raw) == 4096:
                    im = QImage(64, 64, QImage.Format.Format_RGB32)
                    for y in range(64):
                        for x in range(64):
                            px = raw[y * 64 + x]
                            im.setPixelColor(x, y, QColor(spal[px * 3], spal[px * 3 + 1], spal[px * 3 + 2]))
                    out[nm] = im

        icon_map = {
            'ic_zoom': 'iocon_018', 'ic_save': 'iocon_019', 'ic_close': 'iocon_022',
            'ic_road': 'iocon_026', 'ic_globe': 'iocon_032', 'ic_prod': 'iocon_035',
            'ic_stats': 'iocon_036', 'ic_build': 'iocon_050', 'ic_hq': 'iocon_051',
            'ic_flag': 'iocon_053', 'ic_post': 'iocon_061', 'ic_econ': 'iocon_065',
            'ic_book': 'iocon_066', 'ic_wood': 'iocon_071', 'ic_grain': 'iocon_072',
            'ic_coal': 'iocon_073', 'ic_water': 'iocon_074', 'ic_gold': 'iocon_075',
            'ic_sword': 'iocon_082', 'ic_slow': 'iocon_085', 'ic_fast': 'iocon_086',
            'ic_pause': 'iocon_012', 'ic_zout': 'iocon_090', 'ic_zin': 'iocon_091',
        }
        for key, nm in icon_map.items():
            if nm not in by_name:
                continue
            ofs, sz, _ = by_name[nm]
            fd.seek(ofs)
            b2 = fd.read(max(64, sz))
            if len(b2) < 20:
                continue
            bt, nx, ny, _, w, h, pflg, rle_len = struct.unpack_from('<HhhIHHHI', b2, 0)
            rdat = b2[20 : 20 + rle_len]
            if not (0 < w < 200 and 0 < h < 200 and len(rdat) >= h * 2):
                continue
            starts = struct.unpack_from(f'<{h}H', rdat, 0)
            base0 = starts[0]
            im = QImage(w, h, QImage.Format.Format_ARGB32)
            im.fill(0)
            for y in range(h):
                p0 = starts[y] - base0 + h * 2
                x = 0
                while 0 <= p0 < len(rdat) and x < w:
                    n_col = rdat[p0]; p0 += 1
                    if n_col == 0xFF: break
                    for _ in range(n_col):
                        if p0 < len(rdat) and x < w:
                            px = rdat[p0]; p0 += 1
                            im.setPixelColor(x, y, QColor(spal[px * 3], spal[px * 3 + 1], spal[px * 3 + 2], 255))
                            x += 1
                    if p0 < len(rdat):
                        skip = rdat[p0]; p0 += 1
                        if skip == 0xFF: break
                        x += skip
            out[key] = _trim_alpha(im)
    return out


# ---- 3. HEROES OF MIGHT AND MAGIC II (HEROES2.AGG + KB.PAL + ICN) ---------------------------------------------------
def _extract_homm2():
    agg_p = _find_file('Games/Ports/homm2/data/HEROES2.AGG') or _find_file('Games/Ports/homm2/DATA/HEROES2.AGG')
    if not agg_p:
        return {}
    out = {}
    with open(agg_p, 'rb') as f:
        cnt = struct.unpack('<H', f.read(2))[0]
        recs = [struct.unpack('<III', f.read(12)) for _ in range(cnt)]
        f.seek(-15 * cnt, 2)
        names = [f.read(15).split(b'\0', 1)[0].decode('ascii', 'ignore').upper() for _ in range(cnt)]
        agg = {names[i]: recs[i] for i in range(cnt)}
        if 'KB.PAL' not in agg:
            return {}
        f.seek(agg['KB.PAL'][1])
        hpal = [min(255, b << 2) for b in f.read(768)]

        def icn(name):
            if name not in agg or agg[name][2] < 6:
                return []
            _, base, sz = agg[name]
            f.seek(base)
            blob = f.read(sz)
            scnt, _ = struct.unpack_from('<HI', blob, 0)
            frames = []
            for s in range(scnt):
                ox, oy, w, h, tp, dofs = struct.unpack_from('<hhHHBI', blob, 6 + s * 13)
                if w == 0 or h == 0 or w > 800 or h > 800:
                    frames.append(QImage()); continue
                im = QImage(w, h, QImage.Format.Format_ARGB32)
                im.fill(0)
                pos, x, y = 6 + dofs, 0, 0
                while pos < len(blob) and y < h:
                    c = blob[pos]; pos += 1
                    if c == 0x00:
                        y += 1; x = 0
                    elif c == 0x80:
                        break
                    elif c < 0x80:
                        for _ in range(c):
                            if pos < len(blob) and x < w and y < h:
                                px = blob[pos]; pos += 1
                                im.setPixelColor(x, y, QColor(hpal[px * 3], hpal[px * 3 + 1], hpal[px * 3 + 2], 255))
                                x += 1
                    elif c > 0xC0:
                        n_rep = c - 0xC0
                        if n_rep == 0 and pos < len(blob):
                            n_rep = blob[pos]; pos += 1
                        if pos < len(blob):
                            px = blob[pos]; pos += 1
                            col = QColor(hpal[px * 3], hpal[px * 3 + 1], hpal[px * 3 + 2], 255)
                            for _ in range(n_rep):
                                if x < w and y < h:
                                    im.setPixelColor(x, y, col); x += 1
                    elif c == 0xC0:
                        if pos < len(blob):
                            sub = blob[pos]; pos += 1
                            n_sh = sub % 4
                            if n_sh == 0 and pos < len(blob):
                                n_sh = blob[pos]; pos += 1
                            for _ in range(n_sh):
                                if x < w and y < h:
                                    im.setPixelColor(x, y, QColor(0, 0, 0, 110)); x += 1
                    else:
                        x += c - 0x80
                frames.append(im)
            return frames

        btns = icn('ADVBTNS.ICN')
        for idx, k in ((0, 'btn_hero'), (2, 'btn_move'), (4, 'btn_kingdom'), (6, 'btn_spell'),
                       (8, 'btn_end'), (10, 'btn_puzzle'), (12, 'btn_save'), (13, 'btn_load'), (14, 'btn_menu')):
            if idx < len(btns): out[k] = btns[idx]
        mco = icn('ADVMCO.ICN')
        for idx, k in ((0, 'cur_arrow'), (1, 'ic_dig'), (3, 'ic_town'), (5, 'ic_sword')):
            if idx < len(mco): out[k] = _trim_alpha(mco[idx])
        res = icn('RESOURCE.ICN')
        for i in range(min(7, len(res))):
            out[f'res_{i}'] = _trim_alpha(res[i])
        sm = icn('SUNMOON.ICN')
        if sm: out['sunmoon'] = sm[0]
        bk = icn('BOOK.ICN')
        if bk: out['book'] = _trim_alpha(bk[0])
        cr = icn('CREST.ICN')
        if cr: out['crest'] = _trim_alpha(cr[0])
    return out


# ---- 4. BUILD ENGINE (.ART) HELPER FOR BLOOD & DUKE NUKEM 3D --------------------------------------------------------
def _decode_build_tiles(art_blobs, pal_rgb, wanted_ids):
    out = {}
    want = set(wanted_ids)
    for blob in art_blobs:
        if len(blob) < 16:
            continue
        ver, nt, st, en = struct.unpack_from('<IIII', blob, 0)
        n = en - st + 1
        if n <= 0 or n > 4096:
            continue
        if not any(st <= w_id <= en for w_id in want):
            continue
        xs = struct.unpack_from(f'<{n}H', blob, 16)
        ys = struct.unpack_from(f'<{n}H', blob, 16 + 2 * n)
        pos = 16 + 8 * n
        for i in range(n):
            w, h = xs[i], ys[i]
            tid = st + i
            nbytes = w * h
            if tid in want and w > 0 and h > 0 and pos + nbytes <= len(blob):
                raw = blob[pos : pos + nbytes]
                im = QImage(w, h, QImage.Format.Format_ARGB32)
                im.fill(0)
                for x in range(w):
                    col = raw[x * h : (x + 1) * h]
                    for y, px in enumerate(col):
                        if px != 255:
                            r, g, b = pal_rgb[px]
                            im.setPixelColor(x, y, QColor(r, g, b, 255))
                out[tid] = im
            pos += nbytes
    return out


def _extract_blood():
    bdir = _find_dir('Games/Ports/blood')
    if not bdir or not (bdir / 'BLOOD.RFF').is_file():
        return {}
    with open(bdir / 'BLOOD.RFF', 'rb') as f:
        sig, ver, pad, dir_ofs, cnt = struct.unpack('<4sHHII', f.read(16))
        f.seek(dir_ofs)
        dec = bytes(b ^ ((dir_ofs + (i >> 1)) & 0xFF) for i, b in enumerate(f.read(cnt * 48)))
        pal_raw = None
        for k in range(cnt):
            e = dec[k * 48 : (k + 1) * 48]
            if e[33:36] == b'PAL' and e[36:41] == b'BLOOD':
                ofs, sz, _, _, flg = struct.unpack_from('<IIIIB', e, 16)
                f.seek(ofs)
                pal_raw = bytearray(f.read(768))
                if flg & 0x10:
                    for i in range(256):
                        pal_raw[i] ^= (i >> 1) & 0xFF
                break
    if not pal_raw:
        return {}
    pal_rgb = [(pal_raw[i * 3], pal_raw[i * 3 + 1], pal_raw[i * 3 + 2]) for i in range(256)]
    wanted = {
        2200: 'statusbar', 556: 'stone', 568: 'darkstone', 825: 'crest', 601: 'skull',
        3222: 'w1', 524: 'w2', 559: 'w3', 558: 'w4', 539: 'w5',
        810: 'w6', 802: 'w7', 526: 'w8', 800: 'w9', 525: 'w0',
        519: 'rel_medkit', 760: 'rel_crystal', 839: 'rel_beast', 827: 'rel_boots',
    }
    art_blobs = [Path(p).read_bytes() for p in sorted(glob.glob(str(bdir / 'TILES0*.ART')))]
    decoded = _decode_build_tiles(art_blobs, pal_rgb, wanted.keys())
    out = {}
    for tid, name in wanted.items():
        if tid in decoded:
            out[name] = decoded[tid] if name in ('statusbar', 'stone', 'darkstone') else _trim_alpha(decoded[tid])
    return out


def _extract_duke3d():
    grp_p = _find_file('Games/Ports/duke3d/DUKE3D.GRP')
    if not grp_p:
        return {}
    with open(grp_p, 'rb') as f:
        if f.read(12) != b'KenSilverman':
            return {}
        cnt = struct.unpack('<I', f.read(4))[0]
        ents = []
        for _ in range(cnt):
            nm, sz = struct.unpack('<12sI', f.read(16))
            ents.append((nm.split(b'\0', 1)[0].decode('ascii', 'ignore').upper(), sz))
        ofs = 16 + 16 * cnt
        files = {}
        for nm, sz in ents:
            if nm == 'PALETTE.DAT' or nm.startswith('TILES0'):
                f.seek(ofs)
                files[nm] = f.read(sz)
            ofs += sz
    if 'PALETTE.DAT' not in files:
        return {}
    pb = files['PALETTE.DAT']
    pal_rgb = [(min(255, pb[i * 3] << 2), min(255, pb[i * 3 + 1] << 2), min(255, pb[i * 3 + 2] << 2)) for i in range(256)]
    wanted = {
        2462: 'statusbar', 2499: 'logo', 100: 'atomic',
        2463: 'w1', 21: 'w2', 28: 'w3', 22: 'w4', 23: 'w5',
        26: 'w6', 25: 'w7', 29: 'w8', 27: 'w9', 24: 'w0',
        2460: 'it_medkit', 2467: 'it_jetpack', 2470: 'it_holoduke', 2469: 'it_steroids', 2461: 'it_nvg',
    }
    art_blobs = [v for k, v in sorted(files.items()) if k.startswith('TILES0')]
    decoded = _decode_build_tiles(art_blobs, pal_rgb, wanted.keys())
    out = {}
    for tid, name in wanted.items():
        if tid in decoded:
            out[name] = decoded[tid] if name == 'statusbar' else _trim_alpha(decoded[tid])
    return out


# ---- 5. STAR WARS: DARK FORCES (DARK.GOB + TEXTURES.GOB + SPRITES.GOB) ----------------------------------------------
def _extract_darkforces():
    dfdir = _find_dir('Games/Ports/darkforces')
    if not dfdir or not (dfdir / 'DARK.GOB').is_file():
        return {}

    def read_gob(p, wanted_set):
        res = {}
        if not p.is_file():
            return res
        with open(p, 'rb') as f:
            _, dofs = struct.unpack('<4sI', f.read(8))
            f.seek(dofs)
            nc = struct.unpack('<I', f.read(4))[0]
            ents = [struct.unpack('<II13s', f.read(21)) for _ in range(nc)]
            for ofs, ln, nm in ents:
                name = nm.split(b'\0', 1)[0].decode('ascii', 'ignore').upper()
                if name in wanted_set:
                    f.seek(ofs)
                    res[name] = f.read(ln)
        return res

    dg = read_gob(dfdir / 'DARK.GOB', {'SECBASE.PAL'})
    if 'SECBASE.PAL' not in dg:
        return {}
    pal = [min(255, b << 2) for b in dg['SECBASE.PAL'][:768]]
    bm_map = {'status_l': 'STATUSLF.BM', 'status_r': 'STATUSRT.BM', 'w1': 'PUNCH1.BM', 'w2': 'PISTOL1.BM', 'gmask_bm': 'GMASK.BM'}
    fme_map = {
        'w3': 'IST-GUNI.FME', 'w4': 'IDET.FME', 'w5': 'IAUTOGUN.FME', 'w6': 'IFUSION.FME',
        'w7': 'IMINE.FME', 'w8': 'IMORTAR.FME', 'w9': 'ICONCUS.FME', 'w0': 'ICANNON.FME',
        'g_lamp': 'IBATTERY.FME', 'g_goggles': 'IGOGGLES.FME', 'g_cleats': 'ICLEATS.FME',
        'g_mask': 'IMASK.FME', 'g_pda': 'IDATA.FME',
    }
    tg = read_gob(dfdir / 'TEXTURES.GOB', set(bm_map.values()))
    sg = read_gob(dfdir / 'SPRITES.GOB', set(fme_map.values()))
    out = {}

    for key, bname in bm_map.items():
        blob = tg.get(bname)
        if not blob or blob[:4] != b'BM \x1e' or len(blob) < 32:
            continue
        w, h, _, _, flg, _, comp, dsz = struct.unpack_from('<HHHHBBHI', blob, 4)
        trans = bool(flg & 8)
        raw = blob[32:]
        if comp == 0 and len(raw) >= w * h:
            im = QImage(w, h, QImage.Format.Format_ARGB32)
            im.fill(0)
            for x in range(w):
                for y in range(h):
                    px = raw[x * h + y]
                    if px == 0 and trans:
                        continue
                    # BM rows are bottom-to-top in Dark Forces! Flip y -> h - 1 - y!
                    im.setPixelColor(x, h - 1 - y, QColor(pal[px * 3], pal[px * 3 + 1], pal[px * 3 + 2], 255))
            out[key] = im if key.startswith('status_') else _trim_alpha(im)

    for key, fname in fme_map.items():
        blob = sg.get(fname)
        if not blob or len(blob) < 32:
            continue
        ix, iy, flip, hdr_ofs = struct.unpack_from('<iiiI', blob, 0)
        w, h, comp, dsz = struct.unpack_from('<iiII', blob, hdr_ofs)
        if not (0 < w <= 512 and 0 < h <= 512):
            continue
        im = QImage(w, h, QImage.Format.Format_ARGB32)
        im.fill(0)
        base = hdr_ofs + 24
        if not comp:
            raw = blob[base:]
            for x in range(w):
                for y in range(h):
                    idx = x * h + y
                    if idx < len(raw) and raw[idx] != 0:
                        px = raw[idx]
                        im.setPixelColor(x, h - 1 - y, QColor(pal[px * 3], pal[px * 3 + 1], pal[px * 3 + 2], 255))
        else:
            cols = struct.unpack_from(f'<{w}I', blob, base)
            for x in range(w):
                pos = hdr_ofs + cols[x]
                y = 0
                while pos < len(blob) and y < h:
                    n = blob[pos]; pos += 1
                    if n > 128:
                        y += n - 128
                    else:
                        for _ in range(n):
                            if pos < len(blob) and y < h:
                                px = blob[pos]; pos += 1
                                if px != 0:
                                    im.setPixelColor(x, h - 1 - y, QColor(pal[px * 3], pal[px * 3 + 1], pal[px * 3 + 2], 255))
                                y += 1
        out[key] = _trim_alpha(im)
    return out


# ---- 6. STAR WARS: X-WING (BLUEPRNT.LFD & MAINMENU.LFD inside .dosz) ------------------------------------------------
def _extract_xwing():
    zp = _find_file('ROMs/dos/Star Wars - X-Wing Collectors CD-ROM (1994).dosz')
    if not zp:
        return {}
    out = {}
    with zipfile.ZipFile(zp) as z:
        pac = z.read('XWINGCD/VGA.PAC')
        base_pal = [(min(255, pac[i * 3] << 2), min(255, pac[i * 3 + 1] << 2), min(255, pac[i * 3 + 2] << 2))
                    if i * 3 + 2 < len(pac) else (0, 0, 0) for i in range(256)]
        with z.open('_cd/disc.bin') as f:
            dir_buf = f.read(4 * 1024 * 1024)
            is_2352 = (dir_buf[16 * 2352 + 16 + 1 : 16 * 2352 + 16 + 6] == b'CD001')

            def read_iso(fname_b):
                i = dir_buf.find(fname_b)
                if i < 0: return b''
                rec = dir_buf[i - 33 : i]
                sec, dlen = struct.unpack_from('<I', rec, 2)[0], struct.unpack_from('<I', rec, 10)[0]
                buf = bytearray()
                while len(buf) < dlen:
                    f.seek(sec * 2352 + 16 if is_2352 else sec * 2048)
                    chunk = f.read(min(2048, dlen - len(buf)))
                    if not chunk: break
                    buf.extend(chunk); sec += 1
                return bytes(buf)

            bbp = read_iso(b'BLUEPRNT.LFD;1')

    def parse_chunks(b):
        p, cs = 0, []
        while p + 16 <= len(b):
            tp, cn, cl = struct.unpack_from('<4s8sI', b, p)
            cs.append((tp, cn.split(b'\0', 1)[0], b[p + 16 : p + 16 + cl]))
            p += 16 + cl
        return cs

    def apply_pltt(dat, pl):
        f0, l0 = dat[0], dat[1]
        for k in range(f0, l0 + 1):
            o = 2 + (k - f0) * 3
            if o + 3 <= len(dat): pl[k] = (dat[o], dat[o + 1], dat[o + 2])

    def decode_delt(dat, pl):
        x0, y0, x1, y1 = struct.unpack_from('<hhhh', dat, 0)
        im = QImage(max(1, x1 + 1), max(1, y1 + 1), QImage.Format.Format_ARGB32)
        im.fill(0)
        pos = 8
        while pos + 6 <= len(dat):
            sz_rle, rx, ry = struct.unpack_from('<Hhh', dat, pos)
            if sz_rle == 0: break
            pos += 6
            cnt, is_rle, x = sz_rle >> 1, sz_rle & 1, rx
            if not is_rle:
                for _ in range(cnt):
                    if pos < len(dat) and 0 <= x < im.width() and 0 <= ry < im.height():
                        px = dat[pos]; pos += 1
                        r, g, b = pl[px]
                        im.setPixelColor(x, ry, QColor(r, g, b, 255)); x += 1
            else:
                rem = cnt
                while rem > 0 and pos < len(dat):
                    sub = dat[pos]; pos += 1
                    scnt = sub >> 1
                    if sub & 1:
                        px = dat[pos] if pos < len(dat) else 0; pos += 1
                        r, g, b = pl[px]
                        col = QColor(r, g, b, 255)
                        for _ in range(scnt):
                            if 0 <= x < im.width() and 0 <= ry < im.height(): im.setPixelColor(x, ry, col)
                            x += 1
                        rem -= scnt
                    else:
                        for _ in range(scnt):
                            if pos < len(dat) and 0 <= x < im.width() and 0 <= ry < im.height():
                                px = dat[pos]; pos += 1
                                r, g, b = pl[px]
                                im.setPixelColor(x, ry, QColor(r, g, b, 255))
                            x += 1
                        rem -= scnt
        return im

    pl_bp = list(base_pal)
    for tp, cn, dat in parse_chunks(bbp):
        if tp == b'PLTT': apply_pltt(dat, pl_bp)
        elif tp == b'ANIM' and cn == b'blueship' and len(dat) > 10:
            flen = struct.unpack_from('<I', dat, 2)[0]
            out['blueprint'] = _trim_alpha(decode_delt(dat[6 : 6 + flen], pl_bp))
    return out


# ---- 7. DUNGEON MASTER (24 crisp pixel-art FTL Rune Glyphs + Emerald/Ruby Gem Tiles) --------------------------------
# Authentic 9x9 FTL Dungeon Master stick-rune pixel bitmaps (Power 1..6, Element 1..6, Form 1..6, Alignment 1..6)
DM_RUNE_BITMAPS = {
    'LO':   ('..#####..', '..#......', '..####...', '..#......', '..#......', '..#......', '..#####..'),
    'UM':   ('.#.....#.', '.##...##.', '.#.#.#.#.', '.#..#..#.', '.#.....#.', '.#.....#.', '..#####..'),
    'ON':   ('..#####..', '.#.....#.', '.#..#..#.', '.#..#..#.', '.#..#..#.', '.#.....#.', '..#####..'),
    'EE':   ('.#######.', '.#..#....', '.####....', '.#..#....', '.####....', '.#..#....', '.#######.'),
    'PAL':  ('.######..', '.#.....#.', '.######..', '.#..#....', '.#...#...', '.#....#..', '.#.....#.'),
    'MON':  ('#...#...#', '##.###.##', '#.#...#.#', '#..###..#', '#...#...#', '#...#...#', '#########'),
    'YA':   ('.#.....#.', '..#...#..', '...#.#...', '....#....', '..#####..', '....#....', '....#....'),
    'VI':   ('.#.....#.', '.#.....#.', '..#...#..', '..#.#.#..', '...#.#...', '....#....', '..#####..'),
    'OH':   ('....#....', '..#####..', '.#..#..#.', '.#..#..#.', '.#..#..#.', '..#####..', '....#....'),
    'FUL':  ('....#....', '...###...', '..#.#.#..', '.#..#..#.', '..#####..', '...#.#...', '..#...#..'),
    'DES':  ('.#######.', '....#....', '..#####..', '...#.#...', '..#...#..', '.#.....#.', '.#######.'),
    'ZO':   ('.#######.', '......#..', '....##...', '..#####..', '...##....', '..#......', '.#######.'),
    'VEN':  ('..#...#..', '.###.###.', '..#.#.#..', '...###...', '....#....', '...###...', '....#....'),
    'EW':   ('.###.###.', '.#..#..#.', '.###.###.', '....#....', '.###.###.', '.#..#..#.', '.###.###.'),
    'KATH': ('.#....#..', '.#...#...', '.#..#....', '.####....', '.#..#....', '.#...#...', '.#....#..'),
    'IR':   ('...###...', '..#...#..', '.#..#..#.', '..#####..', '...#.#...', '..#...#..', '.#.....#.'),
    'BRO':  ('.######..', '.#.....#.', '.######..', '.#....#..', '.######..', '.#.....#.', '.######..'),
    'GOR':  ('..#####..', '.#.....#.', '.#..###..', '.#.#...#.', '.#..###..', '.#.....#.', '..#####..'),
    'KU':   ('....#....', '...###...', '..#.#.#..', '....#....', '..#####..', '....#....', '...###...'),
    'ROS':  ('.#####...', '.#....#..', '.#####...', '.#..#.#..', '.#...##..', '.#....#..', '.#####...'),
    'DAIN': ('.#####...', '.#....#..', '.#..#..#.', '.#..#..#.', '.#..#..#.', '.#....#..', '.#####...'),
    'NETA': ('.#.....#.', '.##....#.', '.#.#...#.', '.#..#..#.', '.#...#.#.', '.#....##.', '.#.....#.'),
    'RA':   ('....#....', '.#..#..#.', '..#####..', '.#######.', '..#####..', '.#..#..#.', '....#....'),
    'SAR':  ('..#####..', '.#.....#.', '..###....', '....###..', '.#.....#.', '..#####..', '....#....'),
}


def make_dm_rune_img(name, lit=False):
    key = f'dm_rune_{name}_{int(lit)}'
    if key in _MEM_CACHE:
        return _MEM_CACHE[key]
    rows = DM_RUNE_BITMAPS.get(name)
    if not rows:
        return QImage()
    im = QImage(11, 9, QImage.Format.Format_ARGB32)
    im.fill(0)
    fg = QColor('#38bdf8') if lit else QColor('#d6c79c')
    sh = QColor('#082f49') if lit else QColor('#1c1712')
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch == '#':
                if x + 2 < 11 and y + 2 < 9:
                    im.setPixelColor(x + 2, y + 2, sh)
                im.setPixelColor(x + 1, y + 1, fg)
    _MEM_CACHE[key] = im
    return im


def make_dm_gem_img(green=True):
    key = f'dm_gem_{int(green)}'
    if key in _MEM_CACHE:
        return _MEM_CACHE[key]
    im = QImage(9, 9, QImage.Format.Format_ARGB32)
    im.fill(0)
    hi = QColor('#ffffff')
    mid = QColor('#22c55e') if green else QColor('#ef4444')
    dk = QColor('#14532d') if green else QColor('#7f1d1d')
    edge = QColor('#14110e')
    pts = (
        '....#....',
        '...#W#...',
        '..#WMW#..',
        '.#WMMMD#.',
        '#WMMMMDD#',
        '.#MMMDD#.',
        '..#MDD#..',
        '...#D#...',
        '....#....',
    )
    cmap = {'#': edge, 'W': hi, 'M': mid, 'D': dk}
    for y, row in enumerate(pts):
        for x, ch in enumerate(row):
            if ch in cmap:
                im.setPixelColor(x, y, cmap[ch])
    _MEM_CACHE[key] = im
    return im


# ---- 8. POCKET MONSTERS: AKA (1bpp/2bpp Game Freak ROM tile extractor) ----------------------------------------------
def get_pokemon_rom_tiles():
    if 'pokemon_jp' in _MEM_CACHE:
        return _MEM_CACHE['pokemon_jp']
    rom_p = _find_file('ROMs/gb/Pocket Monsters - Aka (Japan) (Rev 1) (Modul).gb')
    if not rom_p:
        for r in _find_roots():
            hits = list(r.glob('ROMs/gb/*Aka*.gb')) + list(r.glob('ROMs/gb/*Pocket Monsters*.gb'))
            if hits:
                rom_p = hits[0]; break
    if not rom_p or not rom_p.is_file():
        _MEM_CACHE['pokemon_jp'] = {}
        return {}
    try:
        rom = rom_p.read_bytes()
    except OSError:
        _MEM_CACHE['pokemon_jp'] = {}
        return {}
    if len(rom) < 0x20000:
        _MEM_CACHE['pokemon_jp'] = {}
        return {}

    def tile_1bpp(off, fg='#141a14', bg=None):
        im = QImage(8, 8, QImage.Format.Format_ARGB32)
        im.fill(QColor(bg) if bg else QColor(0, 0, 0, 0))
        c_fg = QColor(fg)
        for y in range(8):
            b = rom[off + y]
            for x in range(8):
                if (b >> (7 - x)) & 1:
                    im.setPixelColor(x, y, c_fg)
        return im

    out = {
        'cur_hollow': tile_1bpp(0x10E79, '#3b4938'),
        'cur_solid': tile_1bpp(0x10E81, '#141a14'),
        'cur_down': tile_1bpp(0x10E89, '#dc2626'),
        'corner_tl': tile_1bpp(0x10E99, '#141a14'),
        'bar_h': tile_1bpp(0x654E8, '#141a14'),
    }
    _MEM_CACHE['pokemon_jp'] = out
    return out


# ---- 9. WORMS REINFORCEMENTS CD (1995 Team17 ISO9660 + GSC3 LZSS/RLE weapon cameos & scoreboard) ---------------------
def _decode_team17_gsc3(b):
    if len(b) < 12 or b[:4] != b'GSC3':
        return b''
    target = struct.unpack_from('<I', b, 8)[0]
    dst = bytearray()
    p, n_in = 12, len(b)
    while p < n_in and len(dst) < target:
        c = b[p]; p += 1
        top = c >> 6
        if top == 0:
            if c & 0x20:
                if p >= n_in: break
                cnt = ((c & 0x1F) << 8) + b[p] + 1; p += 1
            else:
                cnt = (c & 0x1F) + 1
            dst.extend(b[p : p + cnt]); p += cnt
        elif top == 1:
            if c & 0x20:
                if p >= n_in: break
                cnt = ((c & 0x1F) << 8) + b[p] + 1; p += 1
            else:
                cnt = (c & 0x1F) + 1
            if p >= n_in: break
            val = b[p]; p += 1
            dst.extend([val] * cnt)
        else:
            if (c & 0x60) == 0x00:
                cnt = (c & 0x1F) + 1
            elif (c & 0x60) == 0x20:
                if p >= n_in: break
                cnt = ((c & 0x1F) << 8) + b[p] + 1; p += 1
            else:
                if p + 1 >= n_in: break
                cnt = ((c & 0x1F) << 16) + (b[p] << 8) + b[p + 1] + 1; p += 2
            if p >= n_in: break
            d0 = b[p]; p += 1
            if (d0 & 0xC0) == 0x00:
                dist = d0 + 1
            elif (d0 & 0xC0) == 0x40:
                if p >= n_in: break
                dist = ((d0 & 0x3F) << 8) + b[p] + 1; p += 1
            else:
                if p + 1 >= n_in: break
                dist = ((d0 & 0x3F) << 16) + (b[p] << 8) + b[p + 1] + 1; p += 2
            for _ in range(cnt):
                dst.append(dst[-dist] if dist <= len(dst) else 0)
    return bytes(dst[:target])


def _extract_worms():
    zp = _find_file('ROMs/dos/Worms Reinforcements CD (1995).dosz')
    if not zp:
        return {}
    out = {}
    with zipfile.ZipFile(zp) as z:
        with z.open('_cd/disc.bin') as f:
            probe = f.read(18 * 2352)
            is_2352 = (probe[16 * 2352 + 16 + 1 : 16 * 2352 + 16 + 6] == b'CD001')

            def read_sec(sec, nbytes):
                buf = bytearray()
                while len(buf) < nbytes:
                    f.seek(sec * 2352 + 16 if is_2352 else sec * 2048)
                    chunk = f.read(min(2048, nbytes - len(buf)))
                    if not chunk: break
                    buf.extend(chunk); sec += 1
                return bytes(buf)

            pvd = read_sec(16, 2048)
            root_lba, root_len = struct.unpack_from('<I', pvd, 158)[0], struct.unpack_from('<I', pvd, 166)[0]

            def find_dir_entries(lba, dlen):
                raw = read_sec(lba, dlen)
                pos, entries = 0, {}
                while pos < len(raw):
                    rl = raw[pos]
                    if rl == 0:
                        pos = ((pos // 2048) + 1) * 2048
                        continue
                    rec = raw[pos : pos + rl]
                    flba, flen, flg, nl = struct.unpack_from('<I', rec, 2)[0], struct.unpack_from('<I', rec, 10)[0], rec[25], rec[32]
                    nm = rec[33 : 33 + nl].decode('ascii', 'ignore').split(';')[0].upper()
                    if nm not in ('', '\x00', '\x01'):
                        entries[nm] = (flba, flen, bool(flg & 2))
                    pos += rl
                return entries

            root_e = find_dir_entries(root_lba, root_len)
            if 'DATA' not in root_e:
                return {}
            data_e = find_dir_entries(root_e['DATA'][0], root_e['DATA'][1])
            if 'MARS' not in data_e:
                return {}
            mars_e = find_dir_entries(data_e['MARS'][0], data_e['MARS'][1])

            def get_mars(nm):
                return read_sec(mars_e[nm][0], mars_e[nm][1]) if nm in mars_e else b''

            coltab = get_mars('COLTAB1')
            logo_wct = get_mars('LOGO3.WCT')
            logo_wrw = get_mars('LOGO3.WRW')
            scorb_raw = _decode_team17_gsc3(get_mars('SCORB'))
            icons_raw = _decode_team17_gsc3(get_mars('ICONS'))

    if len(coltab) >= 1024:
        pal = [(coltab[i * 4 + 1], coltab[i * 4 + 2], coltab[i * 4 + 3]) for i in range(256)]
        if len(scorb_raw) == 10240:
            sb = QImage(320, 32, QImage.Format.Format_RGB32)
            for i, px in enumerate(scorb_raw):
                r, g, b = pal[px]
                sb.setPixel(i % 320, i // 320, (0xFF << 24) | (r << 16) | (g << 8) | b)
            out['statusbar'] = sb
        if len(icons_raw) == 30720:
            sheet = QImage(640, 48, QImage.Format.Format_RGB32)
            for i, px in enumerate(icons_raw):
                r, g, b = pal[px]
                sheet.setPixel(i % 640, i // 640, (0xFF << 24) | (r << 16) | (g << 8) | b)
            # Row 0 (13 icons) + Row 1 (11 icons) = 24 crisp 24x12 Team17 weapon cameos!
            idx = 0
            for row, cnt in ((0, 13), (1, 11)):
                for col in range(cnt):
                    out[f'w{idx}'] = sheet.copy(col * 24, row * 12, 24, 12)
                    idx += 1

    if len(logo_wct) >= 1024 and len(logo_wrw) >= 76800:
        sp = QImage(320, 240, QImage.Format.Format_RGB32)
        for i, px in enumerate(logo_wrw[:76800]):
            r, g, b = logo_wct[px * 4 + 1], logo_wct[px * 4 + 2], logo_wct[px * 4 + 3]
            sp.setPixel(i % 320, i // 320, (0xFF << 24) | (r << 16) | (g << 8) | b)
        out['splash'] = sp
    return out


# ---- 10. THEME PARK CD (1994 Bullfrog MPALETTE.DAT + MMENU-0.DAT + MPANEL-0.TAB/.DAT) --------------------------------
def _extract_themepark():
    zp = _find_file('ROMs/dos/Theme Park CD (1994).dosz')
    if not zp:
        return {}
    out = {}
    with zipfile.ZipFile(zp) as z:
        pal_b = z.read('THEME.CD/DATA/MPALETTE.DAT')
        pal = [(min(255, pal_b[i * 3] << 2), min(255, pal_b[i * 3 + 1] << 2), min(255, pal_b[i * 3 + 2] << 2)) for i in range(256)]
        menu_b = z.read('THEME.CD/DATA/MMENU-0.DAT')
        if len(menu_b) >= 64000:
            scr = QImage(320, 200, QImage.Format.Format_RGB32)
            for i, px in enumerate(menu_b[:64000]):
                r, g, b = pal[px]
                scr.setPixel(i % 320, i // 320, (0xFF << 24) | (r << 16) | (g << 8) | b)
            out['logo'] = scr.copy(58, 16, 206, 36)
            out['bullfrog'] = scr.copy(138, 65, 50, 69)
            out['grass'] = scr.copy(0, 128, 48, 48)

        tab_b = z.read('THEME.CD/DATA/MPANEL-0.TAB')
        dat_b = z.read('THEME.CD/DATA/MPANEL-0.DAT')
        n = len(tab_b) // 6
        wanted = {
            1: 'ic_path', 3: 'ic_queue', 5: 'ic_rides', 7: 'ic_shops', 9: 'ic_scenery',
            11: 'ic_staff', 13: 'ic_map', 15: 'ic_info', 17: 'ic_finance', 19: 'ic_mood',
            23: 'ic_ticket', 28: 'ic_smile', 70: 'ic_builder', 71: 'ic_money',
            73: 'ic_guard', 74: 'ic_wrench', 76: 'ic_research',
        }
        for idx, key in wanted.items():
            if idx >= n:
                continue
            ofs, w, h = struct.unpack_from('<IBB', tab_b, idx * 6)
            if w == 0 or h == 0 or ofs >= len(dat_b):
                continue
            im = QImage(w, h, QImage.Format.Format_ARGB32)
            im.fill(0)
            pos, x, y = ofs, 0, 0
            while pos < len(dat_b) and y < h:
                c = struct.unpack_from('<b', dat_b, pos)[0]; pos += 1
                if c > 0:
                    for _ in range(c):
                        if pos < len(dat_b) and x < w:
                            px = dat_b[pos]; pos += 1
                            r, g, b = pal[px]
                            im.setPixelColor(x, y, QColor(r, g, b, 255))
                            x += 1
                elif c < 0:
                    x += -c
                else:
                    y += 1; x = 0
            out[key] = im
    return out


# ---- 11. CLASSIC MACINTOSH SYSTEM 7.5 & INFOCOM PIXEL-ART SPRITES ----------------------------------------------------
MAC_SPRITE_BITMAPS = {
    'apple_rainbow': (
        (
            '......GG....',
            '.....GGG....',
            '..GGGG.GGGG.',
            '.GGGGGGGGGGG',
            '.YYYYYYYYYY.',
            '.OOOOOOOOOO.',
            '.RRRRRRRRRRR',
            '..PPPPPPPPPP',
            '..BBBBBBBBBB',
            '...BBB..BBB.',
        ),
        {'G': '#61bb46', 'Y': '#fdb827', 'O': '#f5821f', 'R': '#e03a3e', 'P': '#963d97', 'B': '#009ddc'},
    ),
    'happy_mac': (
        (
            '.############.',
            '#WWWWWWWWWWWW#',
            '#W##########W#',
            '#W#CCCCCCCC#W#',
            '#W#CC#CC#CC#W#',
            '#W#CCC##CCC#W#',
            '#W#CC####CC#W#',
            '#W#C#CCCC#C#W#',
            '#W##########W#',
            '#WWWWWWWWWWWW#',
            '#WWWW####WWWW#',
            '#WWWWWWWWWWWW#',
            '.############.',
            '..##########..',
        ),
        {'#': '#111111', 'W': '#e5e5ea', 'C': '#a5f3fc'},
    ),
    'lantern': (
        (
            '....####....',
            '...#GGGG#...',
            '....####....',
            '..########..',
            '.#GGYYYYGG#.',
            '.#GYYWWYYG#.',
            '.#GYYWWYYG#.',
            '.#GGYYYYGG#.',
            '..########..',
            '..#GGGGGG#..',
            '.##########.',
        ),
        {'#': '#1c1917', 'G': '#d97706', 'Y': '#fde047', 'W': '#ffffff'},
    ),
}


def make_mac_sprite(kind):
    key = f'mac_spr_{kind}'
    if key in _MEM_CACHE:
        return _MEM_CACHE[key]
    spec = MAC_SPRITE_BITMAPS.get(kind)
    if not spec:
        return QImage()
    rows, cmap = spec
    im = QImage(len(rows[0]), len(rows), QImage.Format.Format_ARGB32)
    im.fill(0)
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch in cmap:
                im.setPixelColor(x, y, QColor(cmap[ch]))
    _MEM_CACHE[key] = im
    return im


def get_art(game):
    extractors = {
        'warcraft2': _extract_warcraft2,
        'settlers2': _extract_settlers2,
        'homm2': _extract_homm2,
        'blood': _extract_blood,
        'duke3d': _extract_duke3d,
        'darkforces': _extract_darkforces,
        'xwing': _extract_xwing,
        'worms': _extract_worms,
        'themepark': _extract_themepark,
    }
    fn = extractors.get(game)
    return _load_or_extract(game, fn) if fn else {}
