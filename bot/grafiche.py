"""Crea le grafiche delle storie (1080x1920) a partire da serate.txt.

Tre tipi, uno per fascia oraria:
- "settimana": programma delle prossime serate (fascia delle 12)
- "focus":     la prossima serata con biglietti in evidenza (fascia delle 18)
- "ultimi":    ultimi biglietti / stasera / domani (fascia delle 21)

Stile neon come il logo Zyro: blu a sinistra, rosso a destra, anello, scie e scintille.
Logo: contenuti/brand/logo.png (le parti nere diventano trasparenti).
Colori e scritte: config.json → grafiche.
"""
import re
from dataclasses import dataclass
from datetime import date, timedelta

from PIL import Image, ImageDraw, ImageFont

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
        "c1": _colore(g.get("colore_1", "#1E6EFF")),
        "c2": _colore(g.get("colore_2", "#FF1E50")),
        "soglia_ultimi": g.get("soglia_ultimi_biglietti", 20),
        "invito": g.get("invito", "RISPONDI PER PRENOTARE"),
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


# ---------- stile neon (blu a sinistra, rosso a destra, come il logo Zyro) ----------

def _np():
    import numpy as np
    return np


def _cv():
    import cv2
    return cv2


def gradiente(c):
    """Colore per ogni colonna: blu a sinistra → rosso a destra (array W x 3)."""
    np = _np()
    t = np.linspace(0, 1, W, dtype=np.float32)[:, None]
    t = np.clip((t - 0.2) / 0.6, 0, 1)
    return np.array(c["c1"], np.float32) * (1 - t) + np.array(c["c2"], np.float32) * t


def _sfoca(m, raggio):
    """Sfocatura veloce: lavora a metà o a un quarto della risoluzione."""
    cv2 = _cv()
    f = 4 if raggio > 20 else 2
    piccola = cv2.resize(m, (W // f, H // f), interpolation=cv2.INTER_AREA)
    piccola = cv2.GaussianBlur(piccola, (0, 0), max(raggio / f, 0.6))
    return cv2.resize(piccola, (W, H), interpolation=cv2.INTER_LINEAR)


class Tela:
    def __init__(self, c, seme):
        self.c = c
        self.grad = gradiente(c)
        self.a = sfondo_neon(c, self.grad, seme)

    def _colore(self, colore):
        np = _np()
        if colore == "gradiente":
            return self.grad[None, :, :]
        return np.array(colore, np.float32)[None, None, :]

    def maschera(self, disegna, skew=0.0, y_centro=H / 2):
        np = _np()
        m = Image.new("L", (W, H), 0)
        disegna(ImageDraw.Draw(m))
        if skew:
            m = m.transform((W, H), Image.AFFINE, (1, skew, -skew * y_centro, 0, 1, 0), resample=Image.BICUBIC)
        return np.asarray(m, np.float32) / 255.0

    def bagliore(self, m, colore, forza=1.0):
        col = self._colore(colore)
        for raggio, peso in ((5, 0.8), (18, 0.65), (55, 0.45)):
            self.a += _sfoca(m, raggio)[..., None] * col * peso * forza

    def riempi(self, m, colore=(255, 255, 255), opacita=1.0):
        col = self._colore(colore)
        k = m[..., None] * opacita
        self.a = self.a * (1 - k) + col * k

    def scurisci(self, m, quanto=0.7):
        self.a *= 1 - m[..., None] * quanto

    def testo(self, y, testo, f, colore=(255, 255, 255), glow="gradiente", skew=0.0, forza=1.0, x=None):
        dummy = ImageDraw.Draw(Image.new("L", (1, 1)))
        if x is None:
            x = (W - dummy.textlength(testo, font=f)) / 2
        m = self.maschera(lambda d: d.text((x, y), testo, font=f, fill=255), skew, y + f.size * 0.6)
        if glow:
            self.bagliore(m, glow, forza)
        self.riempi(m, colore)
        if colore == (255, 255, 255):  # effetto metallo: leggera sfumatura fredda in basso
            np = _np()
            ys = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
            self.a -= (m[..., None] * np.clip((ys * H - y) / max(f.size * 1.2, 1), 0, 1) * 40)

    def riquadro(self, box, raggio=34, colore="gradiente", fondo=0.72, spessore=4, forza=0.7):
        pieno = self.maschera(lambda d: d.rounded_rectangle(box, radius=raggio, fill=255))
        self.scurisci(pieno, fondo)
        bordo = self.maschera(lambda d: d.rounded_rectangle(box, radius=raggio, outline=255, width=spessore))
        self.bagliore(bordo, colore, forza)
        self.riempi(bordo, colore)

    def pillola(self, y, testo, f, colore="gradiente", x_centro=W / 2, testo_colore=(255, 255, 255)):
        dummy = ImageDraw.Draw(Image.new("L", (1, 1)))
        w = dummy.textlength(testo, font=f)
        x0 = x_centro - w / 2 - 44
        box = (x0, y, x0 + w + 88, y + f.size + 46)
        self.riquadro(box, raggio=(f.size + 46) // 2, colore=colore, fondo=0.6, spessore=5, forza=0.9)
        self.testo(y + 17, testo, f, testo_colore, glow=None, x=x0 + 44)

    def logo(self, y, larghezza=820, altezza_max=300):
        np = _np()
        p = ROOT / "contenuti" / "brand" / "logo.png"
        if not p.exists():
            self.testo(y, self.c["nome"], anton(140), skew=0.2, forza=1.2)
            return
        with Image.open(p) as lg:
            lg = lg.convert("RGBA")
            lg.thumbnail((larghezza, altezza_max), Image.LANCZOS)
            x0 = (W - lg.width) // 2
            arr = np.asarray(lg, np.float32)
        al = arr[..., 3:4] / 255.0
        zona = self.a[y:y + arr.shape[0], x0:x0 + arr.shape[1]]
        # fusione "schermo": il nero del logo sparisce, le luci si sommano allo sfondo
        zona[:] = 255 - (255 - zona) * (255 - arr[..., :3] * al) / 255

    def immagine(self):
        np = _np()
        return Image.fromarray(np.clip(self.a, 0, 255).astype(np.uint8), "RGB")


def sfondo_neon(c, grad, seme):
    np, cv2 = _np(), _cv()
    rng = np.random.default_rng(seme)
    q = 4
    w, h = W // q, H // q
    xs = np.linspace(0, 1, w, dtype=np.float32)[None, :]
    ys = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    blu, rosso = np.array(c["c1"], np.float32), np.array(c["c2"], np.float32)
    a = np.zeros((h, w, 3), np.float32) + np.array([3, 3, 8], np.float32)

    # aloni di luce ai lati
    for col, cx in ((blu, -0.05), (rosso, 1.05)):
        for _ in range(2):
            cy = rng.uniform(0.2, 0.8)
            r = rng.uniform(0.35, 0.55)
            d2 = ((xs - cx) / r) ** 2 + ((ys - cy) / (r * 0.56)) ** 2
            a += np.exp(-d2 * 2.2)[..., None] * col * rng.uniform(0.18, 0.28)

    # fumo colorato, più denso ai lati
    fumo = np.zeros((h, w), np.float32)
    for scala, peso in ((40, 0.6), (14, 0.3), (5, 0.15)):
        n = cv2.GaussianBlur(rng.random((h, w), dtype=np.float32), (0, 0), scala)
        n = (n - n.mean()) / (n.std() + 1e-6)
        fumo += n * peso
    fumo = np.clip(fumo * 0.55, 0, None) ** 2
    lati = np.clip(np.abs(xs - 0.5) * 2, 0, 1) ** 1.4
    g4 = cv2.resize(grad[None, :, :], (w, 1))[0]
    a += (fumo * lati)[..., None] * g4[None, :, :] * 0.5

    a = cv2.resize(a, (W, H), interpolation=cv2.INTER_LINEAR)

    # anello al neon
    cx, cy, r = W / 2 + rng.uniform(-40, 40), H * rng.uniform(0.36, 0.44), rng.uniform(430, 500)
    anello = Image.new("L", (W, H), 0)
    ImageDraw.Draw(anello).ellipse((cx - r, cy - r, cx + r, cy + r), outline=255, width=5)
    m = np.asarray(anello, np.float32) / 255.0
    for raggio, peso in ((4, 0.9), (16, 0.6), (45, 0.35)):
        a += _sfoca(m, raggio)[..., None] * grad[None] * peso * 0.6
    a = a * (1 - m[..., None] * 0.5) + m[..., None] * (grad[None] * 0.5 + 127) * 0.5

    # scie diagonali (come i tagli del logo)
    scie = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(scie)
    for _ in range(rng.integers(5, 9)):
        lato = rng.choice([0, 1])
        x0 = rng.uniform(-200, 300) if lato == 0 else rng.uniform(600, 1200)
        y0 = rng.uniform(200, 1800)
        lung, ang = rng.uniform(300, 900), np.radians(rng.uniform(18, 32))
        dx, dy = np.cos(ang) * lung, -np.sin(ang) * lung
        spess = rng.uniform(2, 6)
        nx, ny = -dy / lung * spess, dx / lung * spess
        d.polygon([(x0, y0), (x0 + dx * 0.5 + nx, y0 + dy * 0.5 + ny), (x0 + dx, y0 + dy),
                   (x0 + dx * 0.5 - nx, y0 + dy * 0.5 - ny)], fill=int(rng.uniform(140, 255)))
    m = np.asarray(scie, np.float32) / 255.0
    # al centro (dove ci sono le scritte) le scie sono molto più deboli
    m *= 0.12 + 0.88 * np.clip(np.abs(np.linspace(-1, 1, W, dtype=np.float32)) * 1.6 - 0.35, 0, 1)[None, :]
    a += _sfoca(m, 10)[..., None] * grad[None] * 0.9
    a += m[..., None] * 200

    # scintille
    sc = np.zeros((H, W), np.float32)
    n = 420
    px = np.concatenate([rng.beta(0.7, 2.5, n // 2), 1 - rng.beta(0.7, 2.5, n // 2)]) * (W - 1)
    py = rng.uniform(0, H - 1, n)
    sc[py.astype(int), px.astype(int)] = rng.uniform(0.3, 1.0, n)
    sc = cv2.dilate(sc, np.ones((2, 2), np.uint8))
    a += _sfoca(sc, 3)[..., None] * grad[None] * 2.2 + sc[..., None] * 160

    # grana leggera
    a += rng.normal(0, 3.5, (H // 2, W // 2, 1)).astype(np.float32).repeat(2, 0).repeat(2, 1)
    return a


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


GRIGIO = (140, 140, 155)
BIANCO = (255, 255, 255)


def grafica_settimana(serate, seme):
    c = cfg()
    t = Tela(c, seme)
    t.logo(230, altezza_max=250)
    prossime = [s for s in serate if s.data <= serate[0].data + timedelta(days=7)][:3]
    titolo1, titolo2 = ("QUESTA", "SETTIMANA") if len(prossime) > 1 else ("PROSSIMA", "SERATA")
    d = ImageDraw.Draw(Image.new("L", (1, 1)))
    t.testo(500, titolo1, anton(130), skew=0.2, forza=1.1)
    t.testo(630, titolo2, adatta(d, titolo2, anton, 130, W - 200), skew=0.2, forza=1.1)
    y = 840
    for s in prossime:
        t.riquadro((90, y, W - 90, y + 200))
        t.testo(y + 24, etichetta_data(s), dm(36, 700), BIANCO, glow=c["c1"], forza=0.7, x=140)
        t.testo(y + 66, s.nome.upper(), adatta(d, s.nome.upper(), anton, 60, 540), BIANCO, glow="gradiente",
                forza=0.6, x=140)
        if s.locale:
            t.testo(y + 148, s.locale, adatta(d, s.locale, lambda z: dm(z, 500), 30, W - 280), (215, 215, 230),
                    glow=None, x=140)
        stato = stato_biglietti(s, c["soglia_ultimi"])
        if stato:
            fp = dm(30, 800)
            w = d.textlength(stato, font=fp)
            t.pillola(y + 34, stato, fp, GRIGIO if s.sold_out else c["c2"], x_centro=W - 140 - (w + 88) / 2)
        y += 222
    t.pillola(1495, c["invito"], adatta(d, c["invito"], lambda z: dm(z, 800), 42, W - 240))
    return t.immagine()


def grafica_focus(s, seme):
    c = cfg()
    t = Tela(c, seme)
    t.logo(230, altezza_max=230)
    d = ImageDraw.Draw(Image.new("L", (1, 1)))
    t.testo(520, etichetta_data(s, lunga=True), dm(50, 800), BIANCO, glow=c["c1"], forza=0.9)
    parole = s.nome.upper().split()
    righe = ([" ".join(parole[: (len(parole) + 1) // 2]), " ".join(parole[(len(parole) + 1) // 2:])]
             if len(parole) > 1 else [s.nome.upper()])
    y = 610
    for r in righe:
        f = adatta(d, r, anton, 240, W - 200)
        t.testo(y, r, f, skew=0.2, forza=1.25)
        y += int(f.size * 1.12)
    y = max(y + 60, 1170)
    if s.locale:
        t.testo(y, s.locale, adatta(d, s.locale, lambda z: dm(z, 700), 50, W - 120), BIANCO, glow="gradiente", forza=0.5)
        y += 72
    dettagli = " · ".join(x for x in (s.orario, s.prezzo) if x)
    if dettagli:
        t.testo(y, dettagli, adatta(d, dettagli, lambda z: dm(z, 500), 44, W - 120), (220, 220, 235), glow=None)
    stato = stato_biglietti(s, c["soglia_ultimi"])
    if stato and not s.sold_out and not stato.startswith("ULTIMI"):
        stato = "ANCORA " + stato
    if stato:
        t.pillola(1340, stato, dm(48, 800), GRIGIO if s.sold_out else "gradiente")
    t.testo(1480, "Rispondi a questa storia per prenotare", dm(38, 600), BIANCO, glow=None)
    return t.immagine()


def grafica_ultimi(s, oggi, seme):
    c = cfg()
    t = Tela(c, seme)
    t.logo(230, altezza_max=230)
    d = ImageDraw.Draw(Image.new("L", (1, 1)))
    if s.biglietti and not s.sold_out and s.biglietti <= c["soglia_ultimi"]:
        t.testo(500, "ULTIMI", anton(200), skew=0.2, forza=1.1)
        t.testo(700, str(s.biglietti), anton(340), BIANCO, glow=c["c2"], skew=0.2, forza=1.8)
        t.testo(1110, "BIGLIETTI" if s.biglietti > 1 else "BIGLIETTO", anton(150), skew=0.2, forza=1.0)
        sotto = f"{s.nome.upper()} · {etichetta_data(s)}"
        t.testo(1330, sotto, adatta(d, sotto, lambda z: dm(z, 700), 46, W - 120), BIANCO, glow=None)
    else:
        quando = "STASERA" if s.data == oggi else "DOMANI" if s.data == oggi + timedelta(days=1) else etichetta_data(s)
        t.testo(560, quando, adatta(d, quando, anton, 250, W - 200), BIANCO, glow=c["c2"], skew=0.2, forza=1.5)
        t.testo(880, s.nome.upper(), adatta(d, s.nome.upper(), anton, 200, W - 200), skew=0.2, forza=1.1)
        if s.locale:
            t.testo(1150, s.locale, adatta(d, s.locale, lambda z: dm(z, 700), 50, W - 120), BIANCO, glow="gradiente",
                    forza=0.5)
    t.pillola(1425, "SCRIVICI ORA", dm(48, 800))
    return t.immagine()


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
