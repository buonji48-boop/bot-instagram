"""Legge i commenti nuovi sotto gli ultimi post e decide cosa fare:
- rispondi: risponde da solo (domande semplici, complimenti, saluti)
- segnala:  apre una segnalazione su GitHub (ti arriva una email) e lascia a te la risposta
- ignora:   spam e simili

Alla prima esecuzione segna come "già visti" i commenti esistenti, senza rispondere.
"""
import json
from datetime import datetime, timedelta, timezone

from common import (CONFIG, PROVA, aggiungi_statistica, claude, contesto_pagina, controlla_config, ig_account, ig_get,
                    ig_post, leggi_stato, salva_stato, segnala)

ISTRUZIONI = """Ti arriva un commento lasciato sotto un post della pagina. Decidi cosa fare e rispondi
SOLO con un oggetto JSON, senza altro testo:
{"azione": "rispondi" oppure "segnala" oppure "ignora", "risposta": "testo"}

- "rispondi": domande semplici, complimenti, saluti, commenti positivi. Risposta breve (massimo
  2 frasi), cordiale, nel tono della pagina, al massimo una emoji. Se per rispondere serve
  un'informazione che NON è nelle informazioni utili, scegli "segnala".
- "segnala": lamentele, critiche, problemi avuti a una serata, domande a cui non sai rispondere
  con certezza, argomenti delicati, e questi argomenti: ARGOMENTI.
- Per prenotazioni, liste, tavoli e biglietti: rispondi tu, ma invita sempre a scrivere in DM.
- "ignora": spam, pubblicità di altri account, link sospetti, commenti offensivi o senza senso.

Per "segnala" e "ignora" lascia "risposta" vuota."""


def data_ig(testo):
    return datetime.strptime(testo, "%Y-%m-%dT%H:%M:%S%z")


def decidi(post, commento):
    cfg = CONFIG["commenti"]
    sistema = contesto_pagina() + "\n\n" + ISTRUZIONI.replace("ARGOMENTI", ", ".join(cfg["argomenti_da_segnalare"]))
    testo = (f"Didascalia del post: {(post.get('caption') or '')[:800]}\n\n"
             f"Commento di @{commento.get('username', 'utente')}: {commento.get('text', '')}")
    risposta = claude(sistema, testo, max_tokens=300)
    try:
        dati = json.loads(risposta[risposta.index("{"): risposta.rindex("}") + 1])
    except ValueError:
        return {"azione": "segnala", "risposta": ""}
    if dati.get("azione") not in ("rispondi", "segnala", "ignora"):
        dati["azione"] = "segnala"
    return dati


def main():
    controlla_config()
    cfg = CONFIG["commenti"]
    stato = leggi_stato("commenti.json", {"inizializzato": False, "gestiti": []})
    gestiti = list(stato["gestiti"])
    visti = set(gestiti)

    def segna(cid):
        if cid not in visti:
            visti.add(cid)
            gestiti.append(cid)

    ig_id, username = ig_account()
    limite = datetime.now(timezone.utc) - timedelta(days=cfg["giorni_indietro"])
    media = ig_get(f"{ig_id}/media", fields="id,caption,permalink,timestamp",
                   limit=cfg["post_da_controllare"]).get("data", [])

    nuovi = []
    for post in media:
        commenti = ig_get(f"{post['id']}/comments", fields="id,text,username,timestamp", limit=50).get("data", [])
        for c in commenti:
            if c["id"] in visti:
                continue
            if c.get("username", "").lower() == username.lower() or data_ig(c["timestamp"]) < limite:
                segna(c["id"])
                continue
            nuovi.append((post, c))

    if not stato["inizializzato"]:
        print(f"Prima esecuzione: segno come già visti {len(nuovi)} commenti esistenti, senza rispondere.")
        for _, c in nuovi:
            segna(c["id"])
        if not PROVA:
            salva_stato("commenti.json", {"inizializzato": True, "gestiti": gestiti[-5000:]})
        return

    nuovi.sort(key=lambda pc: pc[1]["timestamp"])
    print(f"Commenti nuovi: {len(nuovi)}")
    for post, c in nuovi[: cfg["max_risposte_per_giro"]]:
        try:
            decisione = decidi(post, c)
            azione, testo = decisione["azione"], (decisione.get("risposta") or "").strip()
            autore = c.get("username", "utente")
            if azione == "rispondi" and testo:
                if cfg.get("menziona_utente", True):
                    testo = f"@{autore} {testo}"
                if PROVA:
                    print(f"[PROVA] A @{autore} («{c.get('text', '')}») risponderei: {testo}")
                else:
                    ig_post(f"{c['id']}/replies", message=testo)
                    aggiungi_statistica("statistiche_commenti.json", "risposte")
                    print(f"Risposto a @{autore}: {testo}")
            elif azione == "segnala":
                aggiungi_statistica("statistiche_commenti.json", "segnalati")
                segnala(f"Commento da controllare di @{autore}",
                        f"Post: {post.get('permalink', '')}\n\n> {c.get('text', '')}\n\n"
                        "Rispondi tu dall'app Instagram, poi chiudi questa segnalazione.")
            else:
                aggiungi_statistica("statistiche_commenti.json", "ignorati")
                print(f"Ignorato commento di @{autore}: {c.get('text', '')[:80]}")
            segna(c["id"])
        except Exception as e:  # un commento problematico non deve bloccare gli altri
            print(f"Errore sul commento {c.get('id')}: {e} (riprovo al prossimo giro)")

    if not PROVA:
        salva_stato("commenti.json", {"inizializzato": True, "gestiti": gestiti[-5000:]})


if __name__ == "__main__":
    main()
