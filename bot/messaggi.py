"""Manda un messaggio privato a chi risponde a una storia.

- Il testo del messaggio è nel file .txt con lo stesso nome della foto della storia
  (es. contenuti/storie/01_birra.jpg  →  contenuti/storie/01_birra.txt).
- Se alla persona la pagina ha già scritto negli ultimi N giorni (config: giorni_tra_messaggi),
  non le riscrive.
- Instagram permette di rispondere solo entro 24 ore dal messaggio della persona.
- Alla prima esecuzione segna i messaggi esistenti come già visti, senza scrivere a nessuno.
"""
import hashlib
from datetime import datetime, timedelta, timezone

from common import (CONFIG, PROVA, controlla_config, data_ig, ig_account, ig_get, ig_post_json,
                    leggi_stato, salva_stato)

FINESTRA = timedelta(hours=23, minutes=30)  # un po' meno di 24 ore, per sicurezza


def anonimo(valore):
    """Il repository è pubblico: salvo solo un codice anonimo al posto degli id delle persone."""
    return hashlib.sha256(str(valore).encode()).hexdigest()[:20]


def taglia_1000_byte(testo):
    dati = testo.encode("utf-8")[:1000]
    return dati.decode("utf-8", errors="ignore")


def storie_recenti(ora):
    """Storie pubblicate dal bot negli ultimi 2 giorni, dalla più recente."""
    registro = leggi_stato("pubblicati.json", [])
    storie = [v for v in registro if v.get("tipo") == "storia" and v.get("ora")]
    storie = [v for v in storie if ora - datetime.fromisoformat(v["ora"]) < timedelta(days=2)]
    return sorted(storie, key=lambda v: v["ora"], reverse=True)


def storia_di_riferimento(msg, storie, campo_story_disponibile=True):
    """Trova a quale storia si riferisce il messaggio: prima per id, poi per orario."""
    risposta_a = ((msg.get("story") or {}).get("reply_to") or {})
    sid = str(risposta_a.get("id", ""))
    for v in storie:
        if sid and str(v.get("id")) == sid:
            return v
    if campo_story_disponibile and CONFIG["messaggi"].get("solo_risposte_alle_storie", True) and not risposta_a:
        return None
    quando = data_ig(msg["created_time"])
    for v in storie:  # la storia che era online quando è arrivato il messaggio
        pubblicata = datetime.fromisoformat(v["ora"])
        if pubblicata <= quando < pubblicata + timedelta(hours=24):
            return v
    return None


def leggi_messaggio(mid, con_storia):
    campi = "id,created_time,from,message" + (",story" if con_storia else "")
    return ig_get(mid, fields=campi)


def main():
    controlla_config()
    cfg = CONFIG["messaggi"]
    giorni = cfg.get("giorni_tra_messaggi", 5)
    stato = leggi_stato("messaggi.json", {"inizializzato": False, "gestiti": [], "ultimo_invio": {}})
    gestiti = list(stato["gestiti"])
    visti = set(gestiti)
    ultimo_invio = dict(stato["ultimo_invio"])
    ora = datetime.now(timezone.utc)
    storie = storie_recenti(ora)

    ig_id, _ = ig_account()
    conversazioni = ig_get("me/conversations", platform="instagram", fields="id,updated_time").get("data", [])
    conversazioni = [c for c in conversazioni if ora - data_ig(c["updated_time"]) < FINESTRA]
    print(f"Conversazioni attive nelle ultime 24 ore: {len(conversazioni)}")

    con_storia = True
    da_valutare = []  # (messaggio, ultimo messaggio inviato dalla pagina in questa conversazione)
    for conv in conversazioni:
        elenco = ig_get(conv["id"], fields="messages").get("messages", {}).get("data", [])[:20]
        dettagli = []
        for m in elenco:
            try:
                dettagli.append(leggi_messaggio(m["id"], con_storia))
            except RuntimeError as e:
                if con_storia and "story" in str(e):
                    con_storia = False  # questa versione dell'API non dà il campo "story": uso l'orario
                    print("Nota: Instagram non indica a quale storia si risponde, uso l'orario.")
                    dettagli.append(leggi_messaggio(m["id"], False))
                else:
                    print(f"Messaggio {m['id']} non leggibile: {e}")
        nostri = [data_ig(d["created_time"]) for d in dettagli if str(d.get("from", {}).get("id")) == ig_id]
        ultimo_nostro = max(nostri) if nostri else None
        for d in dettagli:
            if anonimo(d["id"]) in visti or str(d.get("from", {}).get("id")) == ig_id:
                continue
            da_valutare.append((d, ultimo_nostro))

    if not stato["inizializzato"]:
        print(f"Prima esecuzione: segno come già visti {len(da_valutare)} messaggi, senza scrivere a nessuno.")
        gestiti += [anonimo(d["id"]) for d, _ in da_valutare]
        if not PROVA:
            salva_stato("messaggi.json", {"inizializzato": True, "gestiti": gestiti[-5000:], "ultimo_invio": ultimo_invio})
        return

    da_valutare.sort(key=lambda x: x[0]["created_time"])
    for d, ultimo_nostro in da_valutare:
        visti.add(anonimo(d["id"]))
        gestiti.append(anonimo(d["id"]))
        mittente = d.get("from", {})
        uid, nome = str(mittente.get("id", "")), mittente.get("username", "utente")
        if not uid or ora - data_ig(d["created_time"]) > FINESTRA:
            continue
        chi = f"@{nome[:2]}***"  # i log di un repository pubblico sono visibili a tutti
        storia = storia_di_riferimento(d, storie, con_storia)
        if not storia or not storia.get("messaggio"):
            continue
        # Regola dei N giorni: controlla sia i messaggi mandati dal bot sia quelli scritti a mano
        precedenti = [ultimo_nostro] if ultimo_nostro else []
        if anonimo(uid) in ultimo_invio:
            precedenti.append(datetime.fromisoformat(ultimo_invio[anonimo(uid)]))
        if precedenti and ora - max(precedenti) < timedelta(days=giorni):
            print(f"{chi}: gli abbiamo già scritto negli ultimi {giorni} giorni, salto.")
            continue
        testo = taglia_1000_byte(storia["messaggio"].replace("{nome}", nome))
        if PROVA:
            print(f"[PROVA] A {chi} (risposta alla storia {storia['file']}) manderei: {storia['messaggio'][:200]}")
        else:
            try:
                ig_post_json(f"{ig_id}/messages", {"recipient": {"id": uid}, "message": {"text": testo}})
            except RuntimeError as e:
                print(f"Invio a {chi} non riuscito: {e}")
                continue
            print(f"Messaggio mandato a {chi} (storia {storia['file']}).")
        ultimo_invio[anonimo(uid)] = ora.isoformat(timespec="seconds")

    # dimentica chi non ha ricevuto messaggi da più di 60 giorni
    ultimo_invio = {k: v for k, v in ultimo_invio.items() if ora - datetime.fromisoformat(v) < timedelta(days=60)}
    if not PROVA:
        salva_stato("messaggi.json", {"inizializzato": True, "gestiti": gestiti[-5000:], "ultimo_invio": ultimo_invio})


if __name__ == "__main__":
    main()
