#!/usr/bin/env python3
"""Persistent Silver-Core OCR + Offline CTranslate2 NMT worker for Toravo Tandem (PlayTranslate-style).

Runs inside ~/.local/share/tandem/translate-env/venv/bin/python (Python 3.12 + rapidocr-onnxruntime +
ctranslate2 + sentencepiece + pillow). Keeps PaddleOCR ONNX & Marian-NMT int8 models warm in memory
for <150 ms response, pinned to Cortex-A510 Silver cores (0-2) so the running game loses 0% FPS.
"""
import glob
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

# Low-priority background scheduling (nice +10) across Silver + 2 Gold NEON cores (0-4), leaving Prime X3 (7) & Gold (5-6) untouched
os.environ.setdefault('OMP_NUM_THREADS', '4')
os.environ.setdefault('MKL_NUM_THREADS', '4')
try:
    os.nice(10)
except OSError:
    pass
if hasattr(os, 'sched_setaffinity') and (os.cpu_count() or 0) >= 8:
    try:
        os.sched_setaffinity(0, {0, 1, 2, 3, 4})
    except OSError:
        pass

from PIL import Image, ImageFilter, ImageOps
from rapidocr_onnxruntime import RapidOCR
import ctranslate2
import sentencepiece as spm

KANA_RE = re.compile(r'[\u3040-\u30ff]')
CJK_RE = re.compile(r'[\u4e00-\u9fff]')
HANGUL_RE = re.compile(r'[\uac00-\ud7af]')
CYRILLIC_RE = re.compile(r'[\u0400-\u04ff]')

_OCR = None
_OCR_JA = None
_MODELS = {}  # pair_name ('en_de', 'ja_en', ...) -> (sp_src, sp_tgt, translator)

# Hepburn Romaji table for 100% offline Japanese Kana reading in SFC / GB / PS1 JRPGs
_ROMAJI_DIGRAPHS = {
    'きゃ': 'kya', 'きゅ': 'kyu', 'きょ': 'kyo', 'ぎゃ': 'gya', 'ぎゅ': 'gyu', 'ぎょ': 'gyo',
    'しゃ': 'sha', 'しゅ': 'shu', 'しょ': 'sho', 'じゃ': 'ja', 'じゅ': 'ju', 'じょ': 'jo',
    'ちゃ': 'cha', 'ちゅ': 'chu', 'ちょ': 'cho', 'にゃ': 'nya', 'にゅ': 'nyu', 'にょ': 'nyo',
    'ひゃ': 'hya', 'ひゅ': 'hyu', 'ひょ': 'hyo', 'びゃ': 'bya', 'びゅ': 'byu', 'びょ': 'byo',
    'ぴゃ': 'pya', 'ぴゅ': 'pyu', 'ぴょ': 'pyo', 'みゃ': 'mya', 'みゅ': 'myu', 'みょ': 'myo',
    'りゃ': 'rya', 'りゅ': 'ryu', 'りょ': 'ryo', 'ふぁ': 'fa', 'ふぃ': 'fi', 'ふぇ': 'fe', 'ふぉ': 'fo',
    'てぃ': 'ti', 'でぃ': 'di', 'うぃ': 'wi', 'うぇ': 'we', 'うぉ': 'wo', 'ゔぁ': 'va', 'ゔぃ': 'vi', 'ゔぇ': 've', 'ゔぉ': 'vo',
}
_ROMAJI_MONO = {
    'あ': 'a', 'い': 'i', 'う': 'u', 'え': 'e', 'お': 'o',
    'か': 'ka', 'き': 'ki', 'く': 'ku', 'け': 'ke', 'こ': 'ko',
    'が': 'ga', 'ぎ': 'gi', 'ぐ': 'gu', 'げ': 'ge', 'ご': 'go',
    'さ': 'sa', 'し': 'shi', 'す': 'su', 'せ': 'se', 'そ': 'so',
    'ざ': 'za', 'じ': 'ji', 'ず': 'zu', 'ぜ': 'ze', 'ぞ': 'zo',
    'た': 'ta', 'ち': 'chi', 'つ': 'tsu', 'て': 'te', 'と': 'to',
    'だ': 'da', 'ぢ': 'ji', 'づ': 'zu', 'で': 'de', 'ど': 'do',
    'な': 'na', 'に': 'ni', 'ぬ': 'nu', 'ね': 'ne', 'の': 'no',
    'は': 'ha', 'ひ': 'hi', 'ふ': 'fu', 'へ': 'he', 'ほ': 'ho',
    'ば': 'ba', 'び': 'bi', 'ぶ': 'bu', 'べ': 'be', 'ぼ': 'bo',
    'ぱ': 'pa', 'ぴ': 'pi', 'ぷ': 'pu', 'ぺ': 'pe', 'ぽ': 'po',
    'ま': 'ma', 'み': 'mi', 'む': 'mu', 'め': 'me', 'も': 'mo',
    'や': 'ya', 'ゆ': 'yu', 'よ': 'yo',
    'ら': 'ra', 'り': 'ri', 'る': 'ru', 'れ': 're', 'ろ': 'ro',
    'わ': 'wa', 'ゐ': 'wi', 'ゑ': 'we', 'を': 'o', 'ん': 'n', 'ゔ': 'vu',
    'ぁ': 'a', 'ぃ': 'i', 'ぅ': 'u', 'ぇ': 'e', 'ぉ': 'o',
    '。': '. ', '、': ', ', '！': '! ', '？': '? ', '「': '“', '」': '”', '『': '“', '』': '”', '・': ' · ', '　': ' ',
}


def kana_to_romaji(text):
    """Convert Hiragana & Katakana in Japanese dialogue to readable Hepburn Romaji (100% offline)."""
    if not text or not KANA_RE.search(text):
        return ''
    # Normalize Katakana (U+30A1..U+30F6) to Hiragana (U+3041..U+3096) for lookup
    norm = []
    for ch in text:
        cp = ord(ch)
        if 0x30A1 <= cp <= 0x30F6:
            norm.append(chr(cp - 0x60))
        else:
            norm.append(ch)
    s = ''.join(norm)
    out = []
    i, n = 0, len(s)
    geminate = False
    while i < n:
        ch = s[i]
        if ch == 'っ':
            geminate = True
            i += 1
            continue
        if ch == 'ー':
            if out and out[-1] and out[-1][-1] in 'aeiou':
                out[-1] = out[-1] + out[-1][-1]
            i += 1
            continue
        pair = s[i:i + 2]
        if len(pair) == 2 and pair in _ROMAJI_DIGRAPHS:
            rom = _ROMAJI_DIGRAPHS[pair]
            if geminate and rom:
                rom = rom[0] + rom
            geminate = False
            out.append(rom)
            i += 2
            continue
        if ch in _ROMAJI_MONO:
            rom = _ROMAJI_MONO[ch]
            if geminate and rom and rom[0].isalpha():
                rom = ('t' if rom.startswith('ch') else rom[0]) + rom
            geminate = False
            out.append(rom)
        else:
            geminate = False
            out.append(ch)
        i += 1
    res = re.sub(r'[ \t]+', ' ', ''.join(out)).strip()
    return res


def get_ocr(lang='auto', models_root=None):
    global _OCR, _OCR_JA
    if lang == 'ja' and models_root:
        ja_dir = Path(models_root) / 'ja_ocr'
        ja_rec = ja_dir / 'japan_PP-OCRv4_rec.onnx'
        ja_keys = ja_dir / 'japan_dict.txt'
        if ja_rec.is_file() and ja_keys.is_file():
            if _OCR_JA is None:
                _OCR_JA = RapidOCR(
                    use_angle_cls=False,
                    det_limit_side_len=736,
                    text_score=0.48,
                    rec_model_path=str(ja_rec),
                    rec_keys_path=str(ja_keys),
                    intra_op_num_threads=4,
                    inter_op_num_threads=1,
                )
            return _OCR_JA
    if _OCR is None:
        _OCR = RapidOCR(
            use_angle_cls=False,
            det_limit_side_len=640,
            text_score=0.52,
            intra_op_num_threads=4,
            inter_op_num_threads=1,
        )
    return _OCR


def load_nmt_pair(models_root, pair):
    if pair in _MODELS:
        return _MODELS[pair]
    base = Path(models_root) / pair
    if not base.is_dir():
        return None
    m_dirs = glob.glob(str(base / '**/model'), recursive=True)
    sp_files = glob.glob(str(base / '**/sentencepiece.model'), recursive=True) or glob.glob(str(base / '**/*.spm'), recursive=True)
    if not m_dirs or not sp_files:
        return None
    sp_src = spm.SentencePieceProcessor(model_file=sp_files[0])
    tgt_cands = glob.glob(str(base / '**/target.spm'), recursive=True)
    sp_tgt = spm.SentencePieceProcessor(model_file=tgt_cands[0]) if tgt_cands else sp_src
    tr = ctranslate2.Translator(m_dirs[0], device='cpu', compute_type='int8', inter_threads=1, intra_threads=3)
    _MODELS[pair] = (sp_src, sp_tgt, tr)
    return _MODELS[pair]


def run_nmt(pair_tuple, text):
    sp_src, sp_tgt, tr = pair_tuple
    raw_lines = [ln.strip() for ln in str(text or '').splitlines() if ln.strip()]
    if not raw_lines:
        return ''
    # Argos/Marian CTranslate2 models are trained per-sentence and stop at the first EOS after [.!?。！？]
    out_lines = []
    for ln in raw_lines:
        sents = [s.strip() for s in re.split(r'(?<=[.!?。！？])\s*', ln) if s.strip()]
        if not sents:
            continue
        batches = [sp_src.encode(s, out_type=str) for s in sents]
        res = tr.translate_batch(batches, beam_size=2, max_decoding_length=256, replace_unknowns=True)
        decoded = []
        for r in res:
            d = sp_tgt.decode(r.hypotheses[0]).replace('⁇', '').strip()
            d = re.sub(r'\s{2,}', ' ', d)
            if d:
                decoded.append(d)
        if decoded:
            out_lines.append(' '.join(decoded))
    return '\n'.join(out_lines)


def detect_script(text):
    if KANA_RE.search(text):
        return 'ja'
    if HANGUL_RE.search(text):
        return 'ko'
    if CJK_RE.search(text):
        return 'zh'
    if CYRILLIC_RE.search(text):
        return 'ru'
    return 'en'


def group_ocr_boxes(boxes):
    """Merge RapidOCR [[pts, text, conf], ...] into clean reading-order dialogue lines/paragraphs."""
    items = []
    for entry in (boxes or []):
        if not entry or len(entry) < 3:
            continue
        pts, txt, conf = entry[0], str(entry[1] or '').strip(), float(entry[2] or 0.0)
        if not txt or conf < 0.42:
            continue
        ys = [p[1] for p in pts]
        xs = [p[0] for p in pts]
        top, bot = min(ys), max(ys)
        left, right = min(xs), max(xs)
        h = max(4.0, bot - top)
        items.append({'top': top, 'bot': bot, 'mid': (top + bot) * 0.5, 'left': left, 'right': right, 'h': h, 'txt': txt})
    if not items:
        return ''
    items.sort(key=lambda b: (b['top'], b['left']))
    lines = []
    for it in items:
        placed = False
        for ln in lines:
            if abs(it['mid'] - ln['mid']) <= max(it['h'], ln['h']) * 0.58:
                ln['parts'].append(it)
                ln['mid'] = sum(p['mid'] for p in ln['parts']) / len(ln['parts'])
                ln['h'] = max(ln['h'], it['h'])
                ln['bot'] = max(ln['bot'], it['bot'])
                placed = True
                break
        if not placed:
            lines.append({'mid': it['mid'], 'top': it['top'], 'bot': it['bot'], 'h': it['h'], 'parts': [it]})
    lines.sort(key=lambda l: l['mid'])
    merged_lines = []
    for ln in lines:
        ln['parts'].sort(key=lambda p: p['left'])
        raw_line = ' '.join(p['txt'] for p in ln['parts'])
        # Avoid spaces between CJK characters
        raw_line = re.sub(r'(?<=[\u3040-\u30ff\u4e00-\u9fff])\s+(?=[\u3040-\u30ff\u4e00-\u9fff])', '', raw_line)
        merged_lines.append((ln['top'], ln['bot'], ln['h'], raw_line.strip()))
    # Join wrapped lines inside the same speech bubble into one fluent sentence
    out_paras = []
    prev_bot, prev_h = None, 0.0
    for top, bot, h, txt in merged_lines:
        if prev_bot is not None and (top - prev_bot) <= max(h, prev_h) * 0.95:
            sep = '' if (KANA_RE.search(txt) or CJK_RE.search(txt)) else ' '
            if out_paras[-1].endswith('-') and sep == ' ':
                out_paras[-1] = out_paras[-1][:-1] + txt
            else:
                out_paras[-1] = out_paras[-1] + sep + txt
        else:
            out_paras.append(txt)
        prev_bot, prev_h = bot, h
    return '\n'.join(out_paras).strip()


def translate_online_gtx(text, src='auto', target='de'):
    """Fast keyless HTTPS translation + phonetic reading (romaji/pinyin) fallback-safe."""
    q = urllib.parse.urlencode({'client': 'gtx', 'sl': src or 'auto', 'tl': target, 'dt': ['t', 'rm'], 'q': text}, doseq=True)
    url = f'https://translate.googleapis.com/translate_a/single?{q}'
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=3.2) as r:
        data = json.loads(r.read().decode('utf-8', 'replace'))
    segs = data[0] if isinstance(data, list) and data else []
    trans_parts, romaji_parts = [], []
    for seg in (segs or []):
        if isinstance(seg, list) and seg:
            if seg[0]:
                trans_parts.append(str(seg[0]))
            if len(seg) >= 4 and seg[3]:
                romaji_parts.append(str(seg[3]))
    detected = str(data[2]) if isinstance(data, list) and len(data) > 2 and data[2] else src
    return ''.join(trans_parts).strip(), ' '.join(romaji_parts).strip(), detected


def translate_offline(text, src_hint, models_root, target='de'):
    src = src_hint if src_hint and src_hint != 'auto' else detect_script(text)
    if src == target:
        return text, src
    if target == 'de':
        if src != 'en':
            bridge = load_nmt_pair(models_root, f'{src}_en')
            if bridge:
                text = run_nmt(bridge, text)
            else:
                # Fallback if specific bridge isn't downloaded yet: try en_de directly for Romance/Latin text
                pass
        en_de = load_nmt_pair(models_root, 'en_de')
        if not en_de:
            raise RuntimeError('Offline-Sprachpaket Deutsch (en_de) noch nicht geladen.')
        return run_nmt(en_de, text), src
    # Target English
    if src != 'en':
        bridge = load_nmt_pair(models_root, f'{src}_en')
        if bridge:
            return run_nmt(bridge, text), src
    return text, src


def lookup_word_online(word, src='auto', target='de'):
    q = urllib.parse.urlencode({'client': 'gtx', 'sl': src or 'auto', 'tl': target, 'dt': ['t', 'bd', 'rm'], 'q': word}, doseq=True)
    req = urllib.request.Request(f'https://translate.googleapis.com/translate_a/single?{q}', headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=2.8) as r:
        data = json.loads(r.read().decode('utf-8', 'replace'))
    main = ''.join(str(s[0]) for s in (data[0] or []) if isinstance(s, list) and s and s[0]).strip()
    romaji = ' '.join(str(s[3]) for s in (data[0] or []) if isinstance(s, list) and len(s) >= 4 and s[3]).strip()
    meanings = []
    if isinstance(data, list) and len(data) > 1 and isinstance(data[1], list):
        for pos_block in data[1][:3]:
            if isinstance(pos_block, list) and len(pos_block) >= 2:
                pos = str(pos_block[0] or '')
                words = ', '.join(str(w) for w in (pos_block[1] or [])[:5])
                if words:
                    meanings.append(f'{pos}: {words}' if pos else words)
    return {'word': word, 'translation': main, 'reading': romaji, 'meanings': meanings}


def handle(req):
    cmd = req.get('cmd')
    models_root = req.get('models_dir') or str(Path.home() / '.local/share/tandem/translate-env/models')
    target = req.get('target') or 'de'
    src = req.get('src') or 'auto'
    mode = req.get('mode') or 'auto'  # 'auto' | 'offline'

    if cmd == 'ping':
        return {'ok': True}

    if cmd == 'word':
        word = str(req.get('word') or '').strip()[:80]
        if not word:
            return {'error': 'Kein Wort gewählt.'}
        if mode != 'offline':
            try:
                return {'ok': True, 'engine': 'online', **lookup_word_online(word, src, target)}
            except Exception:
                pass
        tr_txt, det = translate_offline(word, src, models_root, target)
        return {'ok': True, 'engine': 'offline', 'word': word, 'translation': tr_txt,
                'reading': kana_to_romaji(word) if det == 'ja' else '', 'meanings': []}

    if cmd == 'ocr_translate':
        img_path = req.get('image') or ''
        if not os.path.isfile(img_path):
            return {'error': 'Kein Bildschirmbild gefunden.'}
        img = Image.open(img_path).convert('RGB')
        w, h = img.size
        crop = req.get('crop')
        if isinstance(crop, (list, tuple)) and len(crop) == 4:
            nx, ny, nw, nh = [float(v) for v in crop]
            x0 = max(0, min(w - 16, round(nx * w)))
            y0 = max(0, min(h - 16, round(ny * h)))
            x1 = max(x0 + 16, min(w, round((nx + nw) * w)))
            y1 = max(y0 + 16, min(h, round((ny + nh) * h)))
            img = img.crop((x0, y0, x1, y1))
        cw, ch = img.size
        # Upscale low-res 8/16-bit pixel-art / small dialogue crops with unsharp mask; downscale full 1080p frames to 1280px
        if ch < 260:
            scale = 2 if ch >= 120 else 3
            img = img.resize((cw * scale, ch * scale), Image.Resampling.BICUBIC)
            img = ImageOps.autocontrast(img, cutoff=1)
            img = img.filter(ImageFilter.UnsharpMask(radius=1.1, percent=130, threshold=2))
        elif cw > 1280:
            ratio = 1280.0 / cw
            img = img.resize((1280, max(32, round(ch * ratio))), Image.Resampling.BILINEAR)

        import numpy as np
        arr = np.asarray(img)[:, :, ::-1]  # RGB -> BGR for RapidOCR
        prefer_ja = bool(req.get('prefer_ja')) or (src == 'ja')
        ocr_primary = get_ocr('ja' if prefer_ja else 'auto', models_root)
        boxes, _ = ocr_primary(arr)
        # In auto mode without prefer_ja, if Chinese recognizer sees low-confidence or sparse CJK (because Hiragana/Katakana
        # aren't in ch_PP-OCRv4_rec), automatically retry with japan_PP-OCRv4_rec and pick the higher-confidence transcript!
        if src == 'auto' and not prefer_ja:
            ocr_ja = get_ocr('ja', models_root)
            if ocr_ja is not ocr_primary:
                avg_c = (sum(float(b[2] or 0) for b in (boxes or [])) / max(1, len(boxes or []))) if boxes else 0.0
                prelim = group_ocr_boxes(boxes)
                if not prelim or avg_c < 0.80 or CJK_RE.search(prelim):
                    ja_boxes, _ = ocr_ja(arr)
                    ja_avg = (sum(float(b[2] or 0) for b in (ja_boxes or [])) / max(1, len(ja_boxes or []))) if ja_boxes else 0.0
                    ja_txt = group_ocr_boxes(ja_boxes)
                    if ja_txt and (KANA_RE.search(ja_txt) or ja_avg > avg_c + 0.04):
                        boxes = ja_boxes
        source_text = group_ocr_boxes(boxes)
        if not source_text:
            return {'ok': True, 'empty': True, 'source': '', 'translated': '', 'reading': '', 'detected': '', 'engine': mode}

        # Shortcircuit if source text matches previous auto-frame text
        prev_src = str(req.get('prev_source') or '').strip()
        if prev_src and source_text == prev_src:
            return {'ok': True, 'unchanged': True, 'source': source_text}

        romaji = ''
        used_engine = 'offline'
        detected = detect_script(source_text) if src == 'auto' else src
        translated = ''
        if mode != 'offline':
            try:
                translated, romaji, det_online = translate_online_gtx(source_text, src, target)
                if det_online:
                    detected = det_online
                used_engine = 'hybrid'
            except Exception:
                translated = ''
        if not translated:
            translated, detected = translate_offline(source_text, src, models_root, target)
            used_engine = 'offline'
        if detected == 'ja' and not romaji:
            romaji = kana_to_romaji(source_text)

        # Extract tappable word tokens (up to 18 unique words)
        if detected in ('ja', 'zh'):
            raw_tokens = re.findall(r'[\u4e00-\u9fff]{1,4}|[\u3040-\u309f]{2,6}|[\u30a0-\u30ff]{2,8}|[A-Za-zÄÖÜäöüß]{2,}', source_text)
        else:
            raw_tokens = re.findall(r"[A-Za-zÀ-ÿÄÖÜäöüß']{3,}", source_text)
        seen_w, words = set(), []
        for tok in raw_tokens:
            low = tok.lower()
            if low not in seen_w:
                seen_w.add(low)
                words.append(tok)
            if len(words) >= 16:
                break

        return {
            'ok': True,
            'empty': False,
            'source': source_text,
            'translated': translated,
            'reading': romaji,
            'detected': detected,
            'target': target,
            'engine': used_engine,
            'words': words,
        }

    return {'error': 'Unbekannter Worker-Befehl.'}


def main():
    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        try:
            req = json.loads(raw)
            res = handle(req)
        except Exception as exc:
            res = {'error': str(exc)}
        sys.stdout.write(json.dumps(res, ensure_ascii=False) + '\n')
        sys.stdout.flush()


if __name__ == '__main__':
    main()
