"""Funzioni condivise dal bot: configurazione, chiamate HTTP, Instagram, Claude, segnalazioni."""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
PROVA = os.environ.get("PROVA", "").strip().lower() in ("1", "true", "si", "sì", "yes")
IG_API = f"https://graph.instagram.com/{CONFIG.get('versione_api_instagram', 'v26.0')}"


def controlla_config():
    testo = json.dumps(CONFIG, ensure_ascii=False)
    if "SCRIVI QUI" in testo:
        sys.exit("ERRORE: compila prima config.json (ci sono ancora campi 'SCRIVI QUI').")


def segreto(nome):
    valore = os.environ.get(nome, "").strip()
    if not valore:
        sys.exit(f"ERRORE: manca '{nome}'. Aggiungilo in Settings → Secrets and variables → Actions.")
    return valore


def richiesta(metodo, url, params=None, json_body=None, form=None, headers=None):
    """Chiamata HTTP che restituisce il JSON della risposta. Non stampa mai i token."""
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    h = dict(headers or {})
    data = None
    if json_body is not None:
        data = json.dumps(json_body).encode("utf-8")
        h["Content-Type"] = "application/json"
    elif form is not None:
        data = urllib.parse.urlencode(form).encode("utf-8")
        h["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=data, headers=h, method=metodo)
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            testo = r.read().decode("utf-8")
            return json.loads(testo) if testo else {}
    except urllib.error.HTTPError as e:
        dettaglio = e.read().decode("utf-8", errors="replace")[:1000]
        raise RuntimeError(f"{metodo} {url.split('?')[0]} → HTTP {e.code}: {dettaglio}") from None


# ---------- Instagram ----------

def _ig_auth():
    return {"Authorization": f"Bearer {segreto('IG_ACCESS_TOKEN')}"}


def ig_get(percorso, **params):
    return richiesta("GET", f"{IG_API}/{percorso}", params=params, headers=_ig_auth())


def ig_post(percorso, **dati):
    return richiesta("POST", f"{IG_API}/{percorso}", form=dati, headers=_ig_auth())


def ig_post_json(percorso, corpo):
    return richiesta("POST", f"{IG_API}/{percorso}", json_body=corpo, headers=_ig_auth())


def data_ig(testo):
    """Converte le date di Instagram (es. 2026-12-01T22:10:05+0000) in datetime."""
    from datetime import datetime as _dt
    return _dt.strptime(testo, "%Y-%m-%dT%H:%M:%S%z")


def ig_account():
    """Restituisce (id account Instagram, username)."""
    r = ig_get("me", fields="user_id,username")
    return str(r.get("user_id") or r["id"]), r.get("username", "")


# ---------- Claude ----------

def claude(sistema, contenuto, max_tokens=700):
    corpo = {
        "model": CONFIG.get("modello_claude", "claude-sonnet-5-5"),
        "max_tokens": max_tokens,
        "system": sistema,
        "messages": [{"role": "user", "content": contenuto}],
    }
    r = richiesta(
        "POST",
        "https://api.anthropic.com/v1/messages",
        json_body=corpo,
        headers={"x-api-key": segreto("ANTHROPIC_API_KEY"), "anthropic-version": "2023-06-01"},
    )
    return "".join(b.get("text", "") for b in r.get("content", []) if b.get("type") == "text").strip()


GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto",
        "settembre", "ottobre", "novembre", "dicembre"]


def ora_locale():
    from zoneinfo import ZoneInfo
    return datetime.now(ZoneInfo(CONFIG.get("fuso_orario", "Europe/Rome")))


def leggi_serate():
    """Righe attive di serate.txt (quelle che non iniziano con #)."""
    p = ROOT / "serate.txt"
    if not p.exists():
        return []
    righe = [r.strip() for r in p.read_text(encoding="utf-8").splitlines()]
    return [r for r in righe if r and not r.startswith("#")]


def link_whatsapp():
    numero = "".join(c for c in os.environ.get("WHATSAPP_NUMERO", "") if c.isdigit())
    if not numero:
        return ""
    if len(numero) == 10:  # numero italiano senza prefisso
        numero = "39" + numero
    testo = CONFIG["prenotazioni"].get("messaggio_precompilato", "Ciao! Ti scrivo tramite Zyro")
    return f"https://wa.me/{numero}?text={urllib.parse.quote(testo)}"


def contesto_pagina(canale="commenti"):
    p = CONFIG["pagina"]
    pr = CONFIG["prenotazioni"]
    adesso = ora_locale()
    oggi_txt = f"{GIORNI[adesso.weekday()]} {adesso.day} {MESI[adesso.month - 1]} {adesso.year}, ore {adesso:%H:%M}"
    serate = leggi_serate()
    elenco = "\n".join(f"- {s}" for s in serate) if serate else (
        "(nessuna serata in programma al momento: di' che le prossime date escono a breve)")
    link = link_whatsapp()
    if canale == "messaggi" and link:
        frase = pr.get("frase_prenotazione", "Se vuoi confermare la tua prenotazione scrivi a questo numero:")
        come_prenotare = (f"scrivi ESATTAMENTE questa frase seguita dal link, su una riga a parte: "
                          f"\"{frase} {link}\". Non nominare mai persone per nome")
    else:
        come_prenotare = "digli di scriverci in DM (messaggio privato) per prenotare"
    return (
        f"Gestisci la pagina Instagram \"{p['nome']}\".\n"
        f"Di cosa si tratta: {p['descrizione']}\n"
        f"Tono di voce: {p['tono']}\n"
        f"Scrivi sempre e solo in {p.get('lingua', 'italiano')}.\n"
        f"Oggi è {oggi_txt} (ora di Roma). Ignora le serate con data già passata.\n\n"
        f"SERATE IN PROGRAMMA E BIGLIETTI DISPONIBILI (aggiornati in tempo reale):\n{elenco}\n\n"
        f"Altre informazioni: {p['informazioni_utili']}\n\n"
        "REGOLE IMPORTANTI:\n"
        "- Usa SOLO le informazioni scritte qui. Non inventare mai serate, locali, prezzi, orari, "
        "liste, sconti o altri dettagli. Se non sai una cosa, dillo e invita a chiedere al momento della prenotazione.\n"
        "- Tu NON prenoti, NON vendi, NON confermi e NON riservi mai biglietti, tavoli o posti in lista. "
        "La prenotazione finale la fa sempre una persona dello staff.\n"
        "- Non dire mai che un biglietto è disponibile se la serata è SOLD OUT o ha 0 biglietti: "
        "in quel caso dillo e proponi le altre serate con posti.\n"
        f"- Quando qualcuno vuole prenotare o comprare per una serata con posti disponibili, {come_prenotare}."
    )


# ---------- Stato (salvato nel repository) ----------

def leggi_stato(nome, predefinito):
    p = ROOT / "stato" / nome
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else predefinito


def salva_stato(nome, dati):
    p = ROOT / "stato" / nome
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(dati, ensure_ascii=False, indent=2), encoding="utf-8")


def oggi():
    return datetime.now(timezone.utc).date().isoformat()


# ---------- Segnalazioni (Issue su GitHub → ti arriva una email) ----------

def segnala(titolo, testo):
    repo = os.environ.get("GITHUB_REPOSITORY")
    token = os.environ.get("GITHUB_TOKEN")
    if PROVA or not repo or not token:
        print(f"[SEGNALAZIONE] {titolo}\n{testo}\n")
        return
    richiesta(
        "POST",
        f"https://api.github.com/repos/{repo}/issues",
        json_body={"title": titolo, "body": testo},
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
    )
    print(f"Segnalazione aperta: {titolo}")
