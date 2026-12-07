#!/usr/bin/python3
"""Weryfikator obrazków Rymowiska: GPT (Codex na Intelu) ogląda każdy obrazek razem z wersem, przy którym ma stać,
i wydaje werdykt OK / ODRZUĆ (AI slop, creepy, nie pasuje do wersu, nieczytelne w rozmiarze ikonki).
Użycie: /usr/bin/python3 narzedzia/weryfikator.py pary.json wynik.json
pary.json = [["obrazki/sceny/cz07.png", "wers"], ...]"""
import json, sys, subprocess, pathlib, textwrap
from PIL import Image, ImageDraw
pary = json.loads(pathlib.Path(sys.argv[1]).read_text()); wyj = sys.argv[2]
WINIETA = len(sys.argv) > 3 and sys.argv[3] == "winieta"  # winieta = ilustracja ok. 140 px pod całą zwrotką, wers = cała zwrotka
R = pathlib.Path(__file__).resolve().parent.parent
K = 300; kol = 4; wier = (len(pary) + kol - 1) // kol
arkusz = Image.new("RGB", (kol * K, wier * K), "white"); d = ImageDraw.Draw(arkusz)
for n, (plik, _) in enumerate(pary):
    im = Image.open(R / plik).convert("RGBA"); im.thumbnail((K - 30, K - 30))
    tlo = Image.new("RGB", im.size, (250, 250, 225)); tlo.paste(im, mask=im.split()[3])
    x, y = (n % kol) * K, (n // kol) * K; arkusz.paste(tlo, (x + 15, y + 25)); d.text((x + 6, y + 4), str(n + 1), fill="black")
arkusz.save("/tmp/weryfikator-arkusz.png")
GDZIE = ("Każdy będzie winietą (ok. 140 px wysokości, wyśrodkowaną) w przerwie POD zwrotką podaną niżej, jak w starej książeczce; ma pokazywać postacie albo rzeczy z tej zwrotki." if WINIETA else "Każdy będzie stał na stronie jako MAŁA ikonka (wysokość ok. 1–1,5 linii tekstu, ok. 40 px) tuż za końcem swojego wersu piosenki.")
CO = "zwrotka" if WINIETA else "wers"
lista = "\n".join(f"{n+1}. {CO}: „{w}”" for n, (_, w) in enumerate(pary))
prompt = textwrap.dedent(f"""\
 Jesteś bezlitosnym redaktorem ilustracji do książeczek dla dzieci 4–6 lat. Na arkuszu są ponumerowane obrazki (akwarela).
 {GDZIE}
 Oceń każdy obrazek osobno. ODRZUĆ, jeśli: wygląda jak typowy AI slop (dziwna anatomia, za dużo kończyn/pyszczków, postać wychodząca
 z każdego otworu, nienaturalne zlanie obiektów), jest creepy lub niepokojący dla dziecka, nie przedstawia wyraźnie tego, o czym jest wers,
 albo w docelowym rozmiarze będzie nieczytelny. OK tylko, gdy jest czytelny, śmieszny lub uroczy i pasuje do wersu.
 Wersy:
 {lista}
 Odpowiedz WYŁĄCZNIE tablicą JSON: [{{"nr":1,"werdykt":"OK"|"ODRZUĆ","powod":"krótko po polsku"}}, ...] dla wszystkich {len(pary)} obrazków.""")
subprocess.run(["ssh", "intel", "mkdir -p ~/weryfikator"], check=True)
subprocess.run(["scp", "-q", "/tmp/weryfikator-arkusz.png", "intel:weryfikator/arkusz.png"], check=True)
out = subprocess.run(["ssh", "intel", "cd ~/weryfikator && ~/.local/bin/codex exec --skip-git-repo-check -s read-only -C ~/weryfikator -i arkusz.png -"],
                     input=prompt, capture_output=True, text=True).stdout
pathlib.Path("/tmp/weryfikator-surowe.txt").write_text(out)
import re
m = list(re.finditer(r"\[\s*\{\s*\"nr\".*?\}\s*\]", out, re.S))
wynik = json.loads(m[-1].group(0))
for w in wynik: w["plik"], w["wers"] = pary[w["nr"] - 1]
pathlib.Path(wyj).write_text(json.dumps(wynik, ensure_ascii=False, indent=1))
for w in wynik: print(w["werdykt"], w["plik"], "—", w["powod"])
