"""Prüft offline alle Textfenster aus dem ROM so, wie sie im Spiel erscheinen (je 2 Zeilen):
richtige Übersetzung gefunden? Ausnahmen im ganzen Ablauf (Vorlage, Lücke, Grammatik, Romaji)?
Aufruf: python3 abdeckung.py ROM.gb"""
import collections, json, sys, time
import grammatik, kana, live

rom = open(sys.argv[1], "rb").read()
de = json.load(open("de.json", encoding="utf-8"))
t = live.Texte(rom, de)
zahl = collections.Counter(); bsp = collections.defaultdict(list); t0 = time.time()
for key, (absatz, deutsch) in t.absatz.items():
    zl = [z.strip() for z in absatz.split("\n") if z.strip()]
    if not zl or "<" in absatz:
        continue
    if not deutsch:
        zahl["ohne Übersetzung"] += 1; bsp["ohne Übersetzung"].append(absatz[:40]); continue
    for i in range(len(zl)):
        f = zl[max(0, i - 1):i + 1]
        try:
            r, _ = t.suchen(f)
            d = t.absatz[r][1] if r else ""
            if not d or live.hat_luecke(d, t.absatz[r][0]):
                d = live.vorlage(f) or live.luecke(d, t.absatz[r][0] if r else "", f)
            grammatik.hinweise(" ".join(f)); [live.paare(z) for z in f]; [kana.romaji(z) for z in f]
        except Exception as e:
            zahl["AUSNAHME"] += 1; bsp["AUSNAHME"].append((f, repr(e))); continue
        if r and t.absatz[r][1] == deutsch:
            zahl["richtig"] += 1
        elif r is None:
            zahl["nichts"] += 1; bsp["nichts"].append(f)
        else:
            zahl["anderer Text"] += 1; bsp["anderer Text"].append((f, t.absatz[r][0][:30]))
print(dict(zahl), f"{time.time() - t0:.0f}s")
for k, v in bsp.items():
    print(k, len(v)); [print("   ", x) for x in v[:6]]
