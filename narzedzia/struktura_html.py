#!/Users/piotr/.venvs/demucs/bin/python
"""dane/akordy/<utwor>.json → HTML struktury w formacie Igray (tabela 2 kolumny: tekst | akordy).

  narzedzia/struktura_html.py <utwor> "<Tytuł>"    → dane/akordy/<utwor>.html (do konektora Drive jako Google Doc)
"""
import html
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RZYM = ["0", "I", "II", "III", "IV", "V", "VI", "VII"]
TD = 'style="vertical-align:top;padding:6pt 10pt;border:1px solid #999"'


def main():
    utwor, tytul = sys.argv[1], sys.argv[2]
    d = json.load(open(REPO / f"dane/akordy/{utwor}.json"))
    k0 = d["rejony"][0]
    wiersze = [(f"<p><b>{html.escape(tytul)}</b></p><p><b>• Wstęp</b></p>",
                f"<p>Tonacja {k0['tonacja']} · kapo {RZYM[k0['kapo']]}</p>"
                f"<p><b>Wstęp:</b> {' '.join(d['wstep'])}</p>")]
    kapo = k0["kapo"]
    zmiany = {r["od_wersu"]: r for r in d["rejony"][1:]}
    for st in d["strofy"]:
        lewa = [f"<b>• {st['etykieta']}</b>"]
        prawa = [f"<b>{st['etykieta']}</b>"]
        for w in st["wersy"]:
            uwaga = ""
            if w["tekst"] in zmiany and zmiany[w["tekst"]]["kapo"] != kapo:
                kapo = zmiany.pop(w["tekst"])["kapo"]
                uwaga = f" <i>(↑ pół tonu: kapo {RZYM[kapo]})</i>"
            lewa.append(html.escape(w["tekst"]))
            prawa.append((" – ".join(w["akordy"]) or "·") + uwaga)
        wiersze.append(("<br>".join(lewa), "<br>".join(prawa)))
    tabela = "".join(f"<tr><td {TD}>{l}</td><td {TD}>{p}</td></tr>" for l, p in wiersze)
    wyj = REPO / f"dane/akordy/{utwor}.html"
    wyj.write_text(
        f"<html><body><h1>{html.escape(tytul)} — chwyty</h1>"
        f"<p><i>Odczyt maszynowy ze stemów Suno; „?” = miejsce niepewne, do sprawdzenia uchem. "
        f"Chwyty podane jako kształty przy kapodastrze.</i></p>"
        f'<table style="border-collapse:collapse;width:100%">{tabela}</table></body></html>', encoding="utf-8")
    print(wyj)


if __name__ == "__main__":
    main()
