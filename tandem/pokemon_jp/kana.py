"""Pokémon Rot (Pocket Monsters Aka, JP): Zeichentabelle, Texte aus dem ROM, Kana → Romaji.

Läuft auf dem Mac (Vorbereitung) und auf dem MiSTer (Python 3.9, ohne Zusatzpakete).
Zeichentabelle nach pret/pokered constants/charmap.asm (japanischer Teil).
"""
import json
import re

ZEICHEN = json.loads('{"05": "ガ", "06": "ギ", "07": "グ", "08": "ゲ", "09": "ゴ", "0a": "ザ", "0b": "ジ", "0c": "ズ", "0d": "ゼ", "0e": "ゾ", "0f": "ダ", "10": "ヂ", "11": "ヅ", "12": "デ", "13": "ド", "19": "バ", "1a": "ビ", "1b": "ブ", "1c": "ボ", "26": "が", "27": "ぎ", "28": "ぐ", "29": "げ", "2a": "ご", "2b": "ざ", "2c": "じ", "2d": "ず", "2e": "ぜ", "2f": "ぞ", "30": "だ", "31": "ぢ", "32": "づ", "33": "で", "34": "ど", "3a": "ば", "3b": "び", "3c": "ぶ", "3d": "べ", "3e": "ぼ", "40": "パ", "41": "ピ", "42": "プ", "43": "ポ", "44": "ぱ", "45": "ぴ", "46": "ぷ", "47": "ぺ", "48": "ぽ", "70": "「", "71": "」", "72": "『", "73": "』", "75": "⋯", "7f": " ", "80": "ア", "81": "イ", "82": "ウ", "83": "エ", "84": "オ", "85": "カ", "86": "キ", "87": "ク", "88": "ケ", "89": "コ", "8a": "サ", "8b": "シ", "8c": "ス", "8d": "セ", "8e": "ソ", "8f": "タ", "90": "チ", "91": "ツ", "92": "テ", "93": "ト", "94": "ナ", "95": "ニ", "96": "ヌ", "97": "ネ", "98": "ノ", "99": "ハ", "9a": "ヒ", "9b": "フ", "9c": "ホ", "9d": "マ", "9e": "ミ", "9f": "ム", "a0": "メ", "a1": "モ", "a2": "ヤ", "a3": "ユ", "a4": "ヨ", "a5": "ラ", "a6": "ル", "a7": "レ", "a8": "ロ", "a9": "ワ", "aa": "ヲ", "ab": "ン", "ac": "ッ", "ad": "ャ", "ae": "ュ", "af": "ョ", "b0": "ィ", "b1": "あ", "b2": "い", "b3": "う", "b4": "え", "b5": "お", "b6": "か", "b7": "き", "b8": "く", "b9": "け", "ba": "こ", "bb": "さ", "bc": "し", "bd": "す", "be": "せ", "bf": "そ", "c0": "た", "c1": "ち", "c2": "つ", "c3": "て", "c4": "と", "c5": "な", "c6": "に", "c7": "ぬ", "c8": "ね", "c9": "の", "ca": "は", "cb": "ひ", "cc": "ふ", "cd": "へ", "ce": "ほ", "cf": "ま", "d0": "み", "d1": "む", "d2": "め", "d3": "も", "d4": "や", "d5": "ゆ", "d6": "よ", "d7": "ら", "d8": "り", "d9": "る", "da": "れ", "db": "ろ", "dc": "わ", "dd": "を", "de": "ん", "df": "っ", "e0": "ゃ", "e1": "ゅ", "e2": "ょ", "e3": "ー", "e4": "ﾟ", "e5": "ﾞ", "e6": "？", "e7": "！", "e8": "。", "e9": "ァ", "ea": "ゥ", "eb": "ェ", "ec": "▷", "ed": "▶", "ee": "▼", "ef": "♂", "f0": "円", "f1": "×", "f2": "．", "f3": "／", "f4": "ォ", "f5": "♀", "f6": "０", "f7": "１", "f8": "２", "f9": "３", "fa": "４", "fb": "５", "fc": "６", "fd": "７", "fe": "８", "ff": "９"}')
ZEICHEN = {int(k, 16): v for k, v in ZEICHEN.items()}
SCHRIFT = 0x10B19        # 1bpp-Schrift im ROM (Rev 1), Zeichen $80–$FF je 8 Byte
STEUER = {0x4F: "\n", 0x55: "\n", 0x51: "¶", 0x49: "¶", 0x4E: "\n", 0x52: "<SPIELER>", 0x53: "<RIVALE>",
          0x54: "ポケモン", 0x56: "⋯⋯", 0x4A: "ポケモン", 0x4B: "\n", 0x4C: "\n", 0x5B: "パソコン", 0x5C: "わざマシン",
          0x5D: "トレーナー", 0x5E: "ロケットだん", 0x59: "<NAME>", 0x5A: "<NAME>", 0x74: "・"}   # \n = neue Zeile (LINE/CONT), ¶ = neues Textfenster
ENDE = (0x50, 0x57, 0x58)

DAKU = dict(zip("かきくけこさしすせそたちつてとはひふへほカキクケコサシスセソタチツテトハヒフヘホウ",
                "がぎぐげござじずぜぞだぢづでどばびぶべぼガギグゲゴザジズゼゾダヂヅデドバビブベボヴ"))
HANDAKU = dict(zip("はひふへほハヒフヘホ", "ぱぴぷぺぽパピプペポ"))
# Diese Katakana nutzt das Spiel als Hiragana-Glyphe (gleiches Aussehen)
GLEICH = dict(zip("へべぺり", "ヘベペリ"))


def katakana_fix(s):
    """へ/べ/ぺ/り neben Katakana sind Katakana (フレンドりィショップ → フレンドリィショップ)."""
    kata = lambda c: "ァ" <= c <= "ヺ" or c == "ー"
    out = list(s)
    for i, c in enumerate(out):
        if c in GLEICH and ((i and kata(out[i - 1])) or (i + 1 < len(out) and kata(out[i + 1]))):
            out[i] = GLEICH[c]
    return "".join(out)


def dekodieren(b):
    s = "".join(STEUER.get(c) or ZEICHEN.get(c, "") for c in b if c not in ENDE)
    return katakana_fix(s)


def texte_aus_rom(rom):
    """Alle Spieltexte: Befehl $00 (Text) + Zeichen bis zum Ende-Zeichen. Gibt [(Adresse, Text)]."""
    erlaubt = set(ZEICHEN) | set(STEUER) | {0x7F}
    res, i = [], 0
    while i < len(rom):
        if rom[i] == 0:
            j, n = i + 1, 0
            while j < len(rom) and rom[j] in erlaubt:
                n += rom[j] in ZEICHEN and rom[j] != 0x7F
                j += 1
            if j < len(rom) and rom[j] in ENDE and n >= 3:
                t = dekodieren(rom[i + 1:j])
                if t.strip() and not re.search(r"[▷▶▼×]", t):
                    res.append((i, t))
                i = j + 1
                continue
        i += 1
    # Pokédex-Einträge: Kategorie@ + Größe + Gewicht (2 Byte) + Text ohne $00 davor
    schon = {t for _, t in res}
    for p in range(len(rom) - 5):
        if rom[p] != 0x50:
            continue
        i = j = p + 4
        while j < len(rom) and rom[j] in erlaubt:
            j += 1
        if j < len(rom) and rom[j] == 0x50 and j - i >= 20:
            t = dekodieren(rom[i:j])
            if "。" in t and t not in schon and not re.search(r"[▷▶▼×]", t):
                schon.add(t)
                res.append((i, t))
    return res


# ------------------------------------------------------------------ Romaji (Hepburn, Partikel は/へ/を als wa/e/o)

_R = {}
for zeile in """あ a い i う u え e お o か ka き ki く ku け ke こ ko さ sa し shi す su せ se そ so
た ta ち chi つ tsu て te と to な na に ni ぬ nu ね ne の no は ha ひ hi ふ fu へ he ほ ho
ま ma み mi む mu め me も mo や ya ゆ yu よ yo ら ra り ri る ru れ re ろ ro わ wa を o ん n
が ga ぎ gi ぐ gu げ ge ご go ざ za じ ji ず zu ぜ ze ぞ zo だ da ぢ ji づ zu で de ど do
ば ba び bi ぶ bu べ be ぼ bo ぱ pa ぴ pi ぷ pu ぺ pe ぽ po ぁ a ぃ i ぅ u ぇ e ぉ o ゃ ya ゅ yu ょ yo ゔ vu""".split("\n"):
    t = zeile.split()
    for k, v in zip(t[::2], t[1::2]):
        _R[k] = v
        _R[chr(ord(k) + 0x60)] = v        # Katakana
_R["ヴ"] = "vu"
_KLEIN = {"ゃ": "ya", "ゅ": "yu", "ょ": "yo", "ャ": "ya", "ュ": "yu", "ョ": "yo"}
_KLEINV = {"ぁ": "a", "ぃ": "i", "ぅ": "u", "ぇ": "e", "ぉ": "o", "ァ": "a", "ィ": "i", "ゥ": "u", "ェ": "e", "ォ": "o"}
_SONST = {"・": ".", "！": "!", "？": "?", "。": ".", "．": ".", "、": ",", "⋯": "…", "「": "„", "」": "“", "』": "“", "／": "/",
          "円": " Yen", "№": "No", "♂": "♂", "♀": "♀", " ": " ", "　": " "}


def _wort(w):
    out, i = "", 0
    while i < len(w):
        c, n = w[i], w[i + 1] if i + 1 < len(w) else ""
        if c in "っッ":
            folge = _wort(w[i + 1:i + 3])[:1]
            out += "t" if folge == "c" else folge if folge.isalpha() and folge not in "aeiou" else ""
        elif c == "ー":
            out += next((x for x in reversed(out) if x in "aeiou"), "")
        elif c in "んン":
            out += "n'" if n and n not in "をヲ" and _R.get(n, "x")[0] in "aeiouy" else "n"
        elif n in _KLEIN and c in _R:          # きゃ kya, しゃ sha, ちょ cho, じゅ ju
            b, v = _R[c], _KLEIN[n][1]
            out += b[:-1] + v if b in ("shi", "chi", "ji") else b[:-1] + "y" + v
            i += 1
        elif n in _KLEINV and c in _R:         # ファ fa, ウィ wi, ティ ti, シェ she, リィ rii
            b, v = _R[c], _KLEINV[n]
            out += b + v if b.endswith(v) else "w" + v if b == "u" else b[0] + v if b in ("te", "de") \
                else b[:-1] + v
            i += 1
        elif c in _R:
            out += _R[c]
        elif "０" <= c <= "９":
            out += chr(ord(c) - 0xFEE0)
        else:
            out += _SONST.get(c, c)
        i += 1
    return out


def romaji(text):
    """Zeilenweise; Wörter stehen im Spiel durch Leerzeichen getrennt, ein は/へ am Wortende ist die Partikel."""
    zeilen = []
    for zeile in text.split("\n"):
        worte = []
        for w in zeile.split(" "):
            kern = w.rstrip("！？。…⋯")
            if kern and kern[-1] in "はへ" and (len(kern) == 1 or kern.strip("はー")):   # nicht bei Lachen (ははは)
                w = kern[:-1] + ("わ" if kern[-1] == "は" else "え") + w[len(kern):]
            worte.append(_wort(w))
        zeilen.append(" ".join(worte))
    return "\n".join(zeilen)


if __name__ == "__main__":  # Selbsttest
    for k, r in [("はじめまして！", "hajimemashite!"), ("わたしの なまえは オーキド", "watashino namaewa ookido"),
                 ("ポケット モンスター", "poketto monsutaa"), ("きみの なまえを", "kimino namaeo"),
                 ("じめんが もりあがった", "jimenga moriagatta"), ("しょうぶ", "shoubu"), ("ちょっと", "chotto"),
                 ("フレンドリィショップ", "furendoriishoppu"), ("シェ", "she"), ("こんにちは", "konnichiwa"), ("きんようび", "kin'youbi"),
                 ("ジム", "jimu"), ("きっぷ", "kippu"), ("いっしょに", "isshoni"), ("マッチ", "matchi"), ("ウィ", "wi"),
                 ("じゃあ", "jaa"), ("きゃ", "kya"), ("ふぁ", "fa"), ("どこへ", "dokoe"), ("ファミコンを", "famikono"), ("は いうことを", "wa iukotoo"), ("ははは！", "hahaha!")]:
        assert romaji(k) == r, (k, romaji(k), r)
    assert katakana_fix("フレンドりィショップ") == "フレンドリィショップ"
    print("Selbsttest ok")
