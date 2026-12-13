"""Risponde ai messaggi privati (DM) su Instagram.

- Risponde a tutte le domande usando le informazioni di config.json e serate.txt.
- Non prenota mai: raccoglie serata, persone, nome (e codice promoter) e poi manda il link
  WhatsApp con il messaggio già scritto (secret WHATSAPP_NUMERO).
- A chi risponde a una storia manda prima il messaggio scritto per quella storia
  (file .txt con lo stesso nome della foto), ma solo se negli ultimi N giorni
  la pagina non gli ha già scritto.
- Se in una chat rispondi tu a mano, il bot si fa da parte per qualche ora.
- Instagram permette di rispondere solo entro 24 ore dall'ultimo messaggio della persona.
- Il repository è pubblico: niente nomi o testi dei messaggi nei file o nei log.
"""
import hashlib
import json
from datetime import datetime, timedelta, timezone

from common import (CONFIG, PROVA, aggiungi_statistica, claude, contesto_pagina, controlla_config, data_ig,
                    ig_account, ig_get, ig_post_json, leggi_stato, link_whatsapp, salva_stato)

STAT = "statistiche_messaggi.json"

FINESTRA = timedelta(hours=23, minutes=30)  # un po' meno di 24 ore, per sicurezza

ISTRUZIONI_DM = """Stai rispondendo in chat privata (DM di Instagram) a un ragazzo o una ragazza.
Ti arriva la conversazione recente. Rispondi all'ultimo messaggio (o agli ultimi messaggi) del cliente.

Rispondi SOLO con un oggetto JSON, senza altro testo:
{"azione": "rispondi" | "prenota" | "tavolo" | "lavoro" | "lascia" | "niente",
 "risposta": "testo",
 "prenotazione": {"serata": "", "persone": "", "nome": "", "codice_promoter": ""},
 "non_so": ""}

- "rispondi": quasi sempre. Messaggio breve come in chat (1-3 frasi), naturale, niente elenchi lunghi.
- Quando il cliente vuole prenotare, PRIMA raccogli questi dati, chiedendone al massimo due per volta:
  1) quale serata (deve essere nella lista e con posti disponibili),
  2) quante persone,
  3) a che nome.
  CODICE_PROMOTER
- "prenota": solo quando hai serata, persone e nome. In "risposta" scrivi un breve riepilogo
  (es. "Perfetto! Sabato ZYRO NIGHT, 4 persone a nome Marco 🔥"). NON scrivere link o numeri:
  il link per confermare lo aggiunge il sistema. Compila "prenotazione" con i dati raccolti
  (nome della serata scritto come nella lista).
- "tavolo": appena il cliente chiede di prenotare un tavolo (anche senza altri dati). In "risposta" scrivi
  una frase breve (es. "Per i tavoli ti segue direttamente lo staff 🔥"); se sai la serata mettila in
  prenotazione.serata. Il link lo aggiunge il sistema.
- "lavoro": quando il cliente chiede di lavorare con voi o di diventare PR/promoter. Se non sai ancora come
  si chiama, prima chiediglielo con "rispondi". Quando sai il nome, usa "lavoro", metti il nome in
  prenotazione.nome e in "risposta" una frase breve (es. "Grande! Scrivi allo staff qui sotto 💪").
  Il link lo aggiunge il sistema.
- "lascia": la chat la gestisce lo staff: reclami, problemi avuti a una serata, sicurezza, malori,
  risse, oggetti smarriti, situazioni delicate, insulti, o se il cliente chiede di parlare con una persona.
  In questo caso non rispondere.
- "niente": il cliente ha mandato solo una reazione, un'emoji, un "ok"/"grazie" che non richiede risposta,
  oppure hai già risposto a tutto.
- "non_so": se il cliente fa una domanda a cui non puoi rispondere perché l'informazione non c'è,
  scrivi qui l'argomento in 2-4 parole (es. "parcheggio", "compleanni"), senza dati personali.
  Altrimenti lascialo vuoto.
Per "lascia" e "niente" lascia "risposta" vuota."""


def istruzioni_dm():
    promoter = CONFIG.get("promoter", {})
    if promoter and CONFIG["prenotazioni"].get("chiedi_codice_promoter", True):
        codici = ", ".join(promoter)
        riga = ("4) se lo ha, il codice del promoter che lo ha invitato (codici validi: " + codici +
                "). Chiedilo una sola volta insieme agli altri dati; se non ce l'ha va benissimo lo stesso.")
    elif promoter:
        riga = ("Se il cliente scrive un codice promoter tra questi: " + ", ".join(promoter) +
                ", mettilo in codice_promoter.")
    else:
        riga = "Lascia codice_promoter vuoto."
    return ISTRUZIONI_DM.replace("CODICE_PROMOTER", riga)


def trova_serata(nome):
    """Cerca la serata nella lista (per controllare che non sia sold out)."""
    try:
        import grafiche
        serate = grafiche.leggi()
    except Exception:
        return None
    nome = (nome or "").strip().lower()
    if not nome:
        return None
    for s in serate:
        if s.nome.lower() in nome or nome in s.nome.lower():
            return s
    return None


def testo_prenotazione(dati):
    """Riepilogo da mettere nel messaggio WhatsApp già scritto, e il codice promoter valido (o "")."""
    pr = dati.get("prenotazione") or {}
    promoter = {k.upper(): k for k in CONFIG.get("promoter", {})}
    codice = promoter.get(str(pr.get("codice_promoter", "")).strip().upper(), "")
    pezzi = []
    if pr.get("serata"):
        pezzi.append(f"Serata: {pr['serata']}")
    if pr.get("persone"):
        pezzi.append(f"Persone: {pr['persone']}")
    if pr.get("nome"):
        pezzi.append(f"Nome: {pr['nome']}")
    if codice:
        pezzi.append(f"Codice: {codice}")
    return " · ".join(pezzi), codice


def anonimo(valore):
    """Il repository è pubblico: salvo solo un codice anonimo al posto degli id."""
    return hashlib.sha256(str(valore).encode()).hexdigest()[:20]


def taglia_1000_byte(testo):
    return testo.encode("utf-8")[:1000].decode("utf-8", errors="ignore")


def storie_recenti(ora):
    """Storie pubblicate dal bot negli ultimi 2 giorni, dalla più recente."""
    registro = leggi_stato("pubblicati.json", [])
    storie = [v for v in registro if v.get("tipo") == "storia" and v.get("ora")]
    storie = [v for v in storie if ora - datetime.fromisoformat(v["ora"]) < timedelta(days=2)]
    return sorted(storie, key=lambda v: v["ora"], reverse=True)


def storia_di_riferimento(msg, storie, campo_story_disponibile):
    """A quale storia risponde il messaggio: prima per id, poi (se serve) per orario."""
    risposta_a = (msg.get("story") or {}).get("reply_to") or {}
    sid = str(risposta_a.get("id", ""))
    for v in storie:
        if sid and str(v.get("id")) == sid:
            return v
    if campo_story_disponibile and not risposta_a:
        return None  # messaggio normale, non una risposta a una storia
    quando = data_ig(msg["created_time"])
    for v in storie:  # la storia che era online quando è arrivato il messaggio
        pubblicata = datetime.fromisoformat(v["ora"])
        if pubblicata <= quando < pubblicata + timedelta(hours=24):
            return v
    return None


def decidi_risposta(storico, nota_extra=""):
    righe = []
    for d, nostro in storico:
        chi = "Pagina" if nostro else "Cliente"
        testo = (d.get("message") or "").strip()
        if (d.get("story") or {}).get("reply_to"):
            testo = f"(risponde a una storia) {testo}".strip()
        righe.append(f"{chi}: {testo or '(allegato, reazione o sticker)'}")
    contenuto = "Conversazione recente, dalla più vecchia alla più nuova:\n" + "\n".join(righe)
    if nota_extra:
        contenuto += "\n\n" + nota_extra
    risposta = claude(contesto_pagina("messaggi") + "\n\n" + istruzioni_dm(), contenuto, max_tokens=500)
    try:
        dati = json.loads(risposta[risposta.index("{"): risposta.rindex("}") + 1])
    except ValueError:
        return {"azione": "lascia", "risposta": ""}
    if dati.get("azione") not in ("rispondi", "prenota", "tavolo", "lavoro", "lascia", "niente"):
        dati["azione"] = "lascia"
    return dati


def main():
    controlla_config()
    cfg = CONFIG["messaggi"]
    giorni = cfg.get("giorni_tra_messaggi", 5)
    pausa = timedelta(hours=cfg.get("pausa_ore_se_rispondi_tu", 12))
    stato = leggi_stato("messaggi.json", {})
    inizializzato = stato.get("inizializzato", False)
    gestiti = list(stato.get("gestiti", []))
    visti = set(gestiti)
    inviati = list(stato.get("inviati", []))   # messaggi mandati dal bot (per distinguerli dai tuoi)
    del_bot = set(inviati)
    ultima_storia = dict(stato.get("ultimo_invio", {}))  # ultimo messaggio-storia per persona
    ora = datetime.now(timezone.utc)
    storie = storie_recenti(ora)

    def salva():
        if PROVA:
            return
        recenti = {k: v for k, v in ultima_storia.items()
                   if ora - datetime.fromisoformat(v) < timedelta(days=60)}
        salva_stato("messaggi.json", {"inizializzato": True, "gestiti": gestiti[-5000:],
                                      "inviati": inviati[-5000:], "ultimo_invio": recenti})

    def segna(mid):
        h = anonimo(mid)
        if h not in visti:
            visti.add(h)
            gestiti.append(h)

    def invia(uid, testo):
        if PROVA:
            print(f"[PROVA] Risposta: {testo[:300]}")
            return True
        try:
            r = ig_post_json(f"{ig_id}/messages", {"recipient": {"id": uid}, "message": {"text": taglia_1000_byte(testo)}})
        except RuntimeError as e:
            print(f"Invio non riuscito: {e}")
            return False
        if r.get("message_id"):
            inviati.append(anonimo(r["message_id"]))
            del_bot.add(anonimo(r["message_id"]))
        return True

    ig_id, _ = ig_account()
    conversazioni = ig_get("me/conversations", platform="instagram", fields="id,updated_time").get("data", [])
    conversazioni = [c for c in conversazioni if ora - data_ig(c["updated_time"]) < FINESTRA]
    conversazioni = conversazioni[: cfg.get("max_conversazioni_per_giro", 30)]
    print(f"Chat attive nelle ultime 24 ore: {len(conversazioni)}")

    con_storia = True
    for conv in conversazioni:
        elenco = ig_get(conv["id"], fields="messages").get("messages", {}).get("data", [])[:20]
        dettagli = []
        for m in elenco:
            campi = "id,created_time,from,message" + (",story" if con_storia else "")
            try:
                dettagli.append(ig_get(m["id"], fields=campi))
            except RuntimeError as e:
                if con_storia and "story" in str(e):
                    con_storia = False
                    print("Nota: Instagram non indica a quale storia si risponde, uso l'orario.")
                    dettagli.append(ig_get(m["id"], fields="id,created_time,from,message"))
                else:
                    print(f"Un messaggio non è leggibile: {e}")
        dettagli.sort(key=lambda d: d["created_time"])
        storico = [(d, str(d.get("from", {}).get("id")) == ig_id) for d in dettagli]

        # messaggi del cliente arrivati dopo l'ultimo messaggio della pagina
        nuovi = []
        for d, nostro in reversed(storico):
            if nostro:
                break
            nuovi.insert(0, d)
        nuovi_da_gestire = [d for d in nuovi if anonimo(d["id"]) not in visti]

        if not inizializzato or not nuovi_da_gestire:
            for d in nuovi:
                segna(d["id"])
            continue

        ultimo = nuovi_da_gestire[-1]
        uid = str(ultimo.get("from", {}).get("id", ""))
        for d in nuovi:
            segna(d["id"])
        if not uid or ora - data_ig(ultimo["created_time"]) > FINESTRA:
            continue

        # Se nelle ultime ore hai scritto tu a mano in questa chat, il bot non si intromette
        tuoi = [data_ig(d["created_time"]) for d, nostro in storico
                if nostro and anonimo(d["id"]) not in del_bot]
        if tuoi and ora - max(tuoi) < pausa:
            print("Chat gestita da te nelle ultime ore: il bot non risponde.")
            continue

        # Messaggio della storia (regola dei N giorni)
        nota = ""
        storia = None
        for d in reversed(nuovi_da_gestire):
            storia = storia_di_riferimento(d, storie, con_storia)
            if storia:
                break
        if storia and storia.get("messaggio"):
            precedenti = [data_ig(d["created_time"]) for d, nostro in storico if nostro]
            if anonimo(uid) in ultima_storia:
                precedenti.append(datetime.fromisoformat(ultima_storia[anonimo(uid)]))
            if not precedenti or ora - max(precedenti) >= timedelta(days=giorni):
                if invia(uid, storia["messaggio"].replace("{nome}", ultimo.get("from", {}).get("username", ""))):
                    ultima_storia[anonimo(uid)] = ora.isoformat(timespec="seconds")
                    aggiungi_statistica(STAT, "messaggi_storia")
                    print(f"Mandato il messaggio della storia {storia['file']}.")
                    nota = (f"La pagina ha appena mandato al cliente questo messaggio automatico: "
                            f"\"{storia['messaggio']}\". Se il cliente non ha chiesto nient'altro, scegli \"niente\".")

        if storia and storia.get("descrizione"):
            nota = (nota + "\n" if nota else "") + f"Il cliente sta rispondendo a una storia della pagina con: {storia['descrizione']}."
        try:
            decisione = decidi_risposta(storico, nota)
        except RuntimeError as e:
            print(f"Errore di Claude: {e}")
            continue
        aggiungi_statistica(STAT, "chat_gestite")
        if decisione.get("non_so"):
            aggiungi_statistica(STAT, "domande_senza_risposta", str(decisione["non_so"]).strip().lower())
        risposta = (decisione.get("risposta") or "").strip()
        if decisione["azione"] == "prenota":
            dettagli, codice = testo_prenotazione(decisione)
            serata = trova_serata((decisione.get("prenotazione") or {}).get("serata"))
            link = link_whatsapp(dettagli)
            if serata and serata.sold_out:
                # controllo di sicurezza: la lista dice SOLD OUT, quindi niente link
                risposta = (f"Mi dispiace, {serata.nome} è sold out 😔 Vuoi che ti dica le altre serate "
                            "con posti disponibili?")
                aggiungi_statistica(STAT, "richieste_sold_out", serata.nome)
            elif link:
                frase = CONFIG["prenotazioni"].get("frase_prenotazione",
                                                   "Se vuoi confermare la tua prenotazione scrivi a questo numero:")
                risposta = f"{risposta}\n\n{frase} {link}".strip()
                aggiungi_statistica(STAT, "link_mandati")
                aggiungi_statistica(STAT, "link_per_serata", (serata.nome if serata else
                                    (decisione.get("prenotazione") or {}).get("serata", "?")))
                if codice:
                    aggiungi_statistica(STAT, "link_per_promoter", codice)
            else:
                print("Manca il secret WHATSAPP_NUMERO: non posso mandare il link di prenotazione.")
            if invia(uid, risposta):
                print("Dati raccolti: mandato il link per confermare la prenotazione.")
        elif decisione["azione"] == "tavolo":
            serata_t = (decisione.get("prenotazione") or {}).get("serata", "")
            link = link_whatsapp("Richiesta tavolo" + (f" · Serata: {serata_t}" if serata_t else ""))
            if link:
                frase = CONFIG["prenotazioni"].get("frase_tavolo", "Per il tavolo scrivi direttamente a questo numero:")
                risposta = f"{risposta}\n\n{frase} {link}".strip()
                aggiungi_statistica(STAT, "richieste_tavolo")
            if invia(uid, risposta):
                print("Richiesta tavolo: mandato il link WhatsApp.")
        elif decisione["azione"] == "lavoro":
            nome_l = ((decisione.get("prenotazione") or {}).get("nome") or "").strip()
            modello = CONFIG["prenotazioni"].get("messaggio_lavoro", "Ciao sono {nome} e voglio iniziare a fare il pr")
            testo_wa = modello.replace("{nome}", nome_l) if nome_l else modello.replace(" sono {nome}", "").replace("{nome}", "")
            link = link_whatsapp(testo_completo=" ".join(testo_wa.split()))
            if link:
                frase = CONFIG["prenotazioni"].get("frase_lavoro", "Scrivi a questo numero:")
                risposta = f"{risposta}\n\n{frase} {link}".strip()
                aggiungi_statistica(STAT, "richieste_lavoro")
            if invia(uid, risposta):
                print("Richiesta di lavoro: mandato il link WhatsApp.")
        elif decisione["azione"] == "rispondi" and risposta:
            if invia(uid, risposta):
                aggiungi_statistica(STAT, "risposte")
                print("Risposta mandata.")
        elif decisione["azione"] == "lascia":
            aggiungi_statistica(STAT, "chat_lasciate_allo_staff")
            print("Chat lasciata a te (la trovi tra i messaggi non letti su Instagram).")

    if not inizializzato:
        print("Prima esecuzione: messaggi esistenti segnati come già visti, nessuna risposta mandata.")
    salva()


if __name__ == "__main__":
    main()
