# OllyIA

Radar personale per **cripto e azioni**: raccoglie prezzi e notizie, calcola i
segnali tecnici, e ti manda su Telegram solo quello che merita attenzione.

Costruito su misura, in italiano, senza abbonamenti e senza chiavi a pagamento.

---

## Prima cosa da sapere

**OllyIA non prevede il futuro, e nessuno strumento lo fa** — nemmeno
BloombergGPT, che serve ad analizzare documenti finanziari, non a indovinare i
prezzi. Chi ti promette pronostici affidabili ti sta vendendo qualcosa.

Quello che OllyIA fa davvero, e che è utile sul serio:

- **Ti accorgi prima.** Un listing su Binance, un ETF approvato, un'adozione:
  sono queste le notizie che muovono i prezzi, e OllyIA le pesca mentre escono
  invece che tre giorni dopo su un gruppo Telegram.
- **Ti dice cosa sta succedendo, in italiano.** Non "RSI 71" e basta, ma
  *perché* quel numero conta e cosa può voler dire in quel contesto.
- **Ti disturba solo quando serve.** Le soglie le decidi tu.
- **Non ti nasconde il rischio.** Quando un segnale è una trappola classica,
  te lo scrive.

Le decisioni restano tue. Questo è uno strumento informativo, non un
consulente finanziario.

Vuoi vedere subito che aspetto ha? Apri **[esempio-report.md](esempio-report.md)**
(numeri simulati, formato reale).

---

## Cosa guarda

| Ambito | Cosa controlla |
|---|---|
| **Tendenza** | medie a 20, 50 e 200 giorni: dove sta andando il prezzo davvero |
| **Rotture** | nuovo massimo o minimo a 20 giorni — la partenza dei movimenti in estensione |
| **Forza** | RSI, ma letto **dentro** la tendenza, non da solo |
| **Momento** | MACD: se il movimento accelera o sta frenando |
| **Volumi** | attività anomala, che spesso arriva *prima* della notizia |
| **Rischio** | ATR e distanza dal massimo, per capire quanto si muove normalmente |
| **Notizie** | listing, adozioni, ETF, partnership, trimestrali, hack, acquisizioni |

Le notizie vengono pescate dai feed di CoinDesk, Cointelegraph, Decrypt,
The Block e Investing.com, più una **ricerca mirata su ogni tuo asset** —
così non dipendi solo dalle testate generaliste.

---

## Installazione

Serve solo **Python 3.9 o più recente**. Nessuna libreria da installare.

Sui Mac Python c'è già: non devi installare niente. Per verificarlo apri il
Terminale e scrivi:

```bash
python3 --version
```

Qualunque numero da `3.9` in su va bene. Se il comando non esiste (succede su
Windows o su Mac senza gli strumenti da sviluppatore), scarica Python da
[python.org/downloads](https://www.python.org/downloads/).

Poi, dalla cartella `ollyia` del progetto:

```bash
python3 -m ollyia init
```

Questo crea il file **`config.toml`**: è l'unico file che devi toccare.

---

## Configurazione

Apri `config.toml` con un editor di testo. Dentro trovi tutto commentato.

### Aggiungere una cripto

```toml
[[cripto]]
id = "solana"
nome = "Solana"
alias = ["SOL"]
```

L'`id` è quello di CoinGecko: lo leggi nell'indirizzo della pagina della
moneta. Per esempio `coingecko.com/it/monete/solana` → l'id è `solana`.

Gli **alias** sono le parole con cui la moneta viene nominata nelle notizie:
servono a OllyIA per collegare un articolo al tuo asset.

### Aggiungere un'azione

```toml
[[azioni]]
id = "NVDA"
nome = "Nvidia"
alias = ["Nvidia"]
```

Per il mercato americano basta il simbolo. Per altre borse serve il suffisso:
`ENI.IT`, `ISP.IT` per Milano.

### Regolare quanto ti disturba

```toml
[soglie]
punteggio_avviso = 60      # alzalo per ricevere meno avvisi
punteggio_notizia = 50
variazione_24h = 8.0       # % in un giorno che fa scattare l'avviso
```

Il consiglio pratico: parti così, e dopo una settimana aggiusta. Se ti arrivano
troppi messaggi alza `punteggio_avviso` a 70; se ne arrivano pochi scendi a 50.

---

## Usarlo

```bash
python3 -m ollyia report      # quadro completo, a schermo e su file
python3 -m ollyia scan        # solo le novità, ti manda gli avvisi
python3 -m ollyia news        # solo il radar notizie
```

`report` è quello da leggere la mattina con il caffè: ti dà tutto.
`scan` è quello da mettere in automatico: manda **solo cose nuove**, non
ripete due volte lo stesso avviso.

I report finiscono nella cartella `dati/`, in Markdown e in HTML
(l'HTML lo apri con un doppio clic e si legge nel browser).

---

## Ricevere gli avvisi su Telegram

Cinque minuti, una volta sola.

1. Su Telegram cerca **@BotFather**, scrivi `/newbot` e segui le istruzioni.
   Alla fine ti dà un **token**, una riga lunga tipo `123456:AAH...`.
2. Cerca **@userinfobot** e scrivigli qualcosa: ti risponde con il tuo **Id**,
   un numero.
3. Scrivi un messaggio qualsiasi al bot che hai appena creato (serve a
   sbloccarlo: senza, Telegram non gli permette di scriverti per primo).
4. Nel Terminale, prima di lanciare OllyIA:

```bash
export TELEGRAM_BOT_TOKEN="il-token-di-botfather"
export TELEGRAM_CHAT_ID="il-tuo-id"
python3 -m ollyia prova-invio
```

Se ti arriva il messaggio di prova, è fatta.

> Il token **non va mai scritto dentro `config.toml`**. Sta nelle variabili
> d'ambiente proprio perché il file di configurazione possa finire su GitHub
> senza esporre nulla.

---

## Allarmi di prezzo

Oltre agli avvisi automatici, puoi fissare tu dei livelli. Nel `config.toml`:

```toml
[[allarmi]]
id = "venice-token"
prezzo = 25.08
direzione = "sotto"
nota = "Fibonacci 38,2%: prima tranche"
```

- **direzione**: `"sotto"` avvisa quando il prezzo scende fino al livello,
  `"sopra"` quando lo supera.
- **modo** (facoltativo): `"tocco"` avvisa appena il prezzo ci arriva;
  `"chiusura_settimanale"` solo se la settimana (domenica, ora UTC) chiude oltre.
  La seconda serve per le conferme: un'ombra di un'ora non basta.
- I prezzi sono **in dollari**, come su CoinGecko.

Ogni allarme scatta **una volta sola**. Si riarma da solo quando il prezzo torna
dall'altra parte del livello di almeno il 2%, così un prezzo che oscilla attorno
al livello non ti manda un messaggio ogni quarto d'ora.

Per vedere a che punto sono tutti:

```bash
python3 -m ollyia allarmi
```

Il controllo avviene quando gira la scansione: un'ombra rapidissima fra un
controllo e l'altro può sfuggire. Con la sorveglianza sul Mac il controllo è
ogni 15 minuti.

## Sorveglianza automatica sul Mac

Una volta configurato Telegram:

```bash
cd ~/ollyia
bash strumenti/sorveglianza_mac.sh
```

Da quel momento, a Mac acceso: allarmi ogni 15 minuti, scansione completa con
notizie ogni 2 ore. Per spegnerla: `bash strumenti/sorveglianza_mac.sh spegni`.

> La cartella deve stare in `~/ollyia`, **non** sulla Scrivania né in Documenti
> o Download: macOS impedisce ai programmi in background di leggere quelle
> cartelle, e iCloud sposta i file che ci stanno dentro. Lo script controlla e
> ti dice come spostarla.

Se un giorno vedi l'errore sui certificati: apri **Applicazioni → Python 3.x**
e fai doppio clic su **Install Certificates.command**. Capita con il Python
scaricato da python.org.

---

## Farlo girare da solo, a computer spento

Il progetto include due automazioni per GitHub Actions, che eseguono OllyIA
sui server di GitHub gratis.

1. Vai su **Settings → Secrets and variables → Actions** del repository.
2. Aggiungi due segreti: `TELEGRAM_BOT_TOKEN` e `TELEGRAM_CHAT_ID`.
3. Fatto. Da quel momento:
   - **ogni due ore** una scansione, e se c'è qualcosa di nuovo ti arriva un messaggio;
   - **ogni mattina** il report completo.

Puoi anche lanciarlo a mano dalla scheda **Actions → OllyIA → Run workflow**.

> Su un repository privato le esecuzioni consumano i minuti gratuiti di
> GitHub (2000 al mese: ogni due ore ne bastano circa 500). Su un repository
> pubblico sono illimitate.

---

## Come leggere un avviso

```
[76] Solana - impostazione rialzista (153.32 USD)
• Nuovo massimo a 20 giorni: il prezzo ha superato 140.12 (+9.4%). E' la
  classica partenza di un movimento in estensione, ma anche il punto in cui
  si compra piu' caro.
• Volumi a oltre 10 deviazioni standard sopra la media: attivita' anomala,
  di solito precede o accompagna una notizia.
```

- **[76]** è la forza del quadro tecnico, da 0 a 100. Non è una probabilità di
  guadagno: è "quanto è netto quello che sto vedendo".
- I punti elenco sono i **motivi**. Se non ti convincono, ignora l'avviso.
- Il segno del punteggio dice la direzione: `+` rialzista, `-` ribassista.

Un punteggio alto su un movimento già partito significa anche che stai
guardando il momento in cui si compra al prezzo più caro. OllyIA te lo scrive
apposta ogni volta.

---

## Struttura del progetto

```
ollyia/
├─ config.example.toml      modello di configurazione
├─ esempio-report.md        esempio di risultato (dati simulati)
├─ ollyia/
│  ├─ cli.py                i comandi
│  ├─ radar.py              orchestrazione: dati -> analisi -> avvisi
│  ├─ allarmi.py            allarmi di prezzo scelti da te
│  ├─ report.py             composizione del report
│  ├─ formato.py            numeri leggibili
│  ├─ state.py              memoria: non ripetere lo stesso avviso
│  ├─ sources/              CoinGecko, Stooq/Yahoo, feed RSS
│  ├─ analysis/             indicatori, motore a regole, radar notizie
│  └─ notify/               Telegram, email
├─ strumenti/               livelli.py, sorveglianza_mac.sh, generatore dell'esempio
└─ tests/                   118 test, girano senza rete
```

Per eseguire i test:

```bash
python3 -m unittest discover -s tests -t .
```

---

## Fonti dei dati

| Fonte | Cosa dà | Costo |
|---|---|---|
| CoinGecko | prezzi e storico cripto | gratis, senza chiave |
| Stooq | storico azioni | gratis, senza chiave |
| Yahoo Finance | azioni, riserva se Stooq non risponde | gratis |
| Feed RSS + Google News | notizie | gratis |

Tutte hanno limiti di richieste: OllyIA tiene una cache locale e riprova con
attese crescenti, così non viene bloccato. Se una fonte non risponde, gli
altri asset vengono analizzati lo stesso e il report lo segnala.

---

## Avvertenza

OllyIA è uno strumento informativo. **Non è consulenza finanziaria**, non
garantisce previsioni e può contenere dati errati o in ritardo. Verifica
sempre alla fonte prima di operare. Il rischio delle decisioni è di chi le
prende.
