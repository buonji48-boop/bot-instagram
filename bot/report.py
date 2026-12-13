"""Riepilogo della settimana appena finita: arriva via email come segnalazione su GitHub.

Contiene solo numeri anonimi (il repository è pubblico)."""
from datetime import datetime, timedelta

from common import CONFIG, leggi_stato, ora_locale, segnala


def settimana_scorsa():
    anno, sett, _ = (ora_locale() - timedelta(days=7)).isocalendar()
    return f"{anno}-W{sett:02d}"


def classifica(diz, quanti=8):
    voci = sorted((diz or {}).items(), key=lambda kv: kv[1], reverse=True)[:quanti]
    return "\n".join(f"- {k}: **{v}**" for k, v in voci) or "- (nessuno)"


def main():
    sett = settimana_scorsa()
    m = leggi_stato("statistiche_messaggi.json", {}).get(sett, {})
    c = leggi_stato("statistiche_commenti.json", {}).get(sett, {})
    anno, num = sett.split("-W")
    lunedi = datetime.fromisocalendar(int(anno), int(num), 1).date()
    domenica = lunedi + timedelta(days=6)
    storie = [v for v in leggi_stato("pubblicati.json", [])
              if v.get("tipo") == "storia" and lunedi.isoformat() <= v.get("data", "") <= domenica.isoformat()]

    promoter_nomi = CONFIG.get("promoter", {})
    per_promoter = {f"{k} ({promoter_nomi.get(k, '')})".replace(" ()", ""): v
                    for k, v in (m.get("link_per_promoter") or {}).items()}

    testo = f"""## Riepilogo Zyro: settimana dal {lunedi:%d/%m} al {domenica:%d/%m}

### Messaggi privati
- Chat gestite dal bot: **{m.get('chat_gestite', 0)}**
- Risposte mandate: **{m.get('risposte', 0)}**
- Link di prenotazione mandati: **{m.get('link_mandati', 0)}**
- Richieste di tavolo: **{m.get('richieste_tavolo', 0)}**
- Ragazzi che vogliono fare i PR: **{m.get('richieste_lavoro', 0)}**
- Messaggi automatici delle storie: **{m.get('messaggi_storia', 0)}**
- Chat lasciate a te (reclami, casi delicati): **{m.get('chat_lasciate_allo_staff', 0)}**

### Prenotazioni per serata (link mandati)
{classifica(m.get('link_per_serata'))}

### Richieste per serate già sold out
{classifica(m.get('richieste_sold_out'))}

### Prenotazioni portate dai promoter
{classifica(per_promoter)}

### Domande a cui il bot non ha saputo rispondere
{classifica(m.get('domande_senza_risposta'), 10)}
👉 Aggiungi le risposte in `config.json` → `domande_frequenti`, così la prossima volta risponde da solo.

### Commenti
- Risposte: **{c.get('risposte', 0)}** · Segnalati a te: **{c.get('segnalati', 0)}** · Spam ignorato: **{c.get('ignorati', 0)}**

### Storie
- Pubblicate: **{len(storie)}**
"""
    segnala(f"📊 Riepilogo settimanale Zyro ({lunedi:%d/%m} - {domenica:%d/%m})", testo)


if __name__ == "__main__":
    main()
