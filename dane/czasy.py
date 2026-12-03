#!/usr/bin/python3
"""Czasy linijek pod mastery: teksty z karaoke (bez oznaczeń głosów) + słowa z whispera na wokalu z demucs.
Uruchom: /usr/bin/python3 dane/czasy.py /tmp/ryk  → dane/linie.json"""
import json, re, sys, difflib, pathlib
D = pathlib.Path(__file__).parent
W = pathlib.Path(sys.argv[1])
src = json.loads(pathlib.Path("~/Kodowanie/karaoke/dane/linie.json").expanduser().read_text())
MAP = {"czerwony": "cz", "kaczka": "ka", "pomarancz": "po"}
# w masterze Kaczki powtórka „No bo przeczytała…” i wtrącenie przed „Więc by mogła…” nie padają
DROP = {"kaczka": (39, 40, 41, 42)}
# ręczne poprawki (indeks po DROP → sekunda): okrzyki i wejścia, których whisper nie złapał; Pomarańcz ma tu czasy jak w Suno
FIX = {"czerwony": {38: 137.0, 39: 139.0}, "kaczka": {6: 27.8, 37: 154.6},
       "pomarancz": {0: 13.7, 1: 17.6, 2: 21.2, 8: 43.4}}
# nowa zwrotka / refren zaczyna się od linijki o tym indeksie → przerwa przed nią
BR = {"czerwony": [8, 14, 22, 28, 32, 38], "kaczka": [4, 14, 18, 26, 30, 35, 41],
      "pomarancz": [8, 17, 32, 41, 45]}
norm = lambda s: re.sub(r"[^\wąćęłńóśźż]", "", s.lower())

def words(f):
    out = []
    for s in json.loads((W / f"{f}-w0.json" if (W / f"{f}-w0.json").exists() else W / f"{f}-w.json").read_text())["transcription"]:
        t = norm(s["text"])
        if t:
            out.append((t, s["offsets"]["from"] / 1000, s["offsets"]["to"] / 1000))
    return out

res = {}
for f, k in MAP.items():
    ww = words(f)
    lines = [re.sub(r"\s+", " ", re.sub(r"[()/]", "", t)).strip() for n, (_, t) in enumerate(src[k]) if n not in DROP.get(f, ())]
    lw = [(i, norm(x)) for i, l in enumerate(lines) for x in l.split() if norm(x)]
    sm = difflib.SequenceMatcher(None, [x for _, x in lw], [x for x, _, _ in ww], autojunk=False)
    hit = {}
    for a, b, n in sm.get_matching_blocks():
        for j in range(n):
            hit[a + j] = b + j
    # fuzzy: niedopasowane słowa w lukach (literówki whispera)
    for op, a1, a2, b1, b2 in sm.get_opcodes():
        if op == "replace":
            for a in range(a1, a2):
                best = max(range(b1, b2), key=lambda b: difflib.SequenceMatcher(None, lw[a][1], ww[b][0]).ratio())
                if difflib.SequenceMatcher(None, lw[a][1], ww[best][0]).ratio() > .6 and best not in hit.values():
                    hit[a] = best
    out = []
    for i, l in enumerate(lines):
        idx = [n for n, (li, _) in enumerate(lw) if li == i]
        t = None
        for pos, n in enumerate(idx):
            if n in hit:
                b = hit[n]
                _, s, e = ww[b]
                # whisper doklejał ciszę do słów po przerwie — biorę pierwsze krótkie słowo po krótkim poprzedniku
                if e - s < 0.8 and b > 0 and ww[b - 1][2] - ww[b - 1][1] < 1.5:
                    t = s - 0.28 * pos
                    break
        out.append([round(t, 2) if t is not None else None, l])
    # brakujące: interpolacja między sąsiadami
    for i, (t, l) in enumerate(out):
        if t is None:
            p = next((out[j][0] for j in range(i - 1, -1, -1) if out[j][0] is not None), 0)
            n = next((out[j][0] for j in range(i + 1, len(out)) if out[j][0] is not None), p + 4)
            out[i][0] = round((p + n) / 2, 2)
            print("  brak:", f, l)
    for n, t in FIX.get(f, {}).items():
        out[n][0] = t
    res[f] = {"l": out, "br": BR[f]}
    print(f, len(out), "linijek,", sum(1 for _ in hit), "/", len(lw), "słów dopasowanych")
(D / "linie.json").write_text(json.dumps(res, ensure_ascii=False, indent=0))
