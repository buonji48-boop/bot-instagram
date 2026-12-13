"""Crea le grafiche delle storie (1080x1920) a partire da serate.txt.

Tre tipi, uno per fascia oraria:
- "settimana": programma delle prossime serate (fascia delle 12)
- "focus":     la prossima serata con biglietti in evidenza (fascia delle 18)
- "ultimi":    ultimi biglietti / stasera / domani (fascia delle 21)

Logo: se esiste contenuti/brand/logo.png viene usato al posto della scritta.
Colori e scritte: config.json → grafiche.
"""
import random
import re
from dataclasses import dataclass
from datetime import date, timedelta

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from common import CONFIG, ROOT, leggi_serate, ora_locale

W, H = 1080, 1920
FONT_DIR = ROOT / "bot" / "font"
MESI = {m: i + 1 for i, m in enumerate(
    ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto",
     "settembre", "ottobre", "novembre", "dicembre"])}
GIORNI_CORTI = ["LUN", "MAR", "MER", "GIO", "VEN", "SAB", "DOM"]
GIORNI_LUNGHI = ["LUNEDÌ", "MARTEDÌ", "MERCOLEDÌ", "GIOVEDÌ", "VENERDÌ", "SABATO", "DOMENICA"]
MESI_CORTI = ["GEN", "FEB", "MAR", "APR", "MAG", "GIU", "LUG", "AGO", "SET", "OTT", "NOV", "DIC"]


@dataclass
class Serata:
    data: date
    nome: str
    locale: str
    orario: str
    biglietti: int | None   # None = non indicato
    sold_out: bool
    prezzo: str


def _colore(hex_):
    hex_ = hex_.lstrip("#")
    return tuple(int(hex_[i:i + 2], 16) for i in (0, 2, 4))


def cfg():
    g = CONFIG.get("grafiche", {})
    return {
        "nome": g.get("nome", "ZYRO"),
        "sottotitolo": g.get("sottotitolo", "EVENTI · ROMA"),
        "c1": _colore(g.get("colore_1", "#9628FF")),
        "c2": _colore(g.get("colore_2", "#FF288C")),
        "accento": _colore(g.get("accento", "#FFE63C")),
        "soglia_ultimi": g.get("soglia_ultimi_biglietti", 20),
        "invito": g.get("invito", "RISPONDI PER ENTRARE IN LISTA"),
    }


# ---------- lettura di serate.txt ----------

def leggi(oggi=None):
    """Serate future (da oggi in poi), ordinate per data."""
    oggi = oggi or ora_locale().date()
    serate = []
    for riga in leggi_serate():
        pezzi = [p.strip() for p in riga.split("|")]
        m = re.search(r"(\d{1,2})\s+([a-zà]+)", pezzi[0].lower())
        if not m or m.group(2) not in MESI:
            continue
        try:
            d = date(oggi.year, MESI[m.group(2)], int(m.group(1)))
        except ValueError:
            continue
        if d < oggi - timedelta(days=180):
            d = d.replace(year=d.year + 1)
        if d < oggi:
            continue
        resto = pezzi[1:]
        testo = " | ".join(resto).upper()
        sold_out = "SOLD OUT" in testo or "ESAURIT" in testo
        biglietti = None
        for p in resto:
            if "bigliett" in p.lower() or "posti" in p.lower():
                n = re.search(r"\d+", p)
                biglietti = int(n.group()) if n else biglietti
        if biglietti == 0:
            sold_out = True
        prezzo = next((p for p in resto if "€" in p), "")
        orario = next((p for p in resto if re.search(r"\d{1,2}[:.]\d{2}", p) and "€" not in p), "")
        serate.append(Serata(d, resto[0] if resto else "SERATA", resto[1] if len(resto) > 1 else "",
                             orario, biglietti, sold_out, prezzo))
    return sorted(serate, key=lambda s: s.data)


# ---------- disegno ----------

def _font(nome, size, peso=None):
    f = ImageFont.truetype(str(FONT_DIR / nome), size)
    if peso:
        try:
            f.set_variation_by_axes([min(max(size // 3, 9), 40), peso])
        except Exception:
            pass
    return f


def anton(size):
    return _font("Anton-Regular.ttf", size)


def dm(size, peso=600):
    return _font("DMSans.ttf", size, peso)


def adatta(d, testo, crea_font, size, larghezza_max):
    """Riduce il carattere finché il testo non entra nella larghezza."""
    while size > 20:
        f = crea_font(size)
        if d.textlength(testo, font=f) <= larghezza_max:
            return f
        size -= 6
    return crea_font(size)


def sfondo(c1, c2, seme):
    random.seed(seme)
    img = Image.new("RGB", (W, H), (8, 6, 14))
    luce = Image.new("RGB", (W // 4, H // 4), (0, 0, 0))
    d = ImageDraw.Draw(luce)
    for colore in (c1, c2, c1):
        x, y, r = random.randint(20, 250), random.randint(30, 450), random.randint(70, 130)
        d.ellipse((x - r, y - r, x + r, y + r), fill=colore)
    luce = luce.filter(ImageFilter.GaussianBlur(70)).resize((W, H))
    img = Image.blend(img, luce, 0.55)
    grana = Image.effect_noise((W // 2, H // 2), 40).resize((W, H)).convert("RGB")
    return Image.blend(img, grana, 0.06)


def centrato(d, y, testo, f, colore=(255, 255, 255)):
    d.text(((W - d.textlength(testo, font=f)) / 2, y), testo, font=f, fill=colore)


def pillola(d, y, testo, f, bg, fg=(10, 10, 10)):
    w = d.textlength(testo, font=f)
    x0 = (W - w) / 2 - 40
    d.rounded_rectangle((x0, y, x0 + w + 80, y + f.size + 44), radius=60, fill=bg)
    d.text((x0 + 40, y + 16), testo, font=f, fill=fg)


def testata(img, d, c):
    logo = ROOT / "contenuti" / "brand" / "logo.png"
    if logo.exists():
        with Image.open(logo) as lg:
            lg = lg.convert("RGBA")
            lg.thumbnail((420, 220))
            img.paste(lg, ((W - lg.width) // 2, 250), lg)
    else:
        centrato(d, 250, c["nome"], anton(110))
        centrato(d, 395, c["sottotitolo"], dm(34, 600), (220, 220, 230))


def etichetta_data(s, lunga=False):
    if lunga:
        return f"{GIORNI_LUNGHI[s.data.weekday()]} {s.data.day} {list(MESI)[s.data.month - 1].upper()}"
    return f"{GIORNI_CORTI[s.data.weekday()]} {s.data.day} {MESI_CORTI[s.data.month - 1]}"


def stato_biglietti(s, soglia):
    if s.sold_out:
        return "SOLD OUT"
    if s.biglietti is None:
        return ""
    if s.biglietti <= soglia:
        return f"ULTIMI {s.biglietti}"
    return f"{s.biglietti} BIGLIETTI"


def grafica_settimana(serate, seme):
    c = cfg()
    img = sfondo(c["c1"], c["c2"], seme)
    d = ImageDraw.Draw(img)
    testata(img, d, c)
    prossime = [s for s in serate if s.data <= serate[0].data + timedelta(days=7)][:3]
    titolo1, titolo2 = ("QUESTA", "SETTIMANA") if len(prossime) > 1 else ("PROSSIMA", "SERATA")
    centrato(d, 470, titolo1, anton(150))
    centrato(d, 620, titolo2, adatta(d, titolo2, anton, 150, W - 120), c["c2"])
    y = 840
    for s in prossime:
        d.rounded_rectangle((90, y, W - 90, y + 205), radius=36, fill=(22, 14, 34), outline=c["c2"], width=3)
        d.text((140, y + 24), etichetta_data(s), font=dm(38, 700), fill=c["c2"])
        d.text((140, y + 62), s.nome.upper(), font=adatta(d, s.nome.upper(), anton, 62, 560), fill=(255, 255, 255))
        if s.locale:
            d.text((140, y + 152), s.locale, font=adatta(d, s.locale, lambda z: dm(z, 500), 32, W - 280), fill=(210, 210, 220))
        stato = stato_biglietti(s, c["soglia_ultimi"])
        if stato:
            fp = dm(32, 800)
            w = d.textlength(stato, font=fp)
            bg = (120, 120, 130) if s.sold_out else c["accento"]
            d.rounded_rectangle((W - 140 - w - 40, y + 36, W - 140, y + 94), radius=30, fill=bg)
            d.text((W - 140 - w - 20, y + 46), stato, font=fp, fill=(10, 10, 10))
        y += 222
    pillola(d, 1515, c["invito"], adatta(d, c["invito"], lambda z: dm(z, 800), 44, W - 220), (255, 255, 255))
    return img


def grafica_focus(s, seme):
    c = cfg()
    img = sfondo(c["c2"], c["c1"], seme)
    d = ImageDraw.Draw(img)
    testata(img, d, c)
    centrato(d, 560, etichetta_data(s, lunga=True), dm(52, 700), c["accento"])
    parole = s.nome.upper().split()
    righe = [" ".join(parole[: (len(parole) + 1) // 2]), " ".join(parole[(len(parole) + 1) // 2:])] if len(parole) > 1 else [s.nome.upper()]
    y = 650
    for i, r in enumerate(righe):
        f = adatta(d, r, anton, 260, W - 120)
        centrato(d, y, r, f, (255, 255, 255) if i == 0 else c["c2"])
        y += int(f.size * 1.05)
    y = max(y + 30, 1220)
    if s.locale:
        centrato(d, y, s.locale, adatta(d, s.locale, lambda z: dm(z, 600), 50, W - 120))
        y += 70
    dettagli = " · ".join(x for x in (s.orario, s.prezzo) if x)
    if dettagli:
        centrato(d, y, dettagli, adatta(d, dettagli, lambda z: dm(z, 500), 46, W - 120), (220, 220, 230))
    stato = stato_biglietti(s, c["soglia_ultimi"])
    if stato and not s.sold_out and not stato.startswith("ULTIMI"):
        stato = "ANCORA " + stato
    if stato:
        pillola(d, 1370, stato, dm(50, 800), (120, 120, 130) if s.sold_out else c["accento"])
    centrato(d, 1500, "Rispondi a questa storia per entrare", dm(40, 600))
    return img


def grafica_ultimi(s, oggi, seme):
    c = cfg()
    img = sfondo(c["c2"], c["accento"], seme)
    d = ImageDraw.Draw(img)
    testata(img, d, c)
    if s.biglietti and not s.sold_out and s.biglietti <= c["soglia_ultimi"]:
        centrato(d, 430, "ULTIMI", anton(230))
        centrato(d, 650, str(s.biglietti), anton(380), c["accento"])
        centrato(d, 1070, "BIGLIETTI" if s.biglietti > 1 else "BIGLIETTO", anton(180))
    else:
        quando = "STASERA" if s.data == oggi else "DOMANI" if s.data == oggi + timedelta(days=1) else etichetta_data(s)
        centrato(d, 580, quando, adatta(d, quando, anton, 280, W - 120), c["accento"])
        centrato(d, 900, s.nome.upper(), adatta(d, s.nome.upper(), anton, 220, W - 120))
        if s.locale:
            centrato(d, 1180, s.locale, adatta(d, s.locale, lambda z: dm(z, 600), 50, W - 120))
    sotto = f"{s.nome.upper()} · {etichetta_data(s)}"
    centrato(d, 1350, sotto, adatta(d, sotto, lambda z: dm(z, 700), 50, W - 120))
    pillola(d, 1450, "SCRIVICI ORA", dm(50, 800), (255, 255, 255))
    return img


def crea(tipo, seme=0):
    """Restituisce (immagine, descrizione) oppure (None, motivo)."""
    oggi = ora_locale().date()
    serate = leggi(oggi)
    if not serate:
        return None, "nessuna serata futura in serate.txt"
    con_posti = [s for s in serate if not s.sold_out]
    if tipo == "settimana":
        img = grafica_settimana(serate, seme)
        desc = "programma delle prossime serate: " + "; ".join(
            f"{etichetta_data(s)} {s.nome} ({stato_biglietti(s, cfg()['soglia_ultimi']) or 'posti disponibili'})" for s in serate[:4])
        return img, desc
    if tipo == "focus":
        s = (con_posti or serate)[0]
        return grafica_focus(s, seme), f"serata in evidenza: {etichetta_data(s)} {s.nome} {s.locale}"
    # ultimi: la serata con meno biglietti sotto soglia nei prossimi 7 giorni, altrimenti la più vicina
    soglia = cfg()["soglia_ultimi"]
    scarse = [s for s in con_posti if s.biglietti and s.biglietti <= soglia and s.data <= oggi + timedelta(days=7)]
    s = min(scarse, key=lambda x: x.biglietti) if scarse else (con_posti or serate)[0]
    return grafica_ultimi(s, oggi, seme), f"ultimi biglietti / promemoria: {etichetta_data(s)} {s.nome}"
