"""Kurze Grammatik-Hinweise zu einem Spieltext.

Das Spiel trennt Satzglieder mit Leerzeichen, also prüft jedes Glied: Satzendung, Verbform, Partikel.
shortcut: Endungs-Regeln ohne Wörterbuch – kann z. B. ein Wort auf „た“ für Vergangenheit halten; reicht als Lernhilfe.
"""
import re

SATZENDE = [  # (Endung, Titel, Erklärung) – nur am Satzende
    ("かな", "～かな", "„ob wohl …?“ – nachdenkliche Frage an sich selbst"),
    ("よね", "～よね", "„…, nicht wahr?“ – Bestätigung suchen"),
    ("わよ", "～わよ", "weiche, eher weibliche Betonung (Mama)"),
    ("のよ", "～のよ", "erklärend + Betonung, eher weibliche Sprechweise"),
    ("よ", "～よ", "Satzende-Partikel: teilt dem anderen etwas Neues mit"),
    ("ね", "～ね", "Satzende-Partikel: sucht Zustimmung („…, oder?“)"),
    ("ぞ", "～ぞ", "raue, männliche Betonung"),
    ("ぜ", "～ぜ", "lässige, männliche Betonung (Rivale)"),
    ("わ", "～わ", "weiche Betonung, eher weiblich"),
    ("か", "～か", "Fragepartikel – macht aus dem Satz eine Frage"),
    ("さ", "～さ", "lockere Betonung"),
]

ENDUNG = [  # längste zuerst
    ("ませんでした", "～ませんでした", "höfliche verneinte Vergangenheit („tat nicht“)"),
    ("ましょう", "～ましょう", "höflich: „lasst uns …“"),
    ("ました", "～ました", "höfliche Vergangenheit"),
    ("ません", "～ません", "höfliche Verneinung"),
    ("ます", "～ます", "höfliche Verbform (Gegenwart/Zukunft)"),
    ("でした", "でした", "höfliches „war“ (Vergangenheit von です)"),
    ("です", "です", "höfliches „ist“"),
    ("じゃろう", "じゃろう", "Opa-Sprache für だろう: „wohl“, „nicht wahr?“"),
    ("だろう", "だろう", "Vermutung: „wohl“, „…, oder?“"),
    ("でしょう", "でしょう", "höfliche Vermutung: „wohl“"),
    ("のじゃ", "のじゃ", "Opa-Sprache für のだ: erklärt/betont"),
    ("んじゃ", "んじゃ", "umgangssprachlich (bei Ookido Opa-Sprache) für ～んだ: erklärt/betont"),
    ("じゃ", "じゃ", "umgangssprachlich für では/だ; bei Ookido Opa-Sprache für だ = „ist“"),
    ("だった", "だった", "„war“ (Vergangenheit von だ)"),
    ("なさい", "～なさい", "freundlicher Befehl (Eltern, Lehrer)"),
    ("ください", "～ください", "„bitte …“"),
    ("なかった", "～なかった", "verneinte Vergangenheit („tat nicht“)"),
    ("ている", "～ている", "Verlaufsform: „ist gerade dabei“ / Zustand"),
    ("でいる", "～でいる", "Verlaufsform: „ist gerade dabei“ / Zustand"),
    ("てる", "～てる", "Kurzform von ～ている: „ist gerade dabei“"),
    ("てた", "～てた", "Kurzform von ～ていた: „war gerade dabei“"),
    ("でた", "～でた", "Kurzform von ～でいた: „war gerade dabei“"),
    ("たい", "～たい", "„möchte …“ (Wunsch)"),
    ("たら", "～たら", "„wenn/als …“ (Bedingung, Zeitpunkt)"),
    ("れば", "～ば", "„wenn …“ (Bedingung)"),
    ("ても", "～ても", "„auch wenn …“"),
    ("のに", "～のに", "„obwohl …“"),
    ("ない", "～ない", "schlichte Verneinung („nicht“)"),
    ("よう", "～よう", "Willensform: „lass uns …“ / „ich werde …“"),
    ("ろう", "～ろう", "Willensform: „lass uns …“ / „ich werde …“"),
    ("った", "～た", "Vergangenheit, schlichte Form"),
    ("んだ", "～んだ", "Vergangenheit (schlicht) oder erklärendes „～のだ“"),
    ("いた", "～た", "Vergangenheit, schlichte Form"),
    ("した", "～た", "Vergangenheit, schlichte Form"),
    ("てきた", "～てきた", "„ist (her)gekommen und …“ – Bewegung zum Sprecher"),
    ("って", "～て", "te-Form: verbindet Sätze („und dann“) oder Bitte"),
    ("いて", "～て", "te-Form: verbindet Sätze („und dann“)"),
    ("して", "～て", "te-Form: verbindet Sätze („und dann“)"),
    ("んで", "～て", "te-Form: verbindet Sätze („und dann“)"),
]

PARTIKEL = [
    ("では", "では", "„in/bei …“ (で) + Thema (は) – betont den Ort"),
    ("には", "には", "„in/an/zu …“ (に) + Thema (は)"),
    ("から", "から", "„von/aus“ (nach Namen, Ort) oder „weil“ (nach Satz)"),
    ("まで", "まで", "„bis“"),
    ("より", "より", "„als“ (Vergleich) oder „von“"),
    ("は", "は (wa)", "Themen-Partikel: „was … betrifft“ – gelesen wa"),
    ("が", "が", "Subjekt-Partikel: wer/was etwas tut"),
    ("を", "を (o)", "Objekt-Partikel: wen/was – gelesen o"),
    ("に", "に", "Ziel, Ort, Zeitpunkt: „zu/an/in“"),
    ("で", "で", "Ort der Handlung oder Mittel: „in/mit“"),
    ("へ", "へ (e)", "Richtung: „nach/zu“ – gelesen e"),
    ("の", "の", "verbindet Nomen: „von“, Besitz; nach Verb/Adjektiv: macht es zum Nomen"),
    ("と", "と", "„und/mit“ nach Nomen; nach einem Verb: „wenn …“"),
    ("も", "も", "„auch“"),
]

WORT = {
    "わし": "„ich“ – alter Mann (Ookido)", "おれ": "„ich“ – burschikos, männlich", "ぼく": "„ich“ – Jungen",
    "わたし": "„ich“ – neutral/höflich", "あたし": "„ich“ – weiblich", "あなた": "„du/Sie“ – höflich",
    "おまえ": "„du“ – vertraut bis grob", "きみ": "„du“ – freundlich, von oben herab",
    "この": "„dieses“ (nah bei mir)", "その": "„dieses“ (nah bei dir)", "あの": "„jenes“ (weit weg)",
    "どの": "„welches?“", "これ": "„das hier“", "それ": "„das da“", "あれ": "„das dort“", "どれ": "„welches?“",
    "ここ": "„hier“", "そこ": "„dort (bei dir)“", "あそこ": "„dort drüben“", "どこ": "„wo?“",
    "なに": "„was?“", "なん": "„was?“", "だれ": "„wer?“", "いつ": "„wann?“", "どう": "„wie?“",
}

ZAEHL = re.compile(r"[０-９0-9]+(ひき|びき|ぴき|こ|にん|えん)")
ZAEHL_DE = {"ひき": "Zählwort für Tiere/Pokémon", "びき": "Zählwort für Tiere/Pokémon",
            "ぴき": "Zählwort für Tiere/Pokémon", "こ": "Zählwort für kleine Dinge",
            "にん": "Zählwort für Personen", "えん": "Yen (Geld)"}
# Wörter, deren Endung nur zufällig wie eine Regel aussieht (aus Auswertung aller Spieltexte)
KEINE = {"もの", "でるもの", "ところ", "いつも", "とも", "こと", "ちょっと", "もっと", "おっと", "あと", "きっと", "ひと",
         "なんと", "えーと", "やっと", "さてと", "ありがと", "いうこと", "とても", "とっても", "どうしても", "ひつよう",
         "しんよう", "むよう", "かたい", "いたい", "しょうたい", "いったい", "ぜったい", "つめたい", "せいめいたい",
         "じょうたい", "ぶったい", "うたい", "ちから", "どうぞ", "こんちわ", "ばかな", "おさかな", "さかな", "ものまね",
         "やまで", "じゃまで", "わがままで", "オツキミやまで", "おつきみやまで", "ものに", "かいものに", "おかいものに",
         "よそものに", "たてものに", "そのしなものに", "あぶない", "なさけない", "なさけないわ", "ごあんない", "あいて",
         "こども", "ちかく", "だって", "なんで", "みたい", "ないみたい"}
ZEICHEN = "！？。、・⋯…ー『』「」 "


def hinweise(text, max_anzahl=6):
    """[[Fundstelle, Titel, Erklärung], …] in Textreihenfolge, jeder Titel nur einmal."""
    aus, titel = [], set()

    def neu(stelle, t, e):
        if t not in titel and len(aus) < max_anzahl:
            titel.add(t)
            aus.append([stelle, t, e])

    glieder = re.sub(r"[\n¶『]", " ", text).split()
    for n, roh in enumerate(glieder):
        g = roh.strip(ZEICHEN)
        if not g or "<" in g or g in KEINE:
            continue
        if g in WORT:
            neu(g, g, WORT[g])
            continue
        m = ZAEHL.search(g)
        if m:
            neu(m.group(0), "Zahl + " + m.group(1), ZAEHL_DE[m.group(1)])
            continue
        am_ende = roh != g and roh[-1] in "！？。" or n == len(glieder) - 1
        if am_ende:
            for e, t, x in SATZENDE:
                if g.endswith(e) and len(g) > len(e):
                    neu(g, t, x)
                    g = g[:-len(e)]
                    break
        for e, t, x in ENDUNG:
            if g.endswith(e) and len(g) > len(e) - (1 if e in ("です", "じゃ", "でした", "じゃろう", "だろう", "でしょう") else 0):
                neu(g, t, x)
                break
        else:
            for e, t, x in PARTIKEL:
                if g.endswith(e) and len(g) > len(e) and not g.endswith(e * 2):
                    if g[:-len(e)] in WORT:
                        neu(g[:-len(e)], g[:-len(e)], WORT[g[:-len(e)]])
                    neu(g, t, x)
                    break
    return aus


if __name__ == "__main__":
    def titel(t):
        return [h[1] for h in hinweise(t)]
    assert titel("わたしの なまえは オーキド") == ["わたし", "の", "は (wa)"], titel("わたしの なまえは オーキド")
    assert "を (o)" in titel("ファミコンを してる！") and "～てる" in titel("ファミコンを してる！")
    assert titel("あなたを よんでたわよ") == ["あなた", "～わよ"] or "～でた" in titel("あなたを よんでたわよ"), titel("あなたを よんでたわよ")
    assert "～よう" in titel("そろそろ でかけよう！")
    assert "Zahl + びき" in titel("そこに ３びき ポケモンが いる じゃろう！")
    assert "じゃろう" in titel("そこに ３びき ポケモンが いる じゃろう！")
    assert titel("ははは！") == []
    print("Selbsttest ok")
