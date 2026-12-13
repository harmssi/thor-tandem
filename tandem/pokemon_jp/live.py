#!/usr/bin/env python3
"""Pokémon Rot live: liest das Spielbild aus dem MiSTer-Bildspeicher, erkennt den Text (Kana) und zeigt
Kana, Romaji und Deutsch auf http://<MiSTer>:8080 – zum Teilen in Zoom (Japanisch-Kurs).

Bild: die gleiche Quelle wie MiSTers Bildschirmfotos (Scaler-Puffer ab 0x20000000, Kopf 16 Byte, 3 Byte/Pixel).
Schrift: exakter Vergleich jeder 8×8-Kachel mit der Schrift aus dem ROM (kein Raten).
Deutsch: vorab übersetzt (de.json, Schlüssel = ROM-Adresse des Textes, je Textfenster ein Eintrag).
"""
from collections import Counter
import glob
import json
import mmap
import os
import re
import sys
import threading
import time
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import grammatik  # noqa: E402
import kana  # noqa: E402

HIER = os.path.dirname(os.path.abspath(__file__))
PORT = 8080
ROM_CRC = 0xB77BE1E0          # Pocket Monsters - Aka (Japan) (Rev 1) – nur dafür stimmt kana.SCHRIFT
SCALER, GROESSE = 0x20000000, 2048 * 3 * 1024
STAND = {"zeilen": [], "deutsch": "", "absatz": "", "alt": False, "zeit": 0, "info": "startet …", "verlauf": []}


# Menüwörter (wörtlich) – Menüs sind keine ROM-Texte mit Übersetzung
MENUE = {"たたかう": "kämpfen", "どうぐ": "Werkzeug", "にげる": "fliehen", "はい": "ja", "いいえ": "nein",
         "つづきから": "weiter", "さいしょから": "von vorn", "せってい": "Einstellungen", "ずかん": "Lexikon",
         "レポート": "Bericht (speichern)", "とじる": "schließen", "つよさを": "Stärke", "みる": "ansehen",
         "ならびかえ": "umordnen", "すてる": "wegwerfen", "つかう": "benutzen", "かう": "kaufen", "うる": "verkaufen",
         "やめる": "aufhören", "わざタイプ": "Attackentyp", "ノーマル": "Normal", "くさ": "Pflanze", "ほのお": "Feuer",
         "みず": "Wasser", "たいあたり": "Körperstoß", "ひっかく": "Kratzen", "なきごえ": "Tierlaut",
         "しっぽを": "Schwanz", "ふる": "wedeln", "にゅうりょく": "Eingabe", "かな": "Kana", "ニックネームは？": "Spitzname?",
         "ポケモン": "Pokémon", "でんわ": "Telefon", "おわる": "beenden", "いれかえる": "tauschen", "あずける": "einlagern",
         "ひきだす": "abheben", "ボックス": "Box", "かえる": "wechseln"}


# Attacken- und Gegenstandsnamen aus dem ROM, wörtlich übersetzt (woerter.json)
try:
    WOERTER = json.load(open(os.path.join(HIER, "woerter.json"), encoding="utf-8"))
except (OSError, ValueError):
    WOERTER = {}
MENUE = {**WOERTER, **MENUE}

# Kampfsätze, die das Spiel aus Namen zusammensetzt – stehen nicht als ganzer Text im ROM
WERTE = {"こうげきりょく": "Angriffskraft", "ぼうぎょりょく": "Verteidigungskraft", "すばやさ": "Schnelligkeit",
         "とくしゅのうりょく": "Spezialkraft", "とくしゅ": "Spezial", "めいちゅうりつ": "Trefferquote", "かいひりつ": "Ausweichquote"}
MENUE.update(WERTE)
VORLAGEN = [
    (re.compile(r"(てきの )?(\S+)の (\S+?)が (ぐーんと |がくっと )?(さがった|あがった)！"),
     lambda m: f"{WERTE[m[3]]} von {gross(m[2])}{' (Gegner)' if m[1] else ''} {'steigt' if m[5] == 'あがった' else 'sinkt'}"
               f"{' stark' if m[4] else ''}!" if m[3] in WERTE else ""),
    (re.compile(r"(てきの )?(\S+)の (\S+?)(?: こうげき)?！"),
     lambda m: f"{gross(m[2])}{' (Gegner)' if m[1] else ''} setzt {WOERTER[m[3]]} ein!" if m[3] in WOERTER else ""),
]


def _zahl(z):
    return z.translate(str.maketrans("０１２３４５６７８９", "0123456789"))


KATEGORIEN = json.load(open(os.path.join(HIER, "kategorien.json"), encoding="utf-8"))   # Pokédex-Kategorien wörtlich


def dex_kopf(roh):
    """Pokédex-Kopf (Name, Kategorie, Nr., Größe, Gewicht) → deutsche Zeile, sonst ""."""
    t = _zahl(" ".join(roh)).replace("．", ".")
    g, w = re.search(r"たかさ\s*([\d.]+)", t), re.search(r"おもさ\s*([\d.]+)", t)
    k = next((z.strip() for z in roh if z.strip().endswith("ポケモン") and len(z.strip()) > 4), "")
    if not (g and w and k and roh):
        return ""
    nr = re.search(r"№\.?\s*(\d+)", t)
    kat = k[:-4]
    return (f"{gross(roh[0].strip())} – {KATEGORIEN.get(kat, gross(kat))}-Pokémon"
            + (f" · Nr. {nr[1]}" if nr else "") + f" · Größe {g[1].replace('.', ',')} m · Gewicht {w[1].replace('.', ',')} kg.")


def _ding(w):
    return WOERTER.get(w, gross(w))


VORLAGEN += [(re.compile(rx), mach) for rx, mach in (
    (r"([ァ-ヴー]+)！", lambda m: f"{gross(m[1])}!"),
    (r"(\S+)は ([０-９\d]+) けいけんちを もらった！", lambda m: f"{gross(m[1])} erhält {_zahl(m[2])} Erfahrungspunkte!"),
    (r"(\S+)は レベル ?([０-９\d]+) に あがった！", lambda m: f"{gross(m[1])} steigt auf Level {_zahl(m[2])}!"),
    (r"(\S+)との しょうぶに かった！", lambda m: f"Kampf gegen {gross(m[1])} gewonnen!"),
    (r"(\S+)は しょうきんとして ([０-９\d]+)円 てにいれた！", lambda m: f"{gross(m[1])} erhält {_zahl(m[2])} Yen Preisgeld!"),
    (r"(あ！ )?やせいの (\S+)が とびだしてきた！", lambda m: f"{'Oh! ' if m[1] else ''}Ein wildes {gross(m[2])} springt heraus!"),
    (r"ゆけっ！ (\S+)！", lambda m: f"Los, {gross(m[1])}!"),
    (r"(\S+)は (\S+)を くりだした！", lambda m: f"{gross(m[1])} schickt {gross(m[2])} in den Kampf!"),
    (r"(\S+)は (\S+)を おぼえた！", lambda m: f"{gross(m[1])} hat {_ding(m[2])} gelernt!"),
    (r"(\S+)は (\S+)を てにいれた！", lambda m: f"{gross(m[1])} erhält {_ding(m[2])}!"),
    (r"(\S+)を てにいれた！", lambda m: f"{_ding(m[1])} erhalten!"),
    (r"(\S+)は (\S+)を つかった！", lambda m: f"{gross(m[1])} benutzt {_ding(m[2])}!"),
)]


def vorlage(fenster):
    satz = " ".join(fenster)
    for rx, mach in VORLAGEN:
        m = rx.fullmatch(satz)
        if m and mach(m):
            return mach(m)
    return ""


def fehlt_merken(fenster, gesehen=set()):
    """Textfenster ohne Übersetzung sammeln (auf der SD-Karte), um sie nach dem Kurs nachzutragen."""
    satz = " / ".join(fenster)
    if satz in gesehen or len(gesehen) > 2000:
        return
    gesehen.add(satz)
    with open(os.path.join(HIER, "fehlt.log"), "a", encoding="utf-8") as f:
        f.write(time.strftime("%d.%m. %H:%M ") + satz + "\n")


# Statusseite/Kampf: Werte, Status, Typen (nur ergänzen, vorhandene Übersetzungen bleiben)
for _k, _v in {"じっくりみる": "genau ansehen (an)", "とばしてみる": "überspringen (aus)", "せんとうアニメーション": "Kampfanimation",
               "もくじ": "Inhalt", "みつけたかず": "gesehen (Anzahl)", "つかまえたかず": "gefangen (Anzahl)",
               "データをみる": "Daten ansehen", "ぶんぷをみる": "Verbreitung ansehen", "なまえ": "Name", "おこづかい": "Taschengeld", "こうげき": "Angriff", "ぼうぎょ": "Verteidigung", "じょうたい": "Status", "タイプ１": "Typ 1", "タイプ２": "Typ 2",
               "おや": "Originaltrainer", "ほのお": "Feuer", "みず": "Wasser", "くさ": "Pflanze", "でんき": "Elektro",
               "ノーマル": "Normal", "どく": "Gift", "ひこう": "Flug", "むし": "Käfer", "じめん": "Boden", "いわ": "Gestein",
               "かくとう": "Kampf", "エスパー": "Psycho", "ゴースト": "Geist", "こおり": "Eis", "ドラゴン": "Drache",
               "ねむり": "Schlaf", "まひ": "Paralyse", "やけど": "Verbrennung", "ひんし": "kampfunfähig"}.items():
    MENUE.setdefault(_k, _v)
MENUE.update({"おかね": "Geld", "べつにいいです": "nichts, danke", "しゅじんこう": "Spieler", "もっているバッジ": "Orden", "バッジ": "Orden", "プレイじかん": "Spielzeit",
              "つよさをみる": "Stärke ansehen", "キャンセル": "abbrechen", "さいしょからはじめる": "von vorn beginnen", "つづきからはじめる": "weiterspielen",
              "かえる": "ändern", "かいにきた": "kaufen", "うりにきた": "verkaufen", "なんでもない": "nichts",
              "わざ": "Attacke", "いれかえ": "tauschen", "あずける": "abgeben", "ひきとる": "abholen",
              "はなしのはやさ": "Textgeschwindigkeit", "はやい": "schnell", "ふつう": "normal", "おそい": "langsam",
              "せんとうアニメ": "Kampfanimation", "みる": "ansehen", "みない": "nicht ansehen", "しあいのルール": "Kampfregeln",
              "いれかえタイプ": "Wechselmodus", "かちぬきタイプ": "Durchhaltemodus", "おわり": "Ende", "ぶんぷ": "Verbreitung",
              "なきごえ": "Tierlaut", "のる": "aufsteigen", "おりる": "absteigen"})


def menue_de(zeile):
    if zeile.replace(" ", "") in MENUE:
        return MENUE[zeile.replace(" ", "")]
    aus, worte = [], [w.strip("▶▷！？") for w in zeile.replace("／", " ").split()]
    i = 0
    while i < len(worte):
        w = worte[i]
        i += 1
        if i < len(worte) and w + worte[i] in MENUE:    # zwei Wörter als ein Begriff, z. B. じっくり みる
            aus.append(MENUE[w + worte[i]])
            i += 1
        elif w in MENUE:
            aus.append(MENUE[w])
        elif w[-1:] in "をはがにの" and w[:-1] in MENUE:     # Wort + Partikel, z. B. せっていを
            aus.append(MENUE[w[:-1]])
    return " · ".join(aus)


def gross(name):
    return " ".join(w[:1].upper() + w[1:] for w in kana.romaji(name).split())


def _wort(x):
    """Eingesetztes Wort → Deutsch: Gegenstand/Attacke wörtlich, Zahl, Katakana-Name in Romaji; sonst None."""
    x = x.strip(" ！？。、")
    if x in WOERTER:
        return WOERTER[x]
    if re.fullmatch(r"[０-９\d]+円?", x):
        return _zahl(x).replace("円", " Yen")
    if len(x) > 1 and x[-1] in "はがをのにへともで" and x[:-1] in WOERTER:
        return WOERTER[x[:-1]]
    if len(x) > 1 and x[-1] in "はがをのにへともで":
        x = x[:-1]
    if re.fullmatch(r"[ァ-ヴー]+", x):
        return gross(x)
    return None


def luecke(deutsch, absatz, fenster):
    """Vom Spiel zur Laufzeit eingesetzte Namen/Zahlen/Gegenstände stehen nicht im ROM-Text – die Übersetzung hat
    dort „…“. Das Eingesetzte steht auf dem Bildschirm direkt vor bzw. hinter dem bekannten Textstück."""
    satz = re.sub(r" +", " ", " ".join(fenster))
    teile = [re.sub(r" +", " ", z).strip() for z in absatz.split("\n") if z.strip()]
    if not teile or "…" not in deutsch:
        return deutsch
    vorn = hinten = None
    i = satz.find(teile[0])
    if i > 0:
        w = satz[:i].split()
        vorn = _wort(w[-1]) if w else None
        if vorn and len(w) > 1 and w[-2] == "てきの":
            vorn += " (Gegner)"
    j = satz.find(teile[-1])
    if j >= 0 and satz[j + len(teile[-1]):].strip():
        hinten = _wort(satz[j + len(teile[-1]):].split()[0])
    n = deutsch.count("…")
    if n == 1 and (vorn or hinten):
        return deutsch.replace("…", vorn or hinten)
    if n >= 2 and vorn and hinten:
        return deutsch.replace("…", vorn, 1)[::-1].replace("…", hinten[::-1], 1)[::-1]
    return deutsch


def hat_luecke(deutsch, absatz):
    return "…" in deutsch and not re.search(r"⋯|・・|…", absatz)


def paare(zeile):
    """Wort für Wort (Spiel trennt Satzglieder mit Leerzeichen): [[Kana, Romaji], …] für Romaji unter jedem Wort."""
    return [[w, kana.romaji(w)] for w in zeile.split()]


def rom_finden():
    env_p = os.environ.get("POKE_JP_ROM")
    kandidaten = ([env_p] if env_p else []) + (
        glob.glob("/run/media/*/THOR/ROMs/gb/**/*.gb", recursive=True)
        + glob.glob("/run/media/*/*/ROMs/gb/**/*.gb", recursive=True)
        + glob.glob(os.path.expanduser("~/ROMs/gb/**/*.gb"), recursive=True)
        + glob.glob("/media/fat/games/GAMEBOY/**/*.gb", recursive=True)
    )
    for p in kandidaten:
        try:
            if p and os.path.isfile(p) and os.path.getsize(p) == 524288:
                d = open(p, "rb").read()
                if (zlib.crc32(d) & 0xFFFFFFFF) == ROM_CRC:
                    return d
        except OSError:
            pass
    return None


# ------------------------------------------------------------------ Bild → Zeichen

FB_PFAD = os.path.expanduser("~/.var/app/org.libretro.RetroArch/config/retroarch/pokemon-jp.fb")


class Bild:
    def __init__(self, pfad=None):
        self.pfad = pfad or os.environ.get("POKE_JP_FB") or FB_PFAD
        self.fd = None
        self.m = None

    def _oeffnen(self):
        if self.m is not None:
            return True
        if not os.path.isfile(self.pfad) or os.path.getsize(self.pfad) < 16 + 160 * 144:
            return False
        try:
            self.fd = os.open(self.pfad, os.O_RDONLY)
            self.m = mmap.mmap(self.fd, 16 + 160 * 144, mmap.MAP_SHARED, mmap.PROT_READ)
            return True
        except OSError:
            return False

    def lesen(self):
        """Gibt Liste der 144 Grün-Kanal-Zeilen (je 160 Byte) oder None, wenn kein aktives Game-Boy-Bild."""
        if not self._oeffnen():
            return None
        if self.m[:4] != b"PKJP":
            return None
        import struct
        aktiv, _seq, ts = struct.unpack("<III", self.m[4:16])
        if not aktiv or (ts and abs(time.time() - ts) > 8):
            return None
        roh = self.m[16:16 + 160 * 144]
        return [roh[y * 160:(y + 1) * 160] for y in range(144)]


def zeichen_tabelle(rom):
    """8 Byte 1bpp-Muster → Zeichen. Leere Kachel = Leerzeichen."""
    t = {}
    for c in range(0x80, 0x100):
        muster = bytes(rom[kana.SCHRIFT + (c - 0x80) * 8:kana.SCHRIFT + (c - 0x80) * 8 + 8])
        if any(muster) and c in kana.ZEICHEN:
            t.setdefault(muster, kana.ZEICHEN[c])
    t[bytes(8)] = " "
    # Zeichen aus dem Zusatz-Schriftblock (nicht als 1bpp-Kachel im ROM), vom echten Bild abgelesen
    t[bytes.fromhex("0000001818000000")] = "・"
    t[bytes.fromhex("0000000092000000")] = "⋯"
    t[bytes.fromhex("3e222e2828380000")] = "『"
    t[bytes.fromhex("000090d7f5b59700")] = "№"    # Pokédex-Nummer, am Bild abgelesen (10.12.)
    t[bytes.fromhex("0000007e5b5b5b00")] = "m"    # Einheiten im Pokédex
    t[bytes.fromhex("0060666c786c6600")] = "k"
    t[bytes.fromhex("00007ccccc7c0cf8")] = "g"
    t[bytes.fromhex("0000100000100000")] = "："    # Uhrzeit-Doppelpunkt (Spielzeit), am Bild abgelesen
    t[bytes.fromhex("000000185818581e")] = "Ｌ"    # „:L“ vor dem Level (Pokémon-Liste, Kampf), am Bild abgelesen
    t[bytes.fromhex("00001c1414744 47c".replace(" ", ""))] = "』"   # gespiegeltes 『 (nicht am Bild geprüft)
    return t


def raster(zeilen, tabelle):
    """18×20 Kacheln → Zeichen (None = keine Schrift). Tinte = dunkelste Farbe des Bildes."""
    dunkel = min(min(z) for z in zeilen)
    tab = bytes(49 if v <= dunkel + 24 else 48 for v in range(256))
    bits = [z.translate(tab) for z in zeilen]
    g, roh = [], []
    for r in range(18):
        reihe, rr = [], []
        for c in range(20):
            muster = bytes(int(bits[r * 8 + y][c * 8:c * 8 + 8], 2) for y in range(8))
            reihe.append(tabelle.get(muster))
            rr.append(muster)
        g.append(reihe)
        roh.append(rr)
    # Textfenster unten (Dialog, Kampf): Reihe 12 und 17 sind Rahmen – innen 18 gleiche, nicht leere Kacheln
    rahmen = lambda r: len(set(roh[r][1:19])) == 1 and any(roh[r][1])
    # Menüs verdecken oft den rechten Teil des Rahmens (Laden, Pokémon-Liste) – dann reicht der linke Teil
    links = lambda r: len(set(roh[r][1:4])) == 1 and any(roh[r][1]) and roh[r][1] != b"\xff" * 8   # schwarze Fläche ist kein Rahmen
    g.append((rahmen(12) or links(12)) and (rahmen(17) or links(17)))
    return g


def textzeilen(g):
    """Zeilen mit mindestens 2 Kana; ゛/゜ stehen im Spiel eine Reihe darüber."""
    res, fenster = [], g[18]
    for r in range(18):
        s, n = "", 0
        for c in range(20):
            z = g[r][c]
            if z is None:
                s += "|"
                continue
            oben = g[r - 1][c] if r else None
            if oben == "ﾞ":
                z = kana.DAKU.get(z, z)
            elif oben == "ﾟ":
                z = kana.HANDAKU.get(z, z)
            if z in "ﾞﾟ":
                z = " "
            n += z not in " ▶▷▼"
            s += z
        teile, spalten, pos = [], [], 0
        for t in s.split("|"):
            k = t.strip(" ▶▷▼")
            if sum(ch not in " ！？。ー" for ch in k) >= 2:
                teile.append(k)
                spalten.append(pos + len(t) - len(t.lstrip(" ▶▷▼")))
            pos += len(t) + 1
        worte = " ".join(teile).split()
        if len(worte) >= 4 and sum(len(w) == 1 for w in worte) >= 0.6 * len(worte):
            continue                     # Buchstabentabelle (Namenseingabe), kein Text
        if teile and n >= 2:
            res.append((r, kana.katakana_fix(" ".join(teile)), fenster and 13 <= r <= 16,
                        [(c, kana.katakana_fix(t)) for c, t in zip(spalten, teile)]))
    return res


def auswahl(g):
    """Menü mit Cursor ▶/▷ (Ja/Nein, Kampf, Attacken, Startmenü): Kasten um den Cursor bis zum Rahmen
    (Rahmenkacheln sind unbekannt = None) → Zeilen mit Einträgen [{kana, an}]; leert den Kasten in g,
    damit die Einträge nicht zusätzlich als Text erscheinen. Gibt (Zeilen, Rahmen oben/unten/links/rechts in Kacheln);
    kein Menü → ([], None)."""
    pos = [(r, c) for r in range(18) for c in range(20) if g[r][c] in ("▶", "▷")]
    if not pos:
        return [], None
    r0, c0 = next((p for p in pos if g[p[0]][p[1]] == "▶"), pos[0])
    frei = lambda r, c: 0 <= r < 18 and 0 <= c < 20 and g[r][c] is not None
    o, u, l, rr = r0, r0, c0, c0
    while frei(o - 1, c0): o -= 1
    while frei(u + 1, c0): u += 1
    while frei(r0, l - 1): l -= 1
    while frei(r0, rr + 1): rr += 1
    zeilen = []
    for r in range(o, u + 1):
        eintraege, wort, an, vor = [], "", "", ""
        for c in range(l, rr + 2):
            z = g[r][c] if c <= rr and frei(r, c) else " "
            oben = g[r - 1][c] if r > o and c <= rr else None
            z = kana.DAKU.get(z, z) if oben == "ﾞ" else kana.HANDAKU.get(z, z) if oben == "ﾟ" else z
            if z in " ▶▷ﾞﾟ▼":
                if wort:
                    eintraege.append({"kana": kana.katakana_fix(wort), "an": an})
                    wort, an = "", ""
                vor = z if z in "▶▷" else ""
            else:
                if not wort:
                    an = vor
                wort += z
        for i in range(len(eintraege) - 1, 0, -1):   # „かいに きた“ ist ein Eintrag, „たたかう どうぐ“ zwei
            a, b = eintraege[i - 1], eintraege[i]
            if not b["an"] and (a["kana"] + b["kana"] in MENUE or re.fullmatch(r"[０-９0-9×／]+円?", b["kana"])):
                a["kana"] += " " + b["kana"]
                del eintraege[i]
        if eintraege:
            zeilen.append(eintraege)
    n = sum(len(z) for z in zeilen)
    if not n or n > 12 or not any(len(e["kana"]) >= 2 for z in zeilen for e in z):
        return [], None    # z. B. Buchstabentabelle der Namenseingabe
    for r in range(o, u + 1):
        for c in range(l, rr + 1):
            g[r][c] = " "
    return zeilen, (o, u, l, rr)


# ------------------------------------------------------------------ Text → Übersetzung

class Texte:
    def __init__(self, rom, de):
        self.zeilen, self.muster, self.absatz = {}, [], {}
        kanon = {}
        for addr, text in kana.texte_aus_rom(rom):
            key = "%x" % kanon.setdefault(text, addr)
            for i, absatz in enumerate(text.split("¶")):
                ue = (de.get(key) or [])
                self.absatz[(key, i)] = (absatz, ue[i] if i < len(ue) else "")
                for z in absatz.split("\n"):
                    z = z.strip()
                    if len(z) < 2:
                        continue
                    if "<" in z and len(re.sub(r"<[A-Z]+>|[ ！？。・⋯]", "", z)) < 2:
                        continue                 # nur Namen ohne Text – passt auf fast jede Zeile
                    if "<" in z:
                        rx = re.escape(z).replace(re.escape("<SPIELER>"), "(?P<s>[^ ]{1,7})").replace(
                            re.escape("<RIVALE>"), "(?P<r>[^ ]{1,7})").replace(re.escape("<NAME>"), "[^ ]{1,10}")
                        self.muster.append((re.compile(rx), z, key, i))
                    self.zeilen.setdefault(z, []).append((key, i))
        self.liste = list(self.zeilen.items())

    def ganz(self, zeilen):
        """Treffer nur, wenn mindestens 2 Zeilen exakt zum selben Textfenster gehören (für Seiten ohne Textfenster)."""
        zaehl = Counter(k for z in zeilen for k in set(self.zeilen.get(z, [])))
        k, n = (zaehl.most_common(1) or [(None, 0)])[0]
        return k if n >= 2 else None

    def suchen(self, zeilen):
        """Bestes Textfenster für die erkannten Zeilen: exakt > Platzhalter > noch im Tippen (Anfang) > Teilstück."""
        punkte, namen = {}, {}          # namen je Textfenster – nur die des Gewinners zählen
        for s in zeilen:
            beste = {}
            def plus(k, p):
                beste[k] = max(beste.get(k, 0), p)
            for k in self.zeilen.get(s, []):
                plus(k, 3 * len(s))
            for rx, z, key, i in self.muster:
                m = rx.fullmatch(s)
                if m:
                    plus((key, i), 3 * len(s))
                    namen.setdefault((key, i), {}).update({k: v for k, v in m.groupdict().items() if v})
            if len(s) >= 3:
                for z, ks in self.liste:
                    if z.startswith(s) and z != s:
                        for k in ks:
                            plus(k, 2 * len(s))
                    elif len(z) >= 4 and z in s:
                        for k in ks:
                            plus(k, len(z))
            for k, p in beste.items():
                punkte[k] = punkte.get(k, 0) + p
        if not punkte:
            return None, {}
        best = max(punkte, key=punkte.get)
        return best, namen.get(best, {})


# ------------------------------------------------------------------ Schleife + Webseite

def schleife():
    while not (rom := rom_finden()):     # SD-Karte evtl. noch nicht bereit
        STAND["info"] = "Pokémon Rot (JP, Rev 1) nicht auf der SD-Karte gefunden"
        time.sleep(10)
    de = {}
    for p in sorted(glob.glob(os.path.join(HIER, "de*.json"))):
        de.update(json.load(open(p, encoding="utf-8")))
    texte, tabelle, bild = Texte(rom, de), zeichen_tabelle(rom), Bild()
    namen, vorher = {}, None
    STAND["info"] = "bereit"
    while True:
        time.sleep(0.05)
        try:
            vorher = schritt(texte, tabelle, bild, namen, vorher)
        except Exception as e:           # nie die Schleife verlieren – Seite würde mitten im Kurs einfrieren
            STAND["info"] = f"Fehler: {e}"
            _BILD[0] = None                  # gleiches Bild beim nächsten Mal wieder auswerten
            print(time.strftime("%H:%M:%S"), "Fehler:", repr(e), flush=True)
            time.sleep(1)


_BILD = [None]


def schritt(texte, tabelle, bild, namen, vorher):
    b = bild.lesen()
    if b is None:
        STAND.update(alt=True, info="kein Game-Boy-Spiel aktiv")
        time.sleep(0.5)
        return None
    h = hash(b"".join(b))
    if vorher is not None and h == _BILD[0]:
        return vorher             # Bild unverändert: Erkennung (~75 ms) sparen, so kann die Schleife oft nachsehen
    _BILD[0] = h
    g = raster(b, tabelle)
    wahl, rahmen = auswahl(g)
    STAND["pfeil"] = any(g[r][c] == "▼" for r in range(12, 18) for c in range(20))   # ▼ nur, wenn das Spiel ihn zeigt
    zeilen = textzeilen(g)
    roh = [z for _, z, _, _ in zeilen]
    if (roh, wahl) == vorher:      # Cursor-Bewegung allein zählt auch als Änderung
        return vorher
    STAND["wahl_rahmen"] = rahmen
    STAND["wahl"] = [[{**e, "romaji": kana.romaji(e["kana"]), "de": menue_de(e["kana"])} for e in z] for z in wahl]
    if not roh:
        if wahl:      # nur ein Menü offen (Startmenü …): aktuell, nicht ausgegraut, kein alter Satz darunter
            STAND.update(alt=False, info="bereit", zeilen=[], deutsch="", grammatik=[], zeit=time.time())
        else:         # kein Fenster: letzten Dialog ausgegraut stehen lassen, Menü-/Nebenfenster-Reste nicht
            STAND.update(alt=True, info="bereit", zeilen=[z for z in STAND.get("zeilen", []) if z.get("kasten")])
        return roh, wahl
    im_fenster = [z for _, z, f, _ in zeilen if f]
    treffer, n = texte.suchen(im_fenster) if im_fenster else (None, {})   # Menüs bleiben unübersetzt
    if not im_fenster:
        treffer = texte.ganz(roh)     # z. B. Pokédex-Seite: nur bei mehreren exakt passenden Zeilen
    for k, v in n.items():         # häufigster Fund gewinnt: Rivalen-Sätze passen auch aufs Spieler-Muster
        namen.setdefault(k, Counter())[v] += 1
    name = {**{k: c.most_common(1)[0][0] for k, c in namen.items()}, **n}   # Name auf dem Bildschirm geht vor
    absatz, deutsch = texte.absatz.get(treffer, ("", "")) if treffer else ("", "")
    for k, platz in (("s", "<SPIELER>"), ("r", "<RIVALE>")):
        deutsch = deutsch.replace(platz, gross(name[k]) if k in name else platz.strip("<>").title())
        absatz = absatz.replace(platz, name.get(k, "？"))
    if im_fenster and (not deutsch or hat_luecke(deutsch, absatz)):
        deutsch = vorlage(im_fenster) or luecke(deutsch, absatz, im_fenster)
        if (not deutsch or hat_luecke(deutsch, absatz)) and im_fenster[-1][-1:] in "！？。⋯":   # nur fertig getippte Sätze
            fehlt_merken(im_fenster)
    if not im_fenster and deutsch and (kopf := dex_kopf(roh)):
        deutsch = kopf + " " + deutsch
    # Verlauf: jedes neue Textfenster (mit Übersetzung) einmal, neuestes zuerst, max. 8
    fertig = (im_fenster or roh)[-1][-1:] in "！？。⋯…"
    if im_fenster and (not fertig and len("".join(im_fenster).replace(" ", "")) < 6
                       or len(re.sub(r"[⋯…・\s]", "", "".join(im_fenster))) < 2):
        deutsch = ""        # Spiel tippt noch die ersten Zeichen (oder nur „⋯⋯“) – Treffer wäre geraten
    if deutsch and fertig and (not STAND["verlauf"] or STAND["verlauf"][0]["deutsch"] != deutsch):
        STAND["verlauf"] = [{"kana": " ".join(im_fenster or roh), "romaji": kana.romaji(" ".join(im_fenster or roh)), "deutsch": deutsch}] + STAND["verlauf"][:7]
    # Nebenfenster: getrennte Fenster in derselben Reihe (z. B. „かいに きた“ | „３１７５円“) als eigene Einträge mit Spalte
    STAND.update(zeilen=[{"kana": z, "romaji": kana.romaji(z), "paare": paare(z), "kasten": f, "de": "" if f else menue_de(z), "r": r, "c": c}
                         for r, ganz, f, teile in zeilen for c, z in ([(teile[0][0] if teile else 0, ganz)] if f else teile)],
                 deutsch=deutsch, absatz=absatz, alt=False,
                 grammatik=[h + [kana.romaji(h[0]), kana.romaji(re.sub(r"Zahl \+|[～ ()a-z]", "", h[1]))]
                            for h in grammatik.hinweise(" ".join(im_fenster or roh))] if (im_fenster or treffer) else [], zeit=time.time(), info="bereit")
    return roh, wahl


SEITE = open(os.path.join(HIER, "seite.html"), "rb").read() if os.path.exists(os.path.join(HIER, "seite.html")) else b""


def ton():
    import subprocess
    try:
        out = subprocess.check_output(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"], text=True, timeout=1.5).strip()
        stumm = "MUTED" in out
        m = re.search(r"([0-9]+\.[0-9]+)", out)
        vol = float(m.group(1)) if m else 0.1
        return {"pegel": max(0, min(7, round(vol * 7))), "stumm": stumm}
    except Exception:
        return {"pegel": 1, "stumm": False}


def ton_setzen(frage):
    """Thor-Lautstärke über PipeWire wpctl (kompatibel mit dem 0..7-Regler auf seite.html)."""
    import subprocess
    f = dict(x.split("=", 1) for x in frage.split("&") if "=" in x)
    try:
        if f.get("stumm") in ("0", "1"):
            subprocess.run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", f["stumm"]], timeout=1.5, check=False)
        elif f.get("pegel", "").isdigit() and 0 <= int(f["pegel"]) <= 7:
            vol = round(int(f["pegel"]) / 7.0, 2)
            subprocess.run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{vol:.2f}"], timeout=1.5, check=False)
    except Exception:
        pass


class _ReuseHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


class Web(BaseHTTPRequestHandler):
    def bild_strom(self):
        """Spielbild als Strom: je Bild 160×144 Byte Helligkeit (Grün-Kanal), bis 60 Bilder/s wie der Game Boy
        (Lesen ~6 ms); unveränderte Bilder werden nicht geschickt (spart Leitung übers Internet). Die Seite malt es."""
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        bild, leer, alt = Bild(), bytes(160 * 144), None
        try:
            while True:
                t = time.time()
                b = bild.lesen()
                b = b"".join(b) if b else leer
                if b != alt:
                    self.wfile.write(b)
                    alt = b
                time.sleep(max(0.0, 1 / 60 - (time.time() - t)))
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        if self.path.startswith("/bild"):
            return self.bild_strom()
        if self.path.startswith("/ton"):
            ton_setzen(self.path.partition("?")[2])
        if self.path.startswith(("/stand", "/ton")):
            body, typ = json.dumps(dict(STAND, ton=ton()), ensure_ascii=False).encode(), "application/json; charset=utf-8"
        else:
            body, typ = SEITE, "text/html; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", typ)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    def schleife_sicher():
        try:
            schleife()
        except Exception as e:  # Seite bleibt erreichbar und zeigt den Fehler
            STAND["info"] = f"Fehler: {e!r}"
            raise
    threading.Thread(target=schleife_sicher, daemon=True).start()
    _ReuseHTTPServer(("", PORT), Web).serve_forever()
