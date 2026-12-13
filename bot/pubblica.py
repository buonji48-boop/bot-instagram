"""Pubblica il prossimo post o la prossima storia in coda.

Uso:  python bot/pubblica.py post     (prende la prima foto da contenuti/post)
      python bot/pubblica.py storia   (prende la prima foto da contenuti/storie)

Le foto vengono pubblicate in ordine alfabetico: chiamale 01_..., 02_... per decidere l'ordine.
Un file .txt con lo stesso nome della foto contiene le note per la didascalia.
Se il .txt inizia con la riga "DIDASCALIA PRONTA", il resto viene usato così com'è.
"""
import base64
import io
import os
import shutil
import sys
import time
import urllib.parse
from datetime import date, datetime, timezone

from common import (CONFIG, PROVA, ROOT, claude, contesto_pagina, controlla_config, ig_account, ora_locale,
                    ig_get, ig_post, leggi_stato, oggi, salva_stato, segnala)

ESTENSIONI = (".jpg", ".jpeg")
MAX_BYTE_INSTAGRAM = 8 * 1024 * 1024


def url_pubblico(foto):
    rel = urllib.parse.quote(foto.relative_to(ROOT).as_posix())
    base = CONFIG.get("url_base_media", "").strip()
    if base:
        return f"{base.rstrip('/')}/{rel}"
    repo = os.environ.get("GITHUB_REPOSITORY")
    ramo = os.environ.get("GITHUB_REF_NAME", "main")
    if not repo:
        return f"(url-di-prova)/{rel}"
    return f"https://raw.githubusercontent.com/{repo}/{ramo}/{rel}"


def problema_foto(foto, tipo):
    """Controlla dimensione e proporzioni. Restituisce un messaggio d'errore o None."""
    if foto.stat().st_size > MAX_BYTE_INSTAGRAM:
        return "il file supera 8 MB"
    try:
        from PIL import Image
    except ImportError:
        return None
    with Image.open(foto) as im:
        if im.format != "JPEG":
            return f"il file non è un vero JPEG (è {im.format})"
        larghezza, altezza = im.size
    rapporto = larghezza / altezza
    if tipo == "post" and not (0.8 <= rapporto <= 1.91):
        return (f"proporzioni {larghezza}x{altezza} non accettate per i post "
                "(servono tra 4:5 verticale e 1.91:1 orizzontale)")
    return None


def immagine_per_claude(foto):
    dati = foto.read_bytes()
    try:
        from PIL import Image
        with Image.open(foto) as im:
            im = im.convert("RGB")
            im.thumbnail((1568, 1568))
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=85)
            dati = buf.getvalue()
    except ImportError:
        if len(dati) > 4_500_000:
            return None
    return base64.b64encode(dati).decode()


def scrivi_didascalia(foto, note):
    p = CONFIG["post"]
    istruzioni = (
        "Scrivi la didascalia per questo post Instagram, basandoti su ciò che si vede nella foto.\n"
        + (f"Note dell'autore sul post: {note}\n" if note else "")
        + f"Lunghezza: {p['lunghezza_didascalia']}. Chiudi con un invito all'azione breve. "
        f"Alla fine aggiungi questi hashtag: {' '.join(p['hashtag_fissi'])} "
        f"più al massimo {p['hashtag_extra']} hashtag pertinenti. "
        "Rispondi SOLO con il testo della didascalia, senza virgolette e senza commenti."
    )
    contenuto = []
    img = immagine_per_claude(foto)
    if img:
        contenuto.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": img}})
    contenuto.append({"type": "text", "text": istruzioni})
    return claude(contesto_pagina(), contenuto)[:2200]


def pubblica_su_instagram(ig_id, url, tipo, didascalia):
    params = {"image_url": url}
    if tipo == "storia":
        params["media_type"] = "STORIES"
    else:
        params["caption"] = didascalia
    contenitore = ig_post(f"{ig_id}/media", **params)["id"]
    for _ in range(36):
        stato = ig_get(contenitore, fields="status_code").get("status_code")
        if stato == "FINISHED":
            break
        if stato in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram non ha accettato il file (stato: {stato})")
        time.sleep(5)
    else:
        raise RuntimeError("Instagram non ha finito di elaborare il file in tempo")
    return ig_post(f"{ig_id}/media_publish", creation_id=contenitore)["id"]


def sposta(foto, note_file, destinazione):
    cartella = ROOT / "contenuti" / destinazione
    cartella.mkdir(parents=True, exist_ok=True)
    prefisso = date.today().isoformat() + "_"
    for f in (foto, note_file):
        if f.exists():
            shutil.move(str(f), str(cartella / (prefisso + f.name)))


def avviso_coda(tipo, rimasti):
    soglia = CONFIG.get("avviso_coda_sotto", 3)
    if rimasti >= soglia:
        return
    avvisi = leggi_stato("avvisi.json", {})
    ultimo = avvisi.get(tipo)
    if ultimo and (date.fromisoformat(oggi()) - date.fromisoformat(ultimo)).days < 3:
        return
    cartella = "contenuti/post" if tipo == "post" else "contenuti/storie"
    segnala(f"Coda {tipo} quasi vuota: {rimasti} rimasti",
            f"Nella cartella `{cartella}` restano {rimasti} foto. Caricane altre per non fermare le pubblicazioni.")
    if not PROVA:
        avvisi[tipo] = oggi()
        salva_stato("avvisi.json", avvisi)


def fascia_oraria_da_fare():
    """Restituisce la fascia (es. '2026-12-13 18:00') se è ora di pubblicare, altrimenti None.
    Pubblica se sono passati al massimo 90 minuti dall'orario e quella fascia non è già stata fatta
    (GitHub a volte avvia i lavori programmati con qualche minuto di ritardo)."""
    adesso = ora_locale()
    fatte = leggi_stato("fasce_storie.json", [])
    for orario in sorted(CONFIG["storie"]["orari"], reverse=True):
        h, m = (int(x) for x in orario.split(":"))
        inizio = adesso.replace(hour=h, minute=m, second=0, microsecond=0)
        if inizio <= adesso:
            fascia = f"{adesso.date().isoformat()} {orario}"
            if (adesso - inizio).total_seconds() <= 90 * 60 and fascia not in fatte:
                return fascia
            return None
    return None


def segna_fascia(fascia):
    fatte = leggi_stato("fasce_storie.json", [])
    salva_stato("fasce_storie.json", (fatte + [fascia])[-60:])


def main():
    controlla_config()
    tipo = sys.argv[1] if len(sys.argv) > 1 else "storia"
    if tipo not in ("post", "storia"):
        sys.exit("Uso: python bot/pubblica.py post|storia")

    fascia = None
    if tipo == "storia" and os.environ.get("FORZA", "") != "1":
        fascia = fascia_oraria_da_fare()
        if not fascia:
            print("Non è uno degli orari delle storie (o la storia di questa fascia è già uscita).")
            return
        print(f"Fascia oraria: {fascia}")

    cartella = ROOT / "contenuti" / ("post" if tipo == "post" else "storie")
    cartella.mkdir(parents=True, exist_ok=True)
    coda = sorted(f for f in cartella.iterdir() if f.is_file() and f.suffix.lower() in ESTENSIONI)
    if not coda:
        print(f"Niente in coda in {cartella.relative_to(ROOT)}.")
        avviso_coda(tipo, 0)
        return

    foto = coda[0]
    note_file = foto.with_suffix(".txt")
    note = note_file.read_text(encoding="utf-8").strip() if note_file.exists() else ""
    print(f"Prossimo contenuto ({tipo}): {foto.name}")

    errore = problema_foto(foto, tipo)
    if errore:
        print(f"Foto scartata: {errore}")
        if not PROVA:
            sposta(foto, note_file, "errori")
        segnala(f"Foto scartata: {foto.name}",
                f"Non ho pubblicato `{foto.name}` perché {errore}.\n"
                "L'ho spostata in `contenuti/errori`. Sistemala e rimettila in coda.")
        return

    didascalia = ""
    if tipo == "post":
        if note.upper().startswith("DIDASCALIA PRONTA"):
            didascalia = note.split("\n", 1)[1].strip() if "\n" in note else ""
        else:
            didascalia = scrivi_didascalia(foto, note)
        print(f"--- Didascalia ---\n{didascalia}\n------------------")

    url = url_pubblico(foto)
    if PROVA:
        print(f"[PROVA] Avrei pubblicato {foto.name} come {tipo} da {url}. Non è stato pubblicato niente.")
        return

    ig_id, _ = ig_account()
    try:
        media_id = pubblica_su_instagram(ig_id, url, tipo, didascalia)
    except RuntimeError as e:
        sposta(foto, note_file, "errori")
        segnala(f"Pubblicazione non riuscita: {foto.name}",
                f"Errore: {e}\n\nHo spostato il file in `contenuti/errori`. Controllalo e rimettilo in coda.")
        return

    print(f"Pubblicato! id {media_id}")
    if fascia:
        segna_fascia(fascia)
    sposta(foto, note_file, "pubblicati")
    registro = leggi_stato("pubblicati.json", [])
    voce = {"data": oggi(), "ora": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "tipo": tipo, "file": foto.name, "id": media_id, "didascalia": didascalia}
    if tipo == "storia" and note:
        voce["messaggio"] = note  # messaggio privato per chi risponde a questa storia
    registro.append(voce)
    salva_stato("pubblicati.json", registro[-500:])
    avviso_coda(tipo, len(coda) - 1)


if __name__ == "__main__":
    main()
