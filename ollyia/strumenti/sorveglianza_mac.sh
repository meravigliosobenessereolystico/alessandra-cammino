#!/bin/bash
# Accende (o spegne) la sorveglianza automatica di OllyIA sul Mac.
#
#   bash strumenti/sorveglianza_mac.sh            accende
#   bash strumenti/sorveglianza_mac.sh spegni     spegne
#
# Ogni 15 minuti controlla gli allarmi di prezzo, ogni 2 ore fa la scansione
# completa con le notizie. Gira solo a Mac acceso e non in stop: per la
# sorveglianza 24 ore su 24 serve GitHub Actions (vedi README).

set -euo pipefail

CARTELLA="$(cd "$(dirname "$0")/.." && pwd)"
AGENTI="$HOME/Library/LaunchAgents"
ETICHETTA_ALLARMI="com.ollyia.allarmi"
ETICHETTA_SCAN="com.ollyia.scan"

spegni() {
  for etichetta in "$ETICHETTA_ALLARMI" "$ETICHETTA_SCAN"; do
    if command -v launchctl >/dev/null 2>&1; then
      launchctl bootout "gui/$(id -u)/$etichetta" 2>/dev/null \
        || launchctl unload "$AGENTI/$etichetta.plist" 2>/dev/null || true
    fi
    rm -f "$AGENTI/$etichetta.plist"
  done
}

if [ "${1:-}" = "spegni" ]; then
  spegni
  echo "Sorveglianza spenta."
  exit 0
fi

# macOS impedisce ai processi in background di leggere Scrivania, Documenti e
# Download, e iCloud sposta i file di quelle cartelle: OllyIA deve stare fuori.
case "$CARTELLA" in
  "$HOME/Desktop"*|"$HOME/Documents"*|"$HOME/Downloads"*|"$HOME/Library/Mobile Documents"*)
    echo "OllyIA si trova in: $CARTELLA"
    echo
    echo "Da li' il Mac non la lascia girare in automatico. Spostala con:"
    echo "  mv \"$CARTELLA\" ~/ollyia"
    echo "poi rilancia:"
    echo "  cd ~/ollyia && bash strumenti/sorveglianza_mac.sh"
    exit 1
    ;;
esac

if [ ! -f "$CARTELLA/config.toml" ]; then
  echo "Manca config.toml. Crealo con: python3 -m ollyia init"
  exit 1
fi

if [ -z "${TELEGRAM_BOT_TOKEN:-}" ] || [ -z "${TELEGRAM_CHAT_ID:-}" ]; then
  echo "Telegram non e' configurato in questo Terminale."
  echo "Segui la sezione 'Ricevere gli avvisi su Telegram' del README, poi riprova."
  exit 1
fi

PYTHON="$(command -v python3)"
cd "$CARTELLA"

echo "Verifico che Telegram risponda..."
if ! "$PYTHON" -m ollyia prova-invio; then
  echo "Il messaggio di prova non e' partito: sistemiamo quello prima di accendere."
  exit 1
fi

mkdir -p "$AGENTI" "$CARTELLA/dati"
spegni

scrivi_agente() {
  local etichetta="$1" intervallo="$2"; shift 2
  local argomenti=""
  for a in "$@"; do argomenti+="<string>$a</string>"; done
  cat > "$AGENTI/$etichetta.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$etichetta</string>
  <key>ProgramArguments</key>
  <array><string>$PYTHON</string><string>-m</string><string>ollyia</string>$argomenti</array>
  <key>WorkingDirectory</key><string>$CARTELLA</string>
  <key>StartInterval</key><integer>$intervallo</integer>
  <key>RunAtLoad</key><true/>
  <key>EnvironmentVariables</key>
  <dict>
    <key>TELEGRAM_BOT_TOKEN</key><string>$TELEGRAM_BOT_TOKEN</string>
    <key>TELEGRAM_CHAT_ID</key><string>$TELEGRAM_CHAT_ID</string>
  </dict>
  <key>StandardOutPath</key><string>$CARTELLA/dati/sorveglianza.log</string>
  <key>StandardErrorPath</key><string>$CARTELLA/dati/sorveglianza.log</string>
</dict>
</plist>
PLIST
  # Il file contiene il token di Telegram: leggibile solo dal proprietario.
  chmod 600 "$AGENTI/$etichetta.plist"
  if command -v launchctl >/dev/null 2>&1; then
    launchctl bootstrap "gui/$(id -u)" "$AGENTI/$etichetta.plist" 2>/dev/null \
      || launchctl load "$AGENTI/$etichetta.plist"
  fi
}

scrivi_agente "$ETICHETTA_ALLARMI" 900 scan --solo-allarmi
scrivi_agente "$ETICHETTA_SCAN" 7200 scan

echo
echo "Sorveglianza accesa."
echo "  allarmi di prezzo:  ogni 15 minuti"
echo "  scansione completa: ogni 2 ore"
echo "  registro:           $CARTELLA/dati/sorveglianza.log"
echo
echo "Per spegnerla: bash strumenti/sorveglianza_mac.sh spegni"
