# Bot Instagram

Il bot gira gratis su GitHub Actions e fa tre cose da solo:

| Cosa | Quando | Come |
|---|---|---|
| **Storie** | ogni giorno alle 12 | prende la prima foto in `contenuti/storie` e la pubblica |
| **Messaggi** | ogni 15 minuti | a chi **risponde a una storia** manda il messaggio privato che hai scritto tu per quella storia. Se gli avete già scritto negli ultimi 5 giorni, non gli riscrive |
| **Commenti** | ogni 30 minuti | risponde da solo alle domande semplici e ai complimenti. Lamentele, ordini e domande difficili te le segnala con una email (Issue su GitHub) |

In più, ogni 15 giorni rinnova da solo il token di Instagram.

**Il tuo unico lavoro:** caricare le foto delle storie nella cartella, ognuna con il suo messaggio. Quando la coda sta per finire ti arriva una email.

---

## Configurazione (circa 30-40 minuti, una volta sola)

### 1. Account Instagram "Azienda"
Il tipo di account deve essere **Azienda**, perché con l'API solo gli account business possono pubblicare storie.
Nell'app: Impostazioni → Tipo di account e strumenti.

### 2. Crea il repository su GitHub
1. Vai su github.com → **New repository** → nome `bot-instagram`.
2. Mettilo **Public**. Serve perché Instagram deve poter scaricare le foto da un link pubblico. Le chiavi restano comunque segrete (sono nei Secrets, non nei file). Le foto tanto finiscono su Instagram.
3. Carica tutti i file di questa cartella: **Add file → Upload files** e trascina tutto.
   ⚠️ La cartella `.github` è nascosta. Su Mac premi `Cmd + Shift + .` nel Finder per vederla, su Windows attiva "Elementi nascosti". Se non riesci a caricarla, crea i file a mano con **Add file → Create new file**, scrivendo come nome `.github/workflows/commenti.yml` e incollando il contenuto (e così per gli altri 3 file: `messaggi.yml`, `pubblica-storie.yml`, `rinnova-token.yml`).

### 3. App su Meta for Developers (il token di Instagram)
1. Vai su **developers.facebook.com** → My Apps → **Create App** (tipo *Business*).
2. Aggiungi il prodotto **Instagram** e scegli **API setup with Instagram login**.
3. Nella sezione "Generate access tokens" clicca **Add account** e accedi con il tuo account Instagram.
4. Concedi i permessi: `instagram_business_basic`, `instagram_business_content_publish`, `instagram_business_manage_comments`, `instagram_business_manage_messages`.
5. Clicca **Generate token** e copialo. È il tuo `IG_ACCESS_TOKEN`.

Poi, nell'app Instagram: Impostazioni → **Messaggi e risposte alle storie** → **Strumenti collegati** → attiva **Consenti l'accesso ai messaggi**. Senza questo il bot non vede i messaggi.

Dato che il bot gestisce solo il tuo account, **non serve la revisione di Meta**.
(I nomi dei menu di Meta cambiano spesso: se qualcosa non corrisponde, chiedi a Claude con uno screenshot.)

### 4. Chiave di Claude
1. Vai su **console.anthropic.com** → API Keys → **Create Key** e copiala. È il tuo `ANTHROPIC_API_KEY`.
2. In Billing aggiungi un po' di credito. Il costo dipende da quanto lo usi, ma per una pagina piccola è molto basso.

### 5. Token GitHub (per rinnovare il token Instagram da solo)
1. GitHub → foto profilo → Settings → Developer settings → **Fine-grained tokens** → Generate new token.
2. Repository access: solo `bot-instagram`. Permissions: **Secrets → Read and write**.
3. Scadenza: la più lunga possibile, e mettiti un promemoria per rinnovarlo. Copialo: è il tuo `GH_PAT`.

### 6. Inserisci le chiavi nel repository
Repository → **Settings → Secrets and variables → Actions → New repository secret**. Crea questi 3:
- `IG_ACCESS_TOKEN`
- `ANTHROPIC_API_KEY`
- `GH_PAT`

Poi vai in **Settings → Actions → General → Workflow permissions** e scegli **Read and write permissions**.

### 7. Compila `config.json`
Aprilo su GitHub (icona matita) e riempi tutti i campi "SCRIVI QUI". Il più importante è **informazioni_utili**, perché il bot risponde ai commenti usando solo quelle e non inventa prezzi, orari o date.

### 8. Prova senza pubblicare niente
1. Carica 1-2 foto in `contenuti/storie`.
2. Vai su **Actions → Pubblica storia → Run workflow**, lascia spuntato "Modalità prova" e avvia. Nel risultato vedi quale foto avrebbe pubblicato.
3. Fai lo stesso con **Rispondi ai commenti** e con **Messaggi alle risposte delle storie**. La prima esecuzione segna come già visti i commenti e i messaggi vecchi, dalla seconda vedi cosa farebbe.
4. In Meta Business Suite **disattiva le risposte automatiche ai messaggi**, sennò chi risponde alla storia riceve due messaggi.

### 9. Accendilo
Fatto: da qui in poi parte da solo agli orari previsti. Per una pubblicazione immediata: Run workflow con "Modalità prova" **non** spuntato.

---

## Uso quotidiano
- **Aggiungere storie:** carica dei `.jpg` verticali (1080x1920) in `contenuti/storie` (Add file → Upload files). L'ordine è alfabetico: chiamali `01_...`, `02_...`.
- **Messaggio della storia:** accanto alla foto metti un `.txt` con lo stesso nome (es. `01_sconto.jpg` + `01_sconto.txt`). Dentro scrivi il messaggio da mandare a chi risponde a quella storia. Puoi usare `{nome}` per il nome utente, per esempio: `Ciao {nome}! Ecco il codice sconto: BIRRA10`. Massimo circa 1000 caratteri. Se non metti il `.txt`, a chi risponde a quella storia non viene mandato niente.
- **Nella storia metti un invito**, per esempio "Rispondi a questa storia per lo sconto 🍺". Il bot scrive solo a chi risponde.
- **Rispondere a nuove domande:** se ti chiedono spesso qualcosa che il bot non sa, aggiungilo in `informazioni_utili` dentro `config.json`.
- **Segnalazioni:** ti arrivano via email da GitHub (tab **Issues**). Rispondi tu dall'app Instagram e poi chiudi la segnalazione.
- **Cambiare gli orari:** modifica le righe `cron` nei file dentro `.github/workflows` (gli orari sono in UTC, cioè 1 ora indietro rispetto all'Italia d'inverno e 2 d'estate).
- **Fermare il bot:** Actions → scegli il workflow → `···` → **Disable workflow**.

## Limiti da sapere
- Le foto devono essere **JPG**, massimo 8 MB. Le foto non valide finiscono in `contenuti/errori` e ti arriva un avviso.
- Le risposte ai commenti arrivano entro circa 30 minuti, non all'istante.
- Instagram non dice chi ha **guardato** una storia, e non permette di scrivere per primi. Per questo il bot scrive solo a chi **risponde** alla storia, ed entro 24 ore dalla risposta.
- Gli altri messaggi privati (quelli che non sono risposte alle storie) non li tocca: rispondi tu.
- Il bot conta anche i messaggi che scrivi tu a mano: se hai scritto a qualcuno negli ultimi 5 giorni, il bot non gli riscrive. Puoi cambiare i giorni in `config.json` → `giorni_tra_messaggi`.
- Il repository è pubblico: per questo il bot non salva né stampa nei log i nomi di chi ti scrive.
- Se un workflow programmato non parte per 60 giorni, GitHub lo può disattivare. Il bot fa commit spesso, quindi di solito non succede.
