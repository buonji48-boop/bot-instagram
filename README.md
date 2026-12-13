# Bot Instagram di Zyro (zyro_event)

Il bot gira gratis su GitHub Actions e fa tutto da solo:

| Cosa | Quando | Come |
|---|---|---|
| **Storie** | ogni giorno alle **12:00, 18:00, 21:00** | se hai caricato foto in `contenuti/storie` usa quelle, altrimenti **crea da solo la grafica** dalle serate: programma della settimana (12), serata in evidenza (18), ultimi biglietti (21) |
| **Messaggi privati** | ogni 15 minuti | risponde alle domande, raccoglie **serata, persone, nome e codice promoter** e poi manda il link WhatsApp per confermare. **Non prenota mai**: la conferma la fa lo staff |
| **Risposte alle storie** | ogni 15 minuti | a chi risponde a una storia manda il messaggio di quella storia (se negli ultimi 5 giorni non gli avete già scritto) |
| **Commenti** | ogni 30 minuti | risponde e per prenotare invita a scrivere in DM. Reclami e casi delicati ti arrivano via email |
| **Riepilogo** | ogni lunedì mattina | email con chat gestite, link mandati, serate più richieste, promoter, domande senza risposta |

Ogni 15 giorni rinnova da solo il token di Instagram.

---

## I primi giorni: modalità prova
Per 2-3 giorni avvia a mano **Actions → Rispondi ai messaggi → Run workflow** con "Modalità prova" spuntato. Nei risultati leggi cosa risponderebbe, senza mandare niente. Se il tono non ti convince, chiedi a Claude di sistemarlo.
⚠️ I log di un repository pubblico li può aprire chiunque abbia il link. Il bot non ci scrive nomi né messaggi dei clienti, ma le sue risposte di prova sì.

---

## Cosa aggiorni tu

### 1. Serate e biglietti
**Opzione A, `serate.txt`:** dall'app GitHub apri `serate.txt` → matita → modifica → **Commit changes**. Una riga per serata:
```
Sab 20 dicembre | ZYRO NIGHT | Piper Club, Salario | dalle 21:00 | Biglietti rimasti: 40 | 15€ | guardaroba 5€
Ven 26 dicembre | XMAS PARTY | Room 26, EUR | dalle 23:30 | SOLD OUT
```

**Opzione B, foglio Google** (comoda se i biglietti li aggiornano più persone):
1. Crea un foglio Google con queste colonne nella prima riga: `Data | Serata | Locale | Orario | Biglietti | Prezzo | Note`
   - Data: es. `Sab 20 dicembre`
   - Biglietti: il numero rimasto, oppure `SOLD OUT`
2. **File → Condividi → Pubblica sul web**, scegli il foglio e il formato **CSV (.csv)**, poi **Pubblica** e copia il link.
3. Incolla il link in `config.json` → `"foglio_google_csv": "..."`.

Se il foglio non risponde, il bot usa `serate.txt` come riserva.
⚠️ Il foglio pubblicato è visibile a chi ha il link: mettici solo le informazioni delle serate.

In entrambi i casi il bot rilegge le serate **ogni 15 minuti**. Quando i posti stanno per finire, scrivi SOLD OUT con un po' di anticipo. Anche se il bot si confonde, una serata segnata SOLD OUT non riceve mai il link di prenotazione: c'è un controllo nel codice.

### 2. Domande frequenti → `config.json` → `domande_frequenti`
Sono già compilate (documento, dress code, gruppi, consumazione, pagamento, guardaroba). Le risposte lasciate vuote vengono ignorate.
Il guardaroba c'è solo in alcune serate: scrivilo nella riga della serata in `serate.txt` (es. `| guardaroba 5€`).
`eta` (14-18): a chi dice di avere un'età fuori da questo intervallo il bot non manda il link.
**Tavoli:** a chi chiede un tavolo il bot manda subito il tuo WhatsApp (con "Richiesta tavolo" già scritto), senza raccogliere altri dati.
Ogni lunedì il riepilogo ti dice quali domande sono rimaste senza risposta: aggiungile qui.

### 3. Codici promoter → `config.json` → `promoter`
```json
"promoter": { "ZYRO-MARCO": "Marco", "ZYRO-GIULIA": "Giulia" }
```
Ogni promoter mette il suo codice nelle storie e nei suoi profili. Il bot lo chiede quando raccoglie i dati e lo aggiunge al messaggio WhatsApp, così sai chi ti ha portato la prenotazione. Il riepilogo del lunedì ti mostra le prenotazioni per promoter.
Se non vuoi che il bot chieda il codice: `"chiedi_codice_promoter": false`. Lo riconosce comunque se il cliente lo scrive da solo.
⚠️ Il repository è pubblico, quindi i codici e i nomi scritti qui si vedono.

### 4. Storie
- **Automatiche:** non devi fare niente. Bastano le serate aggiornate. Colori, scritte e soglia "ultimi biglietti" si cambiano in `config.json` → `grafiche`. Per usare il vostro logo, carica `contenuti/brand/logo.png` (PNG con sfondo trasparente).
- **Foto tue:** caricale in `contenuti/storie` (`.jpg` verticali 1080x1920, nominate `001_...`, `002_...`). Hanno la precedenza sulle grafiche automatiche. Accanto puoi mettere un `.txt` con lo stesso nome con il messaggio per chi risponde alla storia (`{nome}` diventa il nome utente).
- `config.json` → `storie` → `modalita`: `misto` (foto se ci sono, altrimenti grafiche), `automatiche` (solo grafiche) oppure `foto` (solo foto).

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

### C. Chiave di Claude
**console.anthropic.com** → API Keys → **Create Key**: è il tuo `ANTHROPIC_API_KEY`. In Billing aggiungi un po' di credito.

### D. Token GitHub (per il rinnovo automatico del token Instagram)
GitHub → Settings → Developer settings → **Fine-grained tokens** → Generate new token.
Repository: solo `bot-instagram`. Permissions: **Secrets → Read and write**. È il tuo `GH_PAT`.

### E. I 4 Secrets
Repository → **Settings → Secrets and variables → Actions → New repository secret**:
- `IG_ACCESS_TOKEN`
- `ANTHROPIC_API_KEY`
- `GH_PAT`
- `WHATSAPP_NUMERO`: solo le cifre, es. `3331234567`

Poi vai in **Settings → Actions → General → Workflow permissions** e scegli **Read and write permissions**.

### F. Meta Business Suite
Disattiva le risposte automatiche ai messaggi, sennò si sovrappongono a quelle del bot.

### G. Prova e accensione
In **Actions** avvia ogni workflow con "Modalità prova". La prima volta "Rispondi ai messaggi" e "Rispondi ai commenti" segnano come già visto tutto quello che c'è. Poi il bot parte da solo.

---

## Da sapere
- **Serate per minorenni:** il bot usa un linguaggio pulito, non parla mai di alcol, non chiede foto né dati personali (per prenotare basta il nome) e lascia allo staff le chat in cui un ragazzo dice di avere un problema serio.
- **Se rispondi tu a mano** in una chat, il bot non scrive in quella chat per 12 ore.
- **Chat delicate** (reclami, sicurezza, chi chiede di parlare con una persona): il bot non risponde e le lascia a te tra i messaggi non letti.
- Instagram permette di rispondere solo entro **24 ore** dall'ultimo messaggio della persona, e non permette di scrivere per primi.
- Il repository è pubblico: il bot non salva e non scrive nei log nomi o testi dei messaggi privati, e le statistiche sono solo numeri. Non mettere dati privati in `serate.txt` o `config.json`.
- **Fermare il bot:** Actions → scegli il workflow → `···` → **Disable workflow**.
