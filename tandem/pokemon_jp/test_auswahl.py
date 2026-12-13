"""Selbsttest für live.auswahl (Menü mit ▶-Cursor): python3 test_auswahl.py"""
import live


def leer():
    return [[None] * 20 for _ in range(18)] + [False]


def setz(g, r, c0, text):
    for i, ch in enumerate(text):
        g[r][c0 + i] = ch


g = leer()                                   # Ja/Nein: Rahmen = None, innen Leerzeichen
for r in range(8, 11):
    for c in range(14, 19):
        g[r][c] = " "
setz(g, 8, 14, "▶はい"); setz(g, 10, 15, "いいえ")
assert live.auswahl(g) == ([[{"kana": "はい", "an": "▶"}], [{"kana": "いいえ", "an": ""}]], (8, 10, 14, 18))
assert all(g[r][c] == " " for r in range(8, 11) for c in range(14, 19))   # Kasten geleert

g = leer()                                   # Kampfmenü 2×2, ゛/゜ eine Reihe darüber
for r in range(13, 17):
    for c in range(9, 19):
        g[r][c] = " "
setz(g, 14, 10, "たたかう"); setz(g, 14, 14, "▶とうく"); g[13][15] = g[13][17] = "ﾞ"
setz(g, 16, 10, "ホケモン"); g[15][10] = "ﾟ"; setz(g, 16, 15, "にける"); g[15][16] = "ﾞ"
w, rahmen = live.auswahl(g)
assert rahmen == (13, 16, 9, 18), rahmen
assert [[e["kana"] for e in z] for z in w] == [["たたかう", "どうぐ"], ["ポケモン", "にげる"]], w
assert [e["an"] for z in w for e in z] == ["", "▶", "", ""]
assert live.auswahl(leer()) == ([], None)
g = leer()                                   # Laden: „かいに きた“ bleibt ein Eintrag
for r in range(2, 8):
    for c in range(0, 12):
        g[r][c] = " "
setz(g, 3, 0, "▶かいに きた"); setz(g, 5, 1, "うりに きた"); setz(g, 7, 1, "べつに いいです")
w, _ = live.auswahl(g)
assert [[e["kana"] for e in z] for z in w] == [["かいに きた"], ["うりに きた"], ["べつに いいです"]], w
assert live.menue_de("かいに きた") == "kaufen"
g = leer()                                   # Laden-Liste: Preis gehört zum Artikel
for c in range(0, 18):
    g[2][c] = " "
setz(g, 2, 0, "▶どくけし   １００円")
w, _ = live.auswahl(g)
assert [[e["kana"] for e in z] for z in w] == [["どくけし １００円"]], w
assert live.menue_de("どくけし １００円") == "Gegengift", live.menue_de("どくけし １００円")
print("ok")
