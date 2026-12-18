#!/Users/piotr/.venvs/demucs/bin/python
"""Akordy piosenki Rymowiska z audio → struktura (wers → akordy), tonacja, kapodaster.

  narzedzia/akordy.py <utwor> <katalog_stemow>     np. kaczka ~/Music/Karaoke-stemy/kaczka

Źródła: stemy Suno bez wokalu (harmonia: wszystko poza Drums/Percussion/FX/Vocals, bas osobno),
wyrównane do mastera (audio/<utwor>-tasma.mp3) korelacją obwiedni; czasy wersów z dane/linie.json.
Weryfikacja: syntetyczne akordy → chroma porównana z chromą stemów, odcinek < progu = „?”;
odsłuch: dane/akordy/<utwor>-test.mp3 (sinusy akordów na taśmie). Wynik: dane/akordy/<utwor>.json.
"""
import json
import subprocess
import sys
from pathlib import Path

import librosa
import numpy as np

SR = 22050
HOP = 2048
NUTY = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
POMIN = ("Drums", "Percussion", "FX", "Vocal")
LATWE = {"C", "D", "E", "G", "A", "Am", "Em", "Dm"}  # otwarte chwyty bez barré
PROG_PEWNOSCI = 0.80
REPO = Path(__file__).resolve().parent.parent


def szablony():
    nazwy, wz = [], []
    for r in range(12):
        for typ, iv in (("", (0, 4, 7)), ("m", (0, 3, 7))):
            v = np.zeros(12)
            v[[(r + i) % 12 for i in iv]] = 1
            nazwy.append(NUTY[r] + typ)
            wz.append(v / np.linalg.norm(v))
    return nazwy, np.array(wz)


def wczytaj(p):
    y, _ = librosa.load(str(p), sr=SR, mono=True)
    return y


def przesuniecie(y_ref, y):
    """Ile sekund trzeba przesunąć y, żeby zgrał się z y_ref (korelacja obwiedni onsetów)."""
    a = librosa.onset.onset_strength(y=y_ref, sr=SR, hop_length=512)
    b = librosa.onset.onset_strength(y=y, sr=SR, hop_length=512)
    n = min(len(a), len(b))
    a, b = a[:n] - a[:n].mean(), b[:n] - b[:n].mean()
    max_lag = int(8 * SR / 512)
    lagi = range(-max_lag, max_lag + 1)
    kor = [np.dot(a[max(0, l):n + min(0, l)], b[max(0, -l):n - max(0, l)]) for l in lagi]
    return list(lagi)[int(np.argmax(kor))] * 512 / SR  # >0: y startuje wcześniej niż ref


def przesun(y, s, dlugosc):
    k = int(round(s * SR))
    y = np.concatenate([np.zeros(k), y]) if k > 0 else y[-k:]
    return np.pad(y, (0, max(0, dlugosc - len(y))))[:dlugosc]


def tonacja(chroma):
    dur = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
    mol = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
    m = chroma.mean(axis=1)
    wyn = [(np.corrcoef(m, np.roll(p, r))[0, 1], NUTY[r] + t) for r in range(12) for p, t in ((dur, ""), (mol, "m"))]
    return max(wyn)[1]


def diatoniczne(klucz):
    r, m = rdzen(klucz)
    if m:
        r = (r + 3) % 12
    return {NUTY[(r + i) % 12] + t for i, t in ((0, ""), (2, "m"), (4, "m"), (5, ""), (7, ""), (9, "m"))}


def durowa(klucz):
    r, m = rdzen(klucz)
    return NUTY[(r + 3) % 12] if m else klucz


def rdzen(akord):
    return NUTY.index(akord.rstrip("m")), akord.endswith("m")


def transponuj(akord, o):
    r, m = rdzen(akord)
    return NUTY[(r + o) % 12] + ("m" if m else "")


def kapodaster(akordy):
    """Najniższe kapo, przy którym chwyty są otwarte (kształty grane = brzmiące − kapo)."""
    najl = None
    for kapo in range(0, 8):
        ksztalty = {transponuj(a, -kapo) for a in akordy}
        trudne = len(ksztalty - LATWE)
        kandydat = (trudne, kapo)
        if najl is None or kandydat < najl[0]:
            najl = (kandydat, kapo)
    return najl[1]


def synteza(segmenty, dlugosc):
    t = np.arange(dlugosc) / SR
    y = np.zeros(dlugosc)
    for s in segmenty:
        r, m = rdzen(s["akord"])
        i0, i1 = int(s["od"] * SR), min(int(s["do"] * SR), dlugosc)
        tt = t[i0:i1]
        env = np.minimum(1, np.minimum((tt - tt[0]) / 0.02, (tt[-1] - tt + 1e-9) / 0.05))
        for iv in (0, 3 if m else 4, 7):
            f = librosa.midi_to_hz(48 + r + iv)
            y[i0:i1] += 0.12 * env * (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(4 * np.pi * f * tt))
        y[i0:i1] += 0.15 * env * np.sin(2 * np.pi * librosa.midi_to_hz(36 + r) * tt)
    return y


def main():
    utwor, katalog = sys.argv[1], Path(sys.argv[2]).expanduser()
    tasma = wczytaj(REPO / f"audio/{utwor}-tasma.mp3")
    n = len(tasma)
    stemy = sorted(katalog.glob("*.wav"))
    kand = [p for p in stemy if not any(x in p.name for x in POMIN) and "Bass" not in p.name]
    bas_p = [p for p in stemy if "Bass" in p.name]
    wszystkie = [p for p in stemy if "Vocal" not in p.name]
    off = przesuniecie(tasma, sum(wczytaj(p)[:SR * 400] for p in wszystkie))
    y_b = przesun(sum(wczytaj(p) for p in bas_p), off, n) if bas_p else np.zeros(n)
    _, bity = librosa.beat.beat_track(y=tasma, sr=SR, hop_length=HOP)
    nazwy, wz = szablony()

    def bitowa(y):
        c = librosa.feature.chroma_cqt(y=y, sr=SR, hop_length=HOP)
        cs = librosa.util.sync(c, bity, aggregate=np.median)
        return c, cs / (np.linalg.norm(cs, axis=0, keepdims=True) + 1e-9)

    # Stem „harmoniczny” = ten, którego chroma dobrze pasuje do trójdźwięków (melodia i szum pasują słabo).
    stemy_h = []
    for p in kand:
        y = przesun(wczytaj(p), off, n)
        if np.sqrt(np.mean(y ** 2)) < 1e-3:
            continue
        c, cs = bitowa(y)
        stemy_h.append((float(np.mean(np.max(wz @ cs, axis=0))), p.name, y))
    top = max(f for f, _, _ in stemy_h)
    uzyte = [(f, nm, y) for f, nm, y in stemy_h if f >= top - 0.04]
    print("stemy harmonii:", ", ".join(f"{nm} {f:.2f}{' ✓' if (f, nm) in [(u[0], u[1]) for u in uzyte] else ''}"
                                        for f, nm, _ in stemy_h))
    y_h = sum(y / (np.sqrt(np.mean(y ** 2)) + 1e-9) for _, _, y in uzyte)
    y_h = y_h / np.abs(y_h).max()
    ch, chn = bitowa(y_h)
    cb = librosa.feature.chroma_cqt(y=y_b, sr=SR, hop_length=HOP, fmin=librosa.note_to_hz("C1"), n_octaves=3)
    cb_b = librosa.util.sync(cb, bity, aggregate=np.median)
    cbn = cb_b / (cb_b.sum(axis=0, keepdims=True) + 1e-9)
    czasy = librosa.frames_to_time(librosa.util.fix_frames(bity, x_max=ch.shape[1]), sr=SR, hop_length=HOP)

    # Lokalna tonacja (okno ±12 bitów) → premia dla akordów diatonicznych (rozstrzyga A/Am, E/Em).
    lok = [tonacja(chn[:, max(0, j - 12):j + 13]) for j in range(chn.shape[1])]
    premia = np.array([[0.06 * (a in diatoniczne(lok[j])) for j in range(chn.shape[1])] for a in nazwy])
    pryma = np.array([[cbn[rdzen(a)[0], j] for j in range(cbn.shape[1])] for a in nazwy])
    wynik = wz @ chn + 0.2 * pryma + premia
    p = np.exp(wynik * 25)
    p /= p.sum(axis=0, keepdims=True)
    sciezka = librosa.sequence.viterbi_discriminative(p, librosa.sequence.transition_loop(len(nazwy), 0.3))

    segmenty = []
    for j, k in enumerate(sciezka):
        od, do = czasy[j], czasy[j + 1] if j + 1 < len(czasy) else n / SR
        if segmenty and segmenty[-1]["akord"] == nazwy[k]:
            segmenty[-1]["do"] = float(do)
        else:
            segmenty.append({"akord": nazwy[k], "od": float(od), "do": float(do), "tonacja": lok[j]})

    # Weryfikacja: chroma syntezy vs chroma stemów harmonii, odcinek po odcinku.
    syn = synteza(segmenty, n)
    cs = librosa.feature.chroma_cqt(y=syn, sr=SR, hop_length=HOP)
    for s in segmenty:
        a, b = librosa.time_to_frames([s["od"], s["do"]], sr=SR, hop_length=HOP)
        x, y = ch[:, a:b].mean(axis=1), cs[:, a:b].mean(axis=1)
        s["zgodnosc"] = round(float(np.dot(x, y) / (np.linalg.norm(x) * np.linalg.norm(y) + 1e-9)), 2)
        s["pewny"] = s["zgodnosc"] >= PROG_PEWNOSCI

    linie = json.load(open(REPO / "dane/linie.json"))[utwor]["l"]
    wersy = []
    for i, (t0, tekst, *_) in enumerate(linie):
        t1 = linie[i + 1][0] if i + 1 < len(linie) else n / SR
        w = [s for s in segmenty if s["do"] > t0 + 0.4 and s["od"] < t1 - 0.4]
        glosy = {}
        for s in w:  # tonacja wersu = tonacja durowa (równoległe molowe łączę), ważona czasem
            glosy[durowa(s["tonacja"])] = glosy.get(durowa(s["tonacja"]), 0) + min(s["do"], t1) - max(s["od"], t0)
        wersy.append({"t": t0, "tekst": tekst, "seg": w, "klucz": max(glosy, key=glosy.get) if glosy else None})
    # Rejony tonacji: wers z inną tonacją niż sąsiedzi nie tworzy rejonu (min. 4 wersy z rzędu).
    for i, w in enumerate(wersy):
        if w["klucz"] is None:
            w["klucz"] = wersy[i - 1]["klucz"] if i else None
    rejony = []
    for w in wersy:
        if rejony and rejony[-1]["klucz"] == w["klucz"]:
            rejony[-1]["wersy"].append(w)
        else:
            rejony.append({"klucz": w["klucz"], "wersy": [w]})
    scal = []
    for r in rejony:
        if scal and (len(r["wersy"]) < 4 or scal[-1]["klucz"] == r["klucz"]):
            scal[-1]["wersy"] += r["wersy"]
        else:
            scal.append(r)
    for r in scal:
        r["kapo"] = kapodaster({s["akord"] for w in r["wersy"] for s in w["seg"]})
        for w in r["wersy"]:
            w["kapo"] = r["kapo"]
            w["akordy"] = [transponuj(s["akord"], -r["kapo"]) + ("" if s["pewny"] else "?") for s in w.pop("seg")]
    # Powtórzone wersy (refren): biorę najlepsze wystąpienie w tonacji głównej (w chwytach, więc kapo
    # zjada modulację) i daję je wszystkim wystąpieniom — refren gra się wszędzie tak samo.
    norm = lambda t: "".join(ch for ch in t.lower() if ch.isalpha())
    grupy = {}
    for i, w in enumerate(wersy):
        grupy.setdefault(norm(w["tekst"]), []).append(i)

    def jakosc(i):
        t0, t1 = linie[i][0], (linie[i + 1][0] if i + 1 < len(linie) else n / SR)
        wagi = [(min(sg["do"], t1) - max(sg["od"], t0), sg["zgodnosc"]) for sg in segmenty
                if sg["do"] > t0 and sg["od"] < t1]
        return sum(w * z for w, z in wagi) / (sum(w for w, _ in wagi) + 1e-9)
    for idx in grupy.values():
        if len(idx) > 1:
            naj = max([i for i in idx if wersy[i]["kapo"] == wersy[0]["kapo"]] or idx, key=jakosc)
            for i in idx:
                wersy[i]["akordy"] = list(wersy[naj]["akordy"])
                wersy[i]["refren"] = True
    for w in wersy:  # „G G?” → „G”
        zw = []
        for x in w["akordy"]:
            if zw and zw[-1].rstrip("?") == x.rstrip("?"):
                zw[-1] = zw[-1].rstrip("?") if not (zw[-1].endswith("?") and x.endswith("?")) else zw[-1]
            else:
                zw.append(x)
        w["akordy"] = zw

    # Strofy z przerw w dane/linie.json; strofa zaczynająca się od pierwszego wersu refrenu = Refren.
    br = json.load(open(REPO / "dane/linie.json"))[utwor].get("br", [])
    granice = [0] + list(br) + [len(wersy)]
    pierwszy_refrenu = next((norm(w["tekst"]) for w in wersy if w.get("refren")), None)
    strofy, nr = [], 0
    for g0, g1 in zip(granice, granice[1:]):
        ws = wersy[g0:g1]
        if not ws:
            continue
        if norm(ws[0]["tekst"]) == pierwszy_refrenu:
            etyk = "Refren"
        else:
            nr += 1
            etyk = f"Zwrotka {nr}"
        strofy.append({"etykieta": etyk, "kapo": ws[0]["kapo"],
                       "wersy": [{"tekst": w["tekst"], "akordy": w["akordy"]} for w in ws]})
    wstep = [s for s in segmenty if s["od"] < linie[0][0] - 0.15]
    kapo = scal[0]["kapo"]

    wyj = REPO / "dane/akordy"
    wyj.mkdir(exist_ok=True)
    json.dump({"utwor": utwor, "przesuniecie_stemow_s": round(off, 2), "tonacja": tonacja(chn),
               "rejony": [{"od_wersu": r["wersy"][0]["tekst"], "tonacja": r["klucz"], "kapo": r["kapo"]} for r in scal],
               "wstep": [transponuj(s["akord"], -kapo) for s in wstep],
               "strofy": strofy, "segmenty": segmenty, "wersy": wersy},
              open(wyj / f"{utwor}.json", "w"), ensure_ascii=False, indent=1)
    import soundfile as sf
    sf.write(wyj / f"{utwor}-test.wav", 0.8 * tasma + syn, SR)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wyj / f"{utwor}-test.wav", "-b:a", "160k",
                    wyj / f"{utwor}-test.mp3"], check=True)
    (wyj / f"{utwor}-test.wav").unlink()
    print(f"{utwor}: rejony {[(r['klucz'], r['kapo']) for r in scal]}, przesunięcie stemów {off:+.2f} s, "
          f"{len(segmenty)} odcinków, niepewne {sum(not s['pewny'] for s in segmenty)}")


if __name__ == "__main__":
    main()
