# Bot Instagram di Zyro (zyro_event)

Il bot gira gratis su GitHub Actions e fa tutto da solo:

| Cosa | Quando | Come |
|---|---|---|
| **Storie** | ogni giorno alle **12:00, 18:00, 21:00** | pubblica la prima foto in coda in `contenuti/storie` |
| **Messaggi privati** | ogni 15 minuti | risponde alle domande sulle serate usando `serate.txt`. Per prenotare manda il tuo link WhatsApp con il messaggio "Ciao! Ti scrivo tramite Zyro" già scritto. **Non prenota e non conferma mai niente**: la prenotazione finale la fai tu |
| **Risposte alle storie** | ogni 15 minuti | a chi risponde a una storia manda il messaggio che hai scritto per quella storia (se negli ultimi 5 giorni non gli avete già scritto) |
| **Commenti** | ogni 30 minuti | risponde ai commenti e per prenotare invita a scrivere in DM. Reclami e situazioni delicate te li segnala via email |

Ogni 15 giorni rinnova da solo il token di Instagram.

---

## Le 2 cose che fai tu

### 1. Aggiornare le serate e i biglietti → `serate.txt`
Dall'app GitHub o dal browser: apri il repository → `serate.txt` → icona matita → modifica → **Commit changes**.
Una riga per serata, per esempio:
```
Sab 20 dicembre | ZYRO NIGHT | Nome Locale, Testaccio | dalle 23:30 | Biglietti rimasti: 40 | 15€ con drink
Ven 26 dicembre | XMAS PARTY | Nome Locale, Parioli | dalle 23:30 | SOLD OUT
```
Il bot lo rilegge **ogni 15 minuti**. Quando i biglietti stanno per finire, scrivi SOLD OUT con un po' di anticipo: così nessuno riceve il link per una serata piena.

### 2. Caricare le storie → `contenuti/storie`
- Foto `.jpg` verticali (1080x1920). Escono in ordine alfabetico: chiamale `001_...`, `002_...`.
- Servono **3 storie al giorno**, cioè 21 a settimana. Quando ne restano meno di 3 ti arriva una email. Se la cartella è vuota, il bot salta quella storia.
- Messaggio per chi risponde alla storia (facoltativo): un `.txt` con lo stesso nome, per esempio `001_sabato.jpg` + `001_sabato.txt` con dentro `Ciao {nome}! Sabato si spacca 🔥 Vuoi entrare in lista? Dimmi quanti siete`. `{nome}` diventa il nome utente.
- Nella storia metti un invito a rispondere, per esempio "Rispondi a questa storia per entrare in lista 🔥".

---

## Configurazione (una volta sola)

### A. Account Instagram
1. Il tipo di account deve essere **Azienda** (Impostazioni → Tipo di account e strumenti).
2. Impostazioni → **Messaggi e risposte alle storie** → **Strumenti collegati** → attiva **Consenti l'accesso ai messaggi**.

### B. App su Meta for Developers (dal computer)
1. **developers.facebook.com** → My Apps → **Create App** (tipo *Business*).
2. Aggiungi il prodotto **Instagram** → **API setup with Instagram login**.
3. In "Generate access tokens" clicca **Add account** e accedi con zyro_event.
4. Permessi: `instagram_business_basic`, `instagram_business_content_publish`, `instagram_business_manage_comments`, `instagram_business_manage_messages`.
5. **Generate token** e copialo: è il tuo `IG_ACCESS_TOKEN`.

Dato che il bot gestisce solo il tuo account, non serve la revisione di Meta. I menu di Meta cambiano spesso: se qualcosa non corrisponde, chiedi a Claude con uno screenshot.

### C. Chiave di Claude
**console.anthropic.com** → API Keys → **Create Key**: è il tuo `ANTHROPIC_API_KEY`. In Billing aggiungi un po' di credito.

### D. Token GitHub (per il rinnovo automatico del token Instagram)
GitHub → foto profilo → Settings → Developer settings → **Fine-grained tokens** → Generate new token.
Repository: solo `bot-instagram`. Permissions: **Secrets → Read and write**. Copialo: è il tuo `GH_PAT`.

### E. Inserisci i 4 Secrets
Repository → **Settings → Secrets and variables → Actions → New repository secret**:
- `IG_ACCESS_TOKEN`
- `ANTHROPIC_API_KEY`
- `GH_PAT`
- `WHATSAPP_NUMERO`: il tuo numero, per esempio `3331234567`. Sta nei Secrets e non nei file, così nel repository pubblico non lo vede nessuno.

Poi vai in **Settings → Actions → General → Workflow permissions** e scegli **Read and write permissions**.

### F. Meta Business Suite
Disattiva le risposte automatiche ai messaggi, sennò si sovrappongono a quelle del bot.

### G. Prova
In **Actions** apri ogni workflow → **Run workflow** con "Modalità prova" spuntato:
- **Rispondi ai messaggi** e **Rispondi ai commenti**: la prima volta segnano come già visto tutto quello che c'è, dalla seconda mostrano cosa risponderebbero senza mandare niente.
- **Pubblica storia**: mostra quale foto pubblicherebbe.

Se va tutto bene, il bot parte da solo agli orari previsti.

---

## Da sapere
- **Se rispondi tu a mano** in una chat, il bot non scrive in quella chat per 12 ore (`pausa_ore_se_rispondi_tu` in `config.json`).
- **Chat delicate** (reclami, problemi a una serata, sicurezza, chi chiede di parlare con una persona): il bot non risponde e le lascia a te. Le trovi tra i messaggi non letti su Instagram.
- Instagram permette di rispondere solo entro **24 ore** dall'ultimo messaggio della persona, e non permette di scrivere per primi.
- Il bot risponde entro circa 15 minuti (a volte GitHub ritarda un po').
- Il repository è pubblico: il bot non salva e non scrive nei log nomi o testi dei messaggi privati. Ma non mettere dati privati in `serate.txt` o `config.json`.
- **Fermare il bot:** Actions → scegli il workflow → `···` → **Disable workflow**.
- **Cambiare gli orari delle storie:** `config.json` → `storie` → `orari`. Se aggiungi orari diversi da 12, 18 e 21, chiedi a Claude di aggiornare anche il file `.github/workflows/pubblica-storie.yml`.
