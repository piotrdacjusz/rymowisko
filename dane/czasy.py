#!/usr/bin/python3
"""Czasy linijek pod mastery: teksty z karaoke (bez oznaczeń głosów) + słowa z whispera na wokalu z demucs.
Uruchom: /usr/bin/python3 dane/czasy.py /tmp/ryk  → dane/linie.json"""
import json, re, sys, difflib, pathlib
D = pathlib.Path(__file__).parent
W = pathlib.Path(sys.argv[1])
src = json.loads(pathlib.Path("~/Kodowanie/karaoke/dane/linie.json").expanduser().read_text())
MAP = {"czerwony": "cz", "kaczka": "ka", "pomarancz": "po"}
# w masterze Kaczki powtórka „No bo przeczytała…” i wtrącenie przed „Więc by mogła…” nie padają
DROP = {"kaczka": (39, 40, 41, 42), "pomarancz": (16, 40)}  # Pomarańcz: refren kończy się dwoma „Tańczę…”, trzecie było nadmiarowe (Piotr 03.12)
# ręczne poprawki (indeks po DROP → sekunda): okrzyki i wejścia, których whisper nie złapał; Pomarańcz ma tu czasy jak w Suno
FIX = {"czerwony": {38: 137.0, 39: 139.0}, "kaczka": {6: 27.8, 37: 154.6},
       "pomarancz": {0: 13.7, 1: 17.6, 2: 21.2, 8: 43.4}}
# nowa zwrotka / refren zaczyna się od linijki o tym indeksie → przerwa przed nią
BR = {"czerwony": [8, 14, 22, 28, 32, 38], "kaczka": [4, 14, 18, 26, 30, 35, 41],
      "pomarancz": [8, 16, 31, 39, 43]}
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
    # czasy słów pod skaczącą kropkę: z whispera, brakujące rozłożone równo, przycięte do granic linijki
    for i, l in enumerate(out):
        st = l[0]; nx = out[i + 1][0] if i + 1 < len(out) else st + 4
        tok = l[1].split(); idx = [n for n, (li, _) in enumerate(lw) if li == i]
        ws = [None] * len(tok)
        if i not in FIX.get(f, {}):
            k = 0
            for w in range(len(tok)):
                if norm(tok[w]):
                    n = idx[k]; k += 1
                    if n in hit:
                        _, a0, e0 = ww[hit[n]]
                        ws[w] = a0 if e0 - a0 < 0.8 else e0 - 0.35
        ws[0] = st
        end = min(nx - 0.15, st + 0.42 * len(tok) + 0.6)
        last = st
        for w in range(1, len(tok)):
            if ws[w] is not None and not (last < ws[w] < nx):
                ws[w] = None
            if ws[w] is not None:
                last = ws[w]
        for w in range(1, len(tok)):
            if ws[w] is None:
                j = next((q for q in range(w + 1, len(tok)) if ws[q] is not None), None)
                b = ws[j] if j is not None else end
                n = (j if j is not None else len(tok)) - w + 1
                ws[w] = ws[w - 1] + (b - ws[w - 1]) / n
        for w in range(1, len(tok)):
            ws[w] = max(ws[w], ws[w - 1] + 0.12)
        l.append([round(x, 2) for x in ws])
    res[f] = {"l": out, "br": BR[f]}
    print(f, len(out), "linijek,", sum(1 for _ in hit), "/", len(lw), "słów dopasowanych")
(D / "linie.json").write_text(json.dumps(res, ensure_ascii=False, indent=0))
