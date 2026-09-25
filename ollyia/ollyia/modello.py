"""Modello del file di configurazione, usato da `python -m ollyia init`."""

CONFIG_ESEMPIO = '''# ============================================================
# OllyIA - configurazione
# Modifica questo file, e' l'unica cosa che devi toccare.
# ============================================================

[generale]
fuso_orario = "Europe/Rome"
cartella_dati = "dati"          # dove finiscono report e memoria degli avvisi

# ------------------------------------------------------------
# CRIPTO
# "id" e' l'identificativo di CoinGecko: lo trovi nell'indirizzo della
# pagina della moneta, per esempio coingecko.com/it/monete/bitcoin -> "bitcoin".
# "alias" sono le parole con cui la moneta viene nominata nelle notizie.
# ------------------------------------------------------------
[[cripto]]
id = "bitcoin"
nome = "Bitcoin"
alias = ["BTC", "bitcoin"]

[[cripto]]
id = "ethereum"
nome = "Ethereum"
alias = ["ETH", "ether"]

[[cripto]]
id = "solana"
nome = "Solana"
alias = ["SOL"]

[[cripto]]
id = "cardano"
nome = "Cardano"
alias = ["ADA"]

# ------------------------------------------------------------
# AZIONI
# "id" e' il simbolo di borsa. Per il mercato americano basta il simbolo
# (AAPL, NVDA). Per altri mercati aggiungi il suffisso: ENI.IT, ISP.IT.
# ------------------------------------------------------------
[[azioni]]
id = "NVDA"
nome = "Nvidia"
alias = ["Nvidia"]

[[azioni]]
id = "AAPL"
nome = "Apple"
alias = ["Apple"]

[[azioni]]
id = "MSTR"
nome = "Strategy"
alias = ["MicroStrategy", "Strategy Inc"]

# ------------------------------------------------------------
# SOGLIE - quando OllyIA ti disturba
# Alza i numeri per ricevere meno avvisi, abbassali per riceverne di piu'.
# ------------------------------------------------------------
[soglie]
punteggio_avviso = 60      # forza minima del quadro tecnico per un avviso (0-100)
punteggio_notizia = 50     # rilevanza minima di una notizia per un avviso (0-100)
rsi_ipervenduto = 30.0
rsi_ipercomprato = 70.0
volume_zscore = 2.0        # quante deviazioni standard sopra la media dei volumi
variazione_24h = 8.0       # variazione percentuale in 24h che fa scattare l'avviso
finestra_breakout = 20     # giorni per il calcolo di massimi e minimi di riferimento

# ------------------------------------------------------------
# ALLARMI DI PREZZO (in dollari)
# direzione: "sotto" = avvisa quando il prezzo scende fino al livello
#            "sopra" = avvisa quando il prezzo lo supera
# modo:      "tocco" (predefinito) = appena il prezzo ci arriva
#            "chiusura_settimanale" = solo se la settimana chiude oltre
# Togli il cancelletto davanti alle righe per attivarne uno.
# ------------------------------------------------------------
# [[allarmi]]
# id = "bitcoin"
# prezzo = 100000
# direzione = "sotto"
# nota = "perche' questo livello conta per me"

# ------------------------------------------------------------
# NOTIZIE
# ------------------------------------------------------------
[notizie]
lingua = "it"
feed = [
    "https://www.coindesk.com/arc/outboundfeeds/rss/",
    "https://cointelegraph.com/rss",
    "https://decrypt.co/feed",
    "https://www.theblock.co/rss.xml",
    "https://it.investing.com/rss/news_25.rss",
]

# ------------------------------------------------------------
# NOTIFICHE
# Le password NON vanno qui: si mettono nelle variabili d'ambiente
# indicate sotto (vedi README, sezione Telegram).
# ------------------------------------------------------------
[notifiche]
telegram_attivo = true
telegram_token_env = "TELEGRAM_BOT_TOKEN"
telegram_chat_env = "TELEGRAM_CHAT_ID"

email_attivo = false
email_destinatario = ""
email_mittente = ""
smtp_host = "smtp.gmail.com"
smtp_porta = 587
smtp_utente_env = "SMTP_USER"
smtp_password_env = "SMTP_PASSWORD"
'''
