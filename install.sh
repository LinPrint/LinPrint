#!/usr/bin/env bash
# LinPrint – Installer (Raspberry Pi OS, Debian, Ubuntu)                      by Adrian Meier
#
#   sudo bash install.sh                 Auswahl: Standard oder Erweitert
#   sudo bash install.sh --yes           Standard-Installation ohne Fragen
#   sudo bash install.sh --advanced      direkt in den erweiterten Modus
#   sudo bash install.sh --verbose       alle Ausgaben live anzeigen (Fehlersuche)
#   sudo bash install.sh --with-cups     zusätzlich CUPS für Büro-/Dokumentdrucker
#   sudo bash install.sh --with-extras   zusätzlich Bonjour-Suche (avahi), SVG (librsvg), curl, ping
#   sudo bash install.sh --web           mit Weboberfläche und Statusseite, ohne nachzufragen (Standard)
#   sudo bash install.sh --status-only   nur die Statusseite (ohne Login, ohne Bedienung im Browser)
#   sudo bash install.sh --headless      ohne Weboberfläche (Bedienung nur per Shell, später: sudo linprint web on)
#
# Ab 2.0 wird LinPrint als Debian-Paket (linprint_VERSION_all.deb) installiert; ohne Fragen z.B. für NinjaOne:
#   sudo bash install.sh --yes   oder   sudo apt install -y ./linprint_VERSION_all.deb
set -Eeuo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LP_VERSION="$(grep -m1 '^VERSION = ' "$SRC/linprint.py" 2>/dev/null | cut -d'"' -f2 || echo '?')"
LOG="/var/log/linprint-install.log"
MODE=""; VERBOSE=0; CUPS_ARG=""; WEB_ARG=""; EXTRAS_ARG=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    -y|--yes)      MODE=standard ;;
    -a|--advanced) MODE=advanced ;;
    -v|--verbose)  VERBOSE=1 ;;
    --with-cups)   CUPS_ARG=yes ;;
    --no-cups)     CUPS_ARG=no ;;
    --with-extras) EXTRAS_ARG=ja ;;
    --headless|--no-web)  WEB_ARG=nein ;;
    --web|--with-web)     WEB_ARG=ja ;;
    --status-only)        WEB_ARG=status ;;
    -h|--help)     sed -n '2,16p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unbekannte Option: $1 (Hilfe: bash install.sh --help)" >&2; exit 1 ;;
  esac; shift
done

# ------------------------------------------------------------------- Darstellung
TTY=0; [[ -t 1 ]] && TTY=1
if [[ $TTY -eq 1 ]]; then
  OR=$'\e[38;5;37m'; GN=$'\e[1;92m'; RD=$'\e[01;31m'; YW=$'\e[33m'; BL=$'\e[36m'; LB=$'\e[38;5;110m'
  BD=$'\e[1m'; DM=$'\e[2m'; UL=$'\e[4m'; CL=$'\e[0m'; EL=$'\e[K'
else
  OR= GN= RD= YW= BL= LB= BD= DM= UL= CL= EL=
fi
CM="${GN}✓${CL}"; CROSS="${RD}✗${CL}"; WARN="${YW}!${CL}"
SPIN_PID=""; CUR_STEP=""

banner() {
  [[ $TTY -eq 1 ]] && clear
  local cols; cols=$(tput cols 2>/dev/null || echo 80)
  # Kopf wie in der LinPrint-Shell: Strichcode passt sich der Fensterbreite an (ab ca. 90 Zeichen)
  if [[ $TTY -eq 1 && "${LANG:-}${LC_ALL:-}" == *[Uu][Tt][Ff]* && $cols -ge 90 && $cols -lt 111 ]] \
     && command -v python3 >/dev/null 2>&1 && [[ -f "$SRC/linprint.py" ]] \
     && LP_HEAD=$(python3 - "$SRC/linprint.py" "$cols" "v${LP_VERSION} · by Adrian Meier" 2>/dev/null <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("lp_head", sys.argv[1])
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
print("\n".join(m.header_lines(int(sys.argv[2]), right=sys.argv[3])))
PY
) && [[ -n "$LP_HEAD" ]]; then
    echo; printf '%s\n\n' "$LP_HEAD"
  elif [[ $TTY -eq 1 && "${LANG:-}${LC_ALL:-}" == *[Uu][Tt][Ff]* && $cols -ge 111 ]]; then
    echo
    printf '%b\n' '\e[38;5;30m╭─────────────────────────────────────────────────────────────────────────────────────────────────────────────╮\e[0m'
    printf '%b\n' '\e[38;5;30m│\e[0m                                                                                                             \e[38;5;30m│\e[0m'
    printf '%b\n' '\e[38;5;30m│\e[0m  \e[38;5;44m██▏▌▕█▏▏██▕▐▏█▌▕▏██▏▐▕█▏▌▕▐█▏▕██▏▌█\e[0m    \e[38;5;255m█\e[38;5;255m█\e[38;5;244m╗      \e[38;5;255m█\e[38;5;255m█\e[38;5;244m╗ \e[38;5;255m█\e[38;5;255m█\e[38;5;255m█\e[38;5;244m╗   \e[38;5;255m█\e[38;5;255m█\e[38;5;244m╗ \e[38;5;80m█\e[38;5;80m█\e[38;5;80m█\e[38;5;80m█\e[38;5;80m█\e[38;5;80m█\e[38;5;23m╗  \e[38;5;80m█\e[38;5;80m█\e[38;5;80m█\e[38;5;80m█\e[38;5;80m█\e[38;5;80m█\e[38;5;23m╗  \e[38;5;80m█\e[38;5;80m█\e[38;5;23m╗ \e[38;5;80m█\e[38;5;80m█\e[38;5;80m█\e[38;5;23m╗   \e[38;5;80m█\e[38;5;80m█\e[38;5;23m╗ \e[38;5;80m█\e[38;5;80m█\e[38;5;80m█\e[38;5;80m█\e[38;5;80m█\e[38;5;80m█\e[38;5;80m█\e[38;5;80m█\e[38;5;23m╗ \e[0m \e[38;5;30m│\e[0m'
    printf '%b\n' '\e[38;5;30m│\e[0m  \e[38;5;43m██▏▌▕█▏▏██▕▐▏█▌▕▏██▏▐▕█▏▌▕▐█▏▕██▏▌█\e[0m    \e[38;5;255m█\e[38;5;255m█\e[38;5;244m║      \e[38;5;255m█\e[38;5;255m█\e[38;5;244m║ \e[38;5;255m█\e[38;5;255m█\e[38;5;255m█\e[38;5;255m█\e[38;5;244m╗  \e[38;5;255m█\e[38;5;255m█\e[38;5;244m║ \e[38;5;43m█\e[38;5;43m█\e[38;5;23m╔\e[38;5;23m═\e[38;5;23m═\e[38;5;43m█\e[38;5;43m█\e[38;5;23m╗ \e[38;5;43m█\e[38;5;43m█\e[38;5;23m╔\e[38;5;23m═\e[38;5;23m═\e[38;5;43m█\e[38;5;43m█\e[38;5;23m╗ \e[38;5;43m█\e[38;5;43m█\e[38;5;23m║ \e[38;5;43m█\e[38;5;43m█\e[38;5;43m█\e[38;5;43m█\e[38;5;23m╗  \e[38;5;43m█\e[38;5;43m█\e[38;5;23m║ \e[38;5;23m╚\e[38;5;23m═\e[38;5;23m═\e[38;5;43m█\e[38;5;43m█\e[38;5;23m╔\e[38;5;23m═\e[38;5;23m═\e[38;5;23m╝ \e[0m \e[38;5;30m│\e[0m'
    printf '%b\n' '\e[38;5;30m│\e[0m  \e[38;5;37m██▏▌▕█▏▏██▕▐▏█▌▕▏██▏▐▕█▏▌▕▐█▏▕██▏▌█\e[0m    \e[38;5;255m█\e[38;5;255m█\e[38;5;244m║      \e[38;5;255m█\e[38;5;255m█\e[38;5;244m║ \e[38;5;255m█\e[38;5;255m█\e[38;5;244m╔\e[38;5;255m█\e[38;5;255m█\e[38;5;244m╗ \e[38;5;255m█\e[38;5;255m█\e[38;5;244m║ \e[38;5;37m█\e[38;5;37m█\e[38;5;37m█\e[38;5;37m█\e[38;5;37m█\e[38;5;37m█\e[38;5;23m╔\e[38;5;23m╝ \e[38;5;37m█\e[38;5;37m█\e[38;5;37m█\e[38;5;37m█\e[38;5;37m█\e[38;5;37m█\e[38;5;23m╔\e[38;5;23m╝ \e[38;5;37m█\e[38;5;37m█\e[38;5;23m║ \e[38;5;37m█\e[38;5;37m█\e[38;5;23m╔\e[38;5;37m█\e[38;5;37m█\e[38;5;23m╗ \e[38;5;37m█\e[38;5;37m█\e[38;5;23m║    \e[38;5;37m█\e[38;5;37m█\e[38;5;23m║    \e[0m \e[38;5;30m│\e[0m'
    printf '%b\n' '\e[38;5;30m│\e[0m  \e[38;5;36m██▏▌▕█▏▏██▕▐▏█▌▕▏██▏▐▕█▏▌▕▐█▏▕██▏▌█\e[0m    \e[38;5;255m█\e[38;5;255m█\e[38;5;244m║      \e[38;5;255m█\e[38;5;255m█\e[38;5;244m║ \e[38;5;255m█\e[38;5;255m█\e[38;5;244m║\e[38;5;244m╚\e[38;5;255m█\e[38;5;255m█\e[38;5;244m╗\e[38;5;255m█\e[38;5;255m█\e[38;5;244m║ \e[38;5;36m█\e[38;5;36m█\e[38;5;23m╔\e[38;5;23m═\e[38;5;23m═\e[38;5;23m═\e[38;5;23m╝  \e[38;5;36m█\e[38;5;36m█\e[38;5;23m╔\e[38;5;23m═\e[38;5;23m═\e[38;5;36m█\e[38;5;36m█\e[38;5;23m╗ \e[38;5;36m█\e[38;5;36m█\e[38;5;23m║ \e[38;5;36m█\e[38;5;36m█\e[38;5;23m║\e[38;5;23m╚\e[38;5;36m█\e[38;5;36m█\e[38;5;23m╗\e[38;5;36m█\e[38;5;36m█\e[38;5;23m║    \e[38;5;36m█\e[38;5;36m█\e[38;5;23m║    \e[0m \e[38;5;30m│\e[0m'
    printf '%b\n' '\e[38;5;30m│\e[0m  \e[38;5;30m██▏▌▕█▏▏██▕▐▏█▌▕▏██▏▐▕█▏▌▕▐█▏▕██▏▌█\e[0m    \e[38;5;255m█\e[38;5;255m█\e[38;5;255m█\e[38;5;255m█\e[38;5;255m█\e[38;5;255m█\e[38;5;255m█\e[38;5;244m╗ \e[38;5;255m█\e[38;5;255m█\e[38;5;244m║ \e[38;5;255m█\e[38;5;255m█\e[38;5;244m║ \e[38;5;244m╚\e[38;5;255m█\e[38;5;255m█\e[38;5;255m█\e[38;5;255m█\e[38;5;244m║ \e[38;5;30m█\e[38;5;30m█\e[38;5;23m║      \e[38;5;30m█\e[38;5;30m█\e[38;5;23m║  \e[38;5;30m█\e[38;5;30m█\e[38;5;23m║ \e[38;5;30m█\e[38;5;30m█\e[38;5;23m║ \e[38;5;30m█\e[38;5;30m█\e[38;5;23m║ \e[38;5;23m╚\e[38;5;30m█\e[38;5;30m█\e[38;5;30m█\e[38;5;30m█\e[38;5;23m║    \e[38;5;30m█\e[38;5;30m█\e[38;5;23m║    \e[0m \e[38;5;30m│\e[0m'
    printf '%b\n' '\e[38;5;30m│\e[0m  \e[38;5;29m██▏▌▕█▏▏██▕▐▏█▌▕▏██▏▐▕█▏▌▕▐█▏▕██▏▌█\e[0m    \e[38;5;244m╚\e[38;5;244m═\e[38;5;244m═\e[38;5;244m═\e[38;5;244m═\e[38;5;244m═\e[38;5;244m═\e[38;5;244m╝ \e[38;5;244m╚\e[38;5;244m═\e[38;5;244m╝ \e[38;5;244m╚\e[38;5;244m═\e[38;5;244m╝  \e[38;5;244m╚\e[38;5;244m═\e[38;5;244m═\e[38;5;244m═\e[38;5;244m╝ \e[38;5;23m╚\e[38;5;23m═\e[38;5;23m╝      \e[38;5;23m╚\e[38;5;23m═\e[38;5;23m╝  \e[38;5;23m╚\e[38;5;23m═\e[38;5;23m╝ \e[38;5;23m╚\e[38;5;23m═\e[38;5;23m╝ \e[38;5;23m╚\e[38;5;23m═\e[38;5;23m╝  \e[38;5;23m╚\e[38;5;23m═\e[38;5;23m═\e[38;5;23m═\e[38;5;23m╝    \e[38;5;23m╚\e[38;5;23m═\e[38;5;23m╝    \e[0m \e[38;5;30m│\e[0m'
    printf '%b\n' '\e[38;5;30m│\e[0m                                                                                                             \e[38;5;30m│\e[0m'
    local sub="Etiketten-Druckdienst für Zebra & CUPS" right="v${LP_VERSION} · by Adrian Meier" dig="         4 711202 617019 2         "
    local gap=$(( 109 - 2 - ${#dig} - 4 - ${#sub} - ${#right} - 2 ))
    printf '%b│%b  %b%s%b    %b%s%b%*s%b%s%b  %b│%b\n' $'\e[38;5;30m' "$CL" $'\e[38;5;30m' "$dig" "$CL" "$BD" "$sub" "$CL" "$gap" "" $'\e[38;5;244m' "$right" "$CL" $'\e[38;5;30m' "$CL"
    printf '%b╰%s╯%b\n\n' $'\e[38;5;30m' "$(printf '─%.0s' $(seq 1 109))" "$CL"
  elif [[ $TTY -eq 1 && "${LANG:-}${LC_ALL:-}" == *[Uu][Tt][Ff]* ]]; then
    echo
    printf '%b\n' '  \e[38;5;255m██\e[38;5;244m╗      \e[38;5;255m██\e[38;5;244m╗ \e[38;5;255m███\e[38;5;244m╗   \e[38;5;255m██\e[38;5;244m╗ \e[38;5;80m██████\e[38;5;23m╗  \e[38;5;80m██████\e[38;5;23m╗  \e[38;5;80m██\e[38;5;23m╗ \e[38;5;80m███\e[38;5;23m╗   \e[38;5;80m██\e[38;5;23m╗ \e[38;5;80m████████\e[38;5;23m╗\e[0m'
    printf '%b\n' '  \e[38;5;255m██\e[38;5;244m║      \e[38;5;255m██\e[38;5;244m║ \e[38;5;255m████\e[38;5;244m╗  \e[38;5;255m██\e[38;5;244m║ \e[38;5;43m██\e[38;5;23m╔══\e[38;5;43m██\e[38;5;23m╗ \e[38;5;43m██\e[38;5;23m╔══\e[38;5;43m██\e[38;5;23m╗ \e[38;5;43m██\e[38;5;23m║ \e[38;5;43m████\e[38;5;23m╗  \e[38;5;43m██\e[38;5;23m║ \e[38;5;23m╚══\e[38;5;43m██\e[38;5;23m╔══╝\e[0m'
    printf '%b\n' '  \e[38;5;255m██\e[38;5;244m║      \e[38;5;255m██\e[38;5;244m║ \e[38;5;255m██\e[38;5;244m╔\e[38;5;255m██\e[38;5;244m╗ \e[38;5;255m██\e[38;5;244m║ \e[38;5;37m██████\e[38;5;23m╔╝ \e[38;5;37m██████\e[38;5;23m╔╝ \e[38;5;37m██\e[38;5;23m║ \e[38;5;37m██\e[38;5;23m╔\e[38;5;37m██\e[38;5;23m╗ \e[38;5;37m██\e[38;5;23m║    \e[38;5;37m██\e[38;5;23m║\e[0m'
    printf '%b\n' '  \e[38;5;255m██\e[38;5;244m║      \e[38;5;255m██\e[38;5;244m║ \e[38;5;255m██\e[38;5;244m║╚\e[38;5;255m██\e[38;5;244m╗\e[38;5;255m██\e[38;5;244m║ \e[38;5;37m██\e[38;5;23m╔═══╝  \e[38;5;37m██\e[38;5;23m╔══\e[38;5;37m██\e[38;5;23m╗ \e[38;5;37m██\e[38;5;23m║ \e[38;5;37m██\e[38;5;23m║╚\e[38;5;37m██\e[38;5;23m╗\e[38;5;37m██\e[38;5;23m║    \e[38;5;37m██\e[38;5;23m║\e[0m'
    printf '%b\n' '  \e[38;5;255m███████\e[38;5;244m╗ \e[38;5;255m██\e[38;5;244m║ \e[38;5;255m██\e[38;5;244m║ ╚\e[38;5;255m████\e[38;5;244m║ \e[38;5;30m██\e[38;5;23m║      \e[38;5;30m██\e[38;5;23m║  \e[38;5;30m██\e[38;5;23m║ \e[38;5;30m██\e[38;5;23m║ \e[38;5;30m██\e[38;5;23m║ ╚\e[38;5;30m████\e[38;5;23m║    \e[38;5;30m██\e[38;5;23m║\e[0m'
    printf '%b\n' '  \e[38;5;244m╚══════╝ \e[38;5;244m╚═╝ \e[38;5;244m╚═╝  ╚═══╝ \e[38;5;23m╚═╝      \e[38;5;23m╚═╝  ╚═╝ \e[38;5;23m╚═╝ \e[38;5;23m╚═╝  ╚═══╝    \e[38;5;23m╚═╝\e[0m'
    printf '  %b━━━%b━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━%b\n' "$OR" $'\e[38;5;240m' "$CL"
    printf '  %bEtiketten-Druckdienst für Zebra & CUPS%b              %bInstaller v%s · by Adrian Meier%b\n\n' "$BD" "$CL" "$DM" "$LP_VERSION" "$CL"
  else
    cat <<'EOF'

  _    _      ___     _     _
 | |  (_)_ _ | _ \_ _(_)_ _| |_
 | |__| | ' \|  _/ '_| | ' \  _|
 |____|_|_||_|_| |_| |_|_||_\__|
EOF
    echo "  Etiketten-Druckdienst für Zebra & CUPS · Installer v${LP_VERSION} · by Adrian Meier"; echo
  fi
}

# ------------------------------------------------------------------- Fortschrittsbalken (unterste Zeile)
# Wie bei docker pull:  Installation [=================>          ]  58%  (8/14)
# Die letzte Terminalzeile wird reserviert (Scroll-Bereich), alle Ausgaben laufen darüber.
PB_ON=0; PB_TOTAL=1; PB_DONE=0; PB_FILE=""; PB_ROWS=0
pb_line() {  # pb_line PROZENT
  local pct=${1:-0} w=40 cols; cols=$(tput cols 2>/dev/null || echo 80)
  [[ "$pct" =~ ^[0-9]+$ ]] || pct=0; (( pct > 100 )) && pct=100
  (( cols < 70 )) && w=$(( cols - 30 )); (( w < 10 )) && w=10
  local fill=$(( pct * w / 100 )) bar
  bar=$(printf '%*s' "$fill" '' | tr ' ' '='); (( fill < w )) && bar+=">" && bar+=$(printf '%*s' $(( w - fill - 1 )) '')
  printf ' %sInstallation%s [%s%s%s] %3d%%  %s(%d/%d)%s' "$BD" "$CL" "$OR" "$bar" "$CL" "$pct" "$DM" "$PB_DONE" "$PB_TOTAL" "$CL"
}
pb_draw() {  # pb_draw PROZENT – zeichnet nur, wenn kein Spinner läuft (der Spinner zeichnet selbst)
  [[ $PB_ON -eq 1 ]] || return 0
  echo "$1" >"$PB_FILE.tmp" && mv -f "$PB_FILE.tmp" "$PB_FILE"   # atomar: der Spinner liest mit
  [[ -n "$SPIN_PID" ]] && return 0
  printf '\e7\e[%d;1H\e[2K%s\e8' "$PB_ROWS" "$(pb_line "$1")"
}
pb_pct() { local sub=${1:-0}; echo $(( (PB_DONE * 100 + sub) / PB_TOTAL > 100 ? 100 : (PB_DONE * 100 + sub) / PB_TOTAL )); }
pb_init() {  # pb_init SCHRITTE
  PB_TOTAL=$1; PB_DONE=0
  [[ $TTY -eq 1 ]] || return 0
  PB_ROWS=$(tput lines 2>/dev/null || echo 0); (( PB_ROWS >= 10 )) || return 0
  PB_FILE=$(mktemp); PB_ON=1
  printf '\n\e7\e[1;%dr\e8\e[1A' $(( PB_ROWS - 1 ))   # Platz schaffen, Scroll-Bereich ohne letzte Zeile
  pb_draw 0
}
pb_step() { (( PB_DONE < PB_TOTAL )) && PB_DONE=$(( PB_DONE + 1 )); pb_draw "$(pb_pct)"; }
pb_end() {
  [[ $PB_ON -eq 1 ]] || return 0
  PB_ON=0
  printf '\e7\e[r\e[%d;1H\e[2K\e8' "$PB_ROWS"   # Scroll-Bereich zurücksetzen, Balken löschen
  rm -f "$PB_FILE" "$PB_FILE.tmp"
}

spinner() {
  trap - ERR INT EXIT; set +e; exec 2>/dev/null   # Hintergrundprozess: keine Fehlerbehandlung/Meldungen beim Beenden
  local frames='/-\|' i=0
  while :; do
    printf '\r %s%s%s %s%s' "$YW" "${frames:i++%4:1}" "$CL" "${YW}$1${CL}" "$EL"
    [[ $PB_ON -eq 1 ]] && printf '\e7\e[%d;1H\e[2K%s\e8' "$PB_ROWS" "$(pb_line "$(cat "$PB_FILE" 2>/dev/null || echo 0)")"
    sleep 0.12
  done
}
msg_info() {
  CUR_STEP="$1"; echo "=== $1" >>"$LOG"
  if [[ $TTY -eq 1 && $VERBOSE -eq 0 ]]; then spinner "$1" & SPIN_PID=$!; disown; else echo " … $1"; fi
}
stop_spinner() { if [[ -n "$SPIN_PID" ]]; then kill "$SPIN_PID" 2>/dev/null || true; wait "$SPIN_PID" 2>/dev/null || true; SPIN_PID=""; printf '\r%s' "$EL"; fi; }
keep() { [[ -n "$CL" ]] && echo "${1//$CL/$CL$2}" || echo "$1"; }   # Farbe nach Hervorhebungen fortsetzen
msg_ok()   { stop_spinner; printf '\r %s %s%s%s%s\n' "$CM" "$GN" "$(keep "$1" "$GN")" "$CL" "$EL"; CUR_STEP=""; pb_step; }
msg_warn() { stop_spinner; printf '\r %s %s%s%s%s\n' "$WARN" "$YW" "$1" "$CL" "$EL"; CUR_STEP=""; pb_step; }
msg_fail() { stop_spinner; printf '\r %s %s%s%s%s\n' "$CROSS" "$RD" "$1" "$CL" "$EL"; CUR_STEP=""; pb_step; }

# Befehl ausführen – Ausgabe ins Protokoll (bei --verbose zusätzlich auf den Bildschirm)
LAST_CMD=""
run() { LAST_CMD="$*"; if [[ $VERBOSE -eq 1 ]]; then "$@" 2>&1 | tee -a "$LOG"; else "$@" >>"$LOG" 2>&1; fi; }
lp()  { LAST_CMD="linprint $*"; LINPRINT_ROOT="$TARGET" python3 "$TARGET/linprint.py" "$@"; }

# Fehler nicht verschlucken: Schritt, Befehl und die letzten Zeilen der Ausgabe anzeigen
on_error() {
  local code=$? line=$1 cmd=$2
  [[ "$cmd" == *'"$@"'* && -n "$LAST_CMD" ]] && cmd="$LAST_CMD"
  stop_spinner; pb_end
  [[ -n "$CUR_STEP" ]] && printf '\r %s %s%s%s%s\n' "$CROSS" "$RD" "$CUR_STEP" "$CL" "$EL"
  echo
  echo " ${RD}[FEHLER]${CL} Zeile $line, Exit-Code $code: ${BD}${cmd}${CL}"
  if [[ -s "$LOG" ]]; then
    echo " ${DM}Letzte Ausgabe:${CL}"
    grep -v '^=== ' "$LOG" | tail -n 12 | sed "s/^/   ${DM}│${CL} /"
  fi
  echo
  [[ -n "${HINT:-}" ]] && echo " ${YW}Tipp:${CL} $HINT"
  echo " Vollständiges Protokoll: ${BD}$LOG${CL}"
  echo " Erneut versuchen mit allen Ausgaben: ${BD}sudo bash install.sh --verbose${CL}"
  exit "$code"
}
exec 3>&1
trap 'on_error $LINENO "$BASH_COMMAND" >&3 2>&3' ERR
trap 'stop_spinner; pb_end; echo; echo " ${YW}Abgebrochen.${CL}"; exit 130' INT
trap 'pb_end' EXIT

# ------------------------------------------------------------------- Eingaben
ask() {  # ask VAR "Frage" Standard [validator]
  local __v="$1" q="$2" def="$3" val="${4:-}" a
  while :; do
    read -rp "   ${LB}${q}${CL} [${BD}${def}${CL}]: " a || exit 130
    a="${a:-$def}"
    if [[ -z "$val" ]] || $val "$a"; then printf -v "$__v" '%s' "$a"; return; fi
  done
}
ask_yn() {  # ask_yn VAR "Frage" ja|nein
  local __v="$1" q="$2" def="$3" a
  while :; do
    read -rp "   ${LB}${q}${CL} [${BD}${def}${CL}]: " a || exit 130
    case "${a:-$def}" in [jJyY]*) printf -v "$__v" ja; return ;; [nN]*) printf -v "$__v" nein; return ;; esac
  done
}
is_port() { [[ "$1" =~ ^[0-9]+$ && "$1" -ge 1 && "$1" -le 65535 ]] || { echo "     ${RD}Port 1–65535${CL}"; return 1; }; }
is_path() { [[ "$1" == /* && "$1" != *" "* ]] || { echo "     ${RD}absoluter Pfad ohne Leerzeichen${CL}"; return 1; }; }
is_user() { [[ "$1" =~ ^[A-Za-z0-9._-]{1,32}$ ]] || { echo "     ${RD}nur Buchstaben, Ziffern, . _ -${CL}"; return 1; }; }
is_repo() { [[ -z "$1" || "$1" == "-" || "$1" =~ ^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$ ]] || { echo "     ${RD}Format NAME/REPO oder leer${CL}"; return 1; }; }
is_lang() { [[ "$1" =~ ^(de|en|fr|it)$ ]] || { echo "     ${RD}de, en, fr oder it${CL}"; return 1; }; }
is_level(){ [[ "$1" =~ ^(DEBUG|INFO|WARNING|ERROR)$ ]] || { echo "     ${RD}DEBUG, INFO, WARNING oder ERROR${CL}"; return 1; }; }

# ------------------------------------------------------------------- Start
banner
[[ $EUID -eq 0 ]] || { echo " ${CROSS} Bitte mit sudo starten:  ${BD}sudo bash install.sh${CL}"; exit 1; }
[[ -f "$SRC/linprint.py" ]] || { echo " ${CROSS} linprint.py nicht gefunden – bitte im LinPrint-Ordner ausführen."; exit 1; }
command -v apt-get >/dev/null || { echo " ${CROSS} Nur für Debian-basierte Systeme (Raspberry Pi OS, Debian, Ubuntu)."; exit 1; }

if [[ -f /etc/systemd/system/linprint.service && -f /opt/linprint/linprint.py ]]; then
  echo " ${BL}LinPrint ist bereits installiert → Update wird durchgeführt.${CL}"; echo
  exec bash "$SRC/update.sh" /opt/linprint
fi

. /etc/os-release 2>/dev/null || true
ARCH=$(dpkg --print-architecture 2>/dev/null || uname -m)               # eine Quelle für die Architektur
HW=$({ tr -d '\0' </proc/device-tree/model; } 2>/dev/null || true)      # z.B. Raspberry Pi 4 Model B
SYS="${PRETTY_NAME:-Linux} (${ARCH})${HW:+ · $HW}"
ROOTDEV=$(findmnt -n -o SOURCE / 2>/dev/null || true); ROOTDEV=$(readlink -f "$ROOTDEV" 2>/dev/null || echo "$ROOTDEV")
case "$ROOTDEV" in *mmcblk*) STORAGE="SD-Karte" ;; /dev/sd*|/dev/nvme*|/dev/vd*) STORAGE="SSD/Festplatte" ;; *) STORAGE="unbekannt" ;; esac
: >"$LOG"; chmod 600 "$LOG"
echo " ${DM}System: ${SYS}${CL}"
echo

# Standardwerte
TARGET=/opt/linprint; CUPS=nein; HTTPS=ja; TLS_AUTO=ja
API_HTTP=33598; API_HTTPS=33599; WEB_HTTP=33600; WEB_HTTPS=33601
ADMIN_USER=admin; ADMIN_PW=""; FIREWALL=ja; MOTD=ja; SEARCH=ja; UPDATE_REPO="LinPrint/LinPrint"; UI_LANG=de; LOGLEVEL=INFO
SDPROT=nein; [[ "$STORAGE" == "SD-Karte" ]] && SDPROT=ja        # SSD: nicht nötig
WEB=${WEB_ARG:-ja}
EXTRAS=${EXTRAS_ARG:-nein}   # 2.0.5: Neuinstallation so schlank wie möglich – Zusatzpakete nur auf Wunsch
[[ "$CUPS_ARG" == yes ]] && CUPS=ja

if [[ -z "$MODE" ]]; then
  if [[ ! -t 0 ]]; then MODE=standard; else
    echo " ${BD}Installationsart wählen${CL}"
    echo "   ${OR}1${CL}) Standard    ${DM}empfohlene Einstellungen, keine weiteren Fragen${CL}"
    echo "   ${OR}2${CL}) Erweitert   ${DM}Ordner, Ports, HTTPS, Konto, Firewall … selbst festlegen${CL}"
    echo "   ${OR}3${CL}) Abbrechen"
    while :; do read -rp "   Auswahl [${BD}1${CL}]: " a || exit 130
      case "${a:-1}" in 1) MODE=standard; break ;; 2) MODE=advanced; break ;; 3) echo " Abgebrochen."; exit 0 ;; esac; done
    echo
  fi
fi

# 2.0.5: bei jeder Neuinstallation aktiv fragen (ohne Terminal / mit Flag: keine Frage, Standard = 1)
if [[ -z "$WEB_ARG" && -t 0 ]]; then
  echo " ${BD}Bedienung im Browser${CL}"
  echo "   ${OR}1${CL}) Weboberfläche mit Statusseite   ${DM}empfohlen – Einrichtung und Bedienung im Browser${CL}"
  echo "   ${OR}2${CL}) Nur Statusseite                 ${DM}zeigt Drucker und Zustand ohne Login, Bedienung per Shell${CL}"
  echo "   ${OR}3${CL}) Headless                        ${DM}kein Browser, Bedienung nur per Shell${CL}"
  while :; do read -rp "   Auswahl [${BD}1${CL}]: " a || exit 130
    case "${a:-1}" in 1) WEB=ja; break ;; 2) WEB=status; break ;; 3) WEB=nein; break ;; esac; done
  echo
fi

if [[ "$MODE" == advanced ]]; then
  echo " ${BD}Erweiterte Einstellungen${CL} ${DM}(Enter übernimmt den Vorschlag)${CL}"
  ask TARGET "Installationsordner" "$TARGET" is_path
  [[ -z "$CUPS_ARG" ]] && ask_yn CUPS "CUPS für Büro-/Dokumentdrucker installieren? (j/n)" nein
  [[ -z "$EXTRAS_ARG" ]] && ask_yn EXTRAS "Zusatzpakete: Bonjour-Suche, SVG-Druck, curl, ping? (j/n)" nein
  ask_yn HTTPS "HTTPS aktivieren (empfohlen)? (j/n)" ja
  ask API_HTTP "Druck-API Port (HTTP, Befundportal: 33598)" "$API_HTTP" is_port
  [[ $HTTPS == ja ]] && ask API_HTTPS "Druck-API Port (HTTPS)" "$API_HTTPS" is_port
  [[ $HTTPS == ja ]] && ask_yn TLS_AUTO "HTTP und HTTPS auf demselben Port erkennen? (j/n)" ja
  ask WEB_HTTP "Weboberfläche Port (HTTP)" "$WEB_HTTP" is_port
  [[ $HTTPS == ja ]] && ask WEB_HTTPS "Weboberfläche Port (HTTPS)" "$WEB_HTTPS" is_port
  ask ADMIN_USER "Admin-Benutzername" "$ADMIN_USER" is_user
  while :; do
    read -rsp "   ${LB}Admin-Passwort${CL} [${BD}zufällig erzeugen${CL}]: " p1 || exit 130; echo
    [[ -z "$p1" ]] && break
    if [[ ${#p1} -lt 8 ]]; then echo "     ${RD}mindestens 8 Zeichen${CL}"; continue; fi
    read -rsp "   ${LB}Passwort wiederholen${CL}: " p2 || exit 130; echo
    [[ "$p1" == "$p2" ]] && { ADMIN_PW="$p1"; break; } || echo "     ${RD}stimmt nicht überein${CL}"
  done
  ask_yn FIREWALL "Ports in der Firewall (ufw/firewalld) freigeben? (j/n)" ja
  ask_yn SEARCH "Nach der Installation Zebra-Drucker suchen? (j/n)" ja
  ask_yn MOTD "Status beim SSH-Login anzeigen? (j/n)" ja
  ask_yn SDPROT "SD-Karte schonen – Logs im Arbeitsspeicher (erkannt: ${STORAGE})? (j/n)" "$SDPROT"
  ask UPDATE_REPO "GitHub-Repository für Updates (- = aus)" "$UPDATE_REPO" is_repo
  [[ "$UPDATE_REPO" == "-" ]] && UPDATE_REPO=""
  ask UI_LANG "Sprache Weboberfläche (de/fr/it/en)" "$UI_LANG" is_lang
  ask LOGLEVEL "Protokollstufe (DEBUG/INFO/WARNING/ERROR)" "$LOGLEVEL" is_level
  echo
fi
[[ ! -t 0 ]] && SEARCH=nein

# ------------------------------------------------------------------- Zusammenfassung
show() { local l="${1:+$1:}"; printf ' %s%s%*s%s %s%s%s%s\n' "$LB" "$l" $((28 - ${#l})) "" "$CL" "$BD$OR" "" "$2" "$CL"; }
show "Installationsart"        "$([[ $MODE == advanced ]] && echo Erweitert || echo Standard)"
show "Installationsordner"     "$TARGET"
show "Druck-API (Befundportal)"      "$API_HTTP$([[ $TLS_AUTO == ja && $HTTPS == ja ]] && echo ' (HTTP + HTTPS)')"
[[ $HTTPS == ja ]] && show "Druck-API HTTPS" "$API_HTTPS"
if [[ $WEB == ja ]]; then show "Weboberfläche" "$([[ $HTTPS == ja ]] && echo "https :$WEB_HTTPS · http :$WEB_HTTP" || echo "http :$WEB_HTTP")"
elif [[ $WEB == status ]]; then show "Weboberfläche" "nur Statusseite (später: sudo linprint web on)"
else show "Weboberfläche" "nein (Headless – später: sudo linprint web on)"; fi
show "HTTPS"                   "$HTTPS"
show "CUPS (Dokumentdrucker)"  "$CUPS"
show "Zusatzpakete"            "$EXTRAS$([[ $EXTRAS == nein ]] && echo ' (später: sudo apt install avahi-utils librsvg2-bin)')"
show "Admin-Konto"             "$ADMIN_USER ($([[ -n $ADMIN_PW ]] && echo 'eigenes Passwort' || echo 'zufälliges Passwort'))"
show "Firewall freigeben"      "$FIREWALL"
show "Drucker suchen"          "$SEARCH"
show "Status beim SSH-Login"   "$MOTD"
show "SD-Karte schonen"        "$SDPROT (erkannt: $STORAGE)"
show "Updates von GitHub"      "${UPDATE_REPO:-aus}"
show "Sprache · Protokoll"     "$UI_LANG · $LOGLEVEL"
echo
if [[ "$MODE" == advanced ]]; then
  read -rp " ${BD}Mit diesen Einstellungen installieren?${CL} [${BD}J${CL}/n]: " a || exit 130
  [[ "${a:-j}" =~ ^[jJyY] ]] || { echo " Abgebrochen – nichts verändert."; exit 0; }
else
  echo " ${BL}LinPrint wird mit den obigen Standard-Einstellungen installiert${CL}"
fi

# ------------------------------------------------------------------- Installation
STEPS=12   # feste Schritte; optionale kommen dazu
for opt in "$CUPS" "$HTTPS" "$FIREWALL" "$SDPROT" "$MOTD"; do [[ $opt == ja ]] && STEPS=$((STEPS + 1)); done
[[ $WEB == ja ]] || STEPS=$((STEPS - 1))   # keine Prüfung der Weboberfläche
pb_init "$STEPS"
msg_info "System wird geprüft"
msg_ok "System geprüft: ${SYS}"

msg_info "Netzwerk wird geprüft"
IP=$(hostname -I 2>/dev/null | awk '{print $1}')
if [[ -n "$IP" ]]; then msg_ok "Netzwerk verbunden: ${BL}${IP}${CL}"; else msg_warn "Keine IP-Adresse gefunden"; fi
# Server der eigenen Paketquellen (Debian, Ubuntu, Raspberry Pi OS, Mint …) statt fester Namen prüfen
APT_HOST=$(grep -rhE '^[[:space:]]*[^#[:space:]].*https?://' /etc/apt/sources.list /etc/apt/sources.list.d/ 2>/dev/null \
           | grep -oE 'https?://[^/ ]+' | sed -E 's#https?://##' | grep -v '^localhost' | head -1)
APT_HOST=${APT_HOST:-deb.debian.org}
if getent hosts "$APT_HOST" >/dev/null 2>&1; then
  msg_ok "DNS-Auflösung funktioniert ${DM}(${APT_HOST})${CL}"
elif getent hosts deb.debian.org >/dev/null 2>&1 || getent hosts github.com >/dev/null 2>&1; then
  msg_warn "Paketserver ${APT_HOST} nicht auflösbar, andere Namen schon – Paketquellen prüfen"
else
  msg_fail "DNS-Auflösung fehlgeschlagen (${APT_HOST}) – Paketinstallation wird vermutlich scheitern"
fi

# Läuft gerade eine andere Paketinstallation (z.B. automatische Updates)? Dann bis 10 Minuten warten.
apt_busy() { pgrep -x apt-get >/dev/null || pgrep -x apt >/dev/null || pgrep -x dpkg >/dev/null || pgrep -x aptitude >/dev/null \
             || pgrep -f '/usr/bin/unattended-upgrad[e]( |$)' >/dev/null || pgrep -f 'apt[.]systemd[.]dail[y]' >/dev/null; }  # [x]: findet sich nicht selbst
if apt_busy; then
  PB_TOTAL=$((PB_TOTAL + 1))
  msg_info "Warte auf eine andere Paketinstallation (z.B. automatische Updates)"
  WAITED=0
  while apt_busy && [[ $WAITED -lt 600 ]]; do sleep 5; WAITED=$((WAITED + 5)); done
  if apt_busy; then msg_warn "Andere Paketinstallation läuft noch – versuche es trotzdem"; else msg_ok "Andere Paketinstallation beendet (${WAITED} s gewartet)"; fi
fi
APT_LOCK=(-o DPkg::Lock::Timeout=300)

HINT="Internetverbindung und DNS prüfen (ping ${APT_HOST:-deb.debian.org}), dann erneut starten."
msg_info "Paketlisten werden aktualisiert"
export DEBIAN_FRONTEND=noninteractive
run apt-get "${APT_LOCK[@]}" update
msg_ok "Paketlisten aktualisiert"

PKGS=(python3 openssl ca-certificates poppler-utils)                       # nötig: Dienst, Zertifikate, PDF → ZPL
[[ $EXTRAS == ja ]] && PKGS+=(librsvg2-bin avahi-daemon avahi-utils curl iputils-ping)   # bei Bedarf
HINT="Eine andere Paketinstallation läuft evtl. noch (unattended-upgrades) – kurz warten und erneut starten."
msg_info "Abhängigkeiten werden installiert"
apt_progress() {  # liest "pmstatus:paket:prozent:text" / "dlstatus:…" von apt und schiebt den Balken innerhalb des Schritts
  trap - ERR INT EXIT; set +e
  local kind _p pct _rest
  while IFS=: read -r kind _p pct _rest; do
    [[ "$kind" == pmstatus || "$kind" == dlstatus ]] || continue
    pct=${pct%%.*}; [[ "$pct" =~ ^[0-9]+$ ]] || continue
    [[ "$kind" == dlstatus ]] && pct=$(( pct / 2 )) || pct=$(( 50 + pct / 2 ))
    pb_draw "$(pb_pct "$pct")"
  done
}
LAST_CMD="apt-get install -y ${PKGS[*]}"
if [[ $VERBOSE -eq 1 ]]; then
  apt-get "${APT_LOCK[@]}" -o APT::Status-Fd=4 install -y "${PKGS[@]}" 4> >(apt_progress) 2>&1 | tee -a "$LOG"
else
  apt-get "${APT_LOCK[@]}" -o APT::Status-Fd=4 install -y "${PKGS[@]}" 4> >(apt_progress) >>"$LOG" 2>&1
fi
[[ $EXTRAS == ja ]] && { run systemctl enable --now avahi-daemon || true; }
msg_ok "Abhängigkeiten installiert ${DM}(${PKGS[*]})${CL}"
if [[ $CUPS == ja ]]; then
  msg_info "CUPS wird installiert"
  run apt-get "${APT_LOCK[@]}" install -y cups cups-client
  run systemctl enable --now cups || true
  msg_ok "CUPS installiert"
fi
HINT=""

msg_info "Python wird geprüft"
PYV=$(python3 -c 'import sys;print("%d.%d"%sys.version_info[:2])')
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,8) else 1)' || { HINT="Python 3.8 oder neuer nötig."; false; }
msg_ok "Python ${PYV}"

DEB=""
if [[ "$TARGET" == /opt/linprint ]]; then
  # Ab 2.0: als Debian-Paket installieren (fertiges .deb neben install.sh oder hier gebaut)
  DEB=$(ls -1 "$SRC"/linprint_"${LP_VERSION}"_all.deb 2>/dev/null | head -1 || true)
  if [[ -z "$DEB" && -f "$SRC/packaging/build-deb.sh" ]] && command -v dpkg-deb >/dev/null; then
    PB_TOTAL=$((PB_TOTAL + 1))
    msg_info "Debian-Paket wird gebaut"
    DEB=$(bash "$SRC/packaging/build-deb.sh" "$(mktemp -d)" 2>>"$LOG" | tail -1)
    chmod 755 "$(dirname "$DEB")"; chmod 644 "$DEB"
    msg_ok "Debian-Paket gebaut ${DM}($(basename "$DEB"))${CL}"
  fi
fi
if [[ -n "$DEB" ]]; then
  msg_info "LinPrint wird installiert (Debian-Paket)"
  HINT="Eine andere Paketinstallation läuft evtl. noch – kurz warten und erneut starten."
  LINPRINT_PKG_DEFER=1 run apt-get "${APT_LOCK[@]}" install -y "$DEB"
  HINT=""
  msg_ok "LinPrint ${LP_VERSION} als Paket installiert ${DM}(${TARGET}, Befehl linprint, entfernen: sudo apt remove linprint)${CL}"
else
  msg_info "Dateien werden kopiert"
  install -d -m 750 "$TARGET" "$TARGET/config" "$TARGET/config/https" "$TARGET/config/i18n" "$TARGET/logs"
  install -m 755 "$SRC/linprint.py" "$TARGET/linprint.py"
  [[ -f "$SRC/README.md" ]] && install -m 644 "$SRC/README.md" "$TARGET/README.md"
  install -d "$TARGET/docs"; for f in "$SRC"/docs/LinPrint_*_2*.pdf; do [[ -f "$f" ]] && install -m 644 "$f" "$TARGET/docs/"; done
  cp -n "$SRC/config/i18n/"*.json "$TARGET/config/i18n/" 2>/dev/null || true
  [[ -f "$TARGET/config/printer.conf" ]] || echo "[]" > "$TARGET/config/printer.conf"
  cat > /usr/local/bin/linprint <<EOF
#!/bin/sh
# Installation ist nur für root lesbar (Passwort-Hash, Schlüssel) → ohne Rechte automatisch per sudo
if [ "\$(id -u)" != 0 ] && [ ! -r "$TARGET/linprint.py" ]; then exec sudo "\$0" "\$@"; fi
LINPRINT_ROOT="$TARGET" exec python3 "$TARGET/linprint.py" "\$@"
EOF
  chmod 755 /usr/local/bin/linprint
  msg_ok "LinPrint ${LP_VERSION} nach ${BL}${TARGET}${CL} kopiert, Befehl ${BD}linprint${CL} eingerichtet"
fi

msg_info "Einstellungen werden gespeichert"
export LINPRINT_NO_BANNER=1
run lp config set network.https_enabled "$([[ $HTTPS == ja ]] && echo true || echo false)"
run lp config set network.tls_autodetect "$([[ $TLS_AUTO == ja ]] && echo true || echo false)"
run lp config set network.api_port_http "$API_HTTP"
run lp config set network.web_port_http "$WEB_HTTP"
run lp config set network.api_port_https "$API_HTTPS"
run lp config set network.web_port_https "$WEB_HTTPS"
run lp config set general.UI_LANGUAGE "$UI_LANG"
run lp config set logging.level "$LOGLEVEL"
run lp config set update.repo "$UPDATE_REPO"
run lp config set network.web_mode "$(case $WEB in ja) echo on ;; status) echo status ;; *) echo off ;; esac)"
msg_ok "Einstellungen gespeichert ${DM}(${TARGET}/linprint.ini)${CL}"

msg_info "Admin-Konto wird angelegt"
GENERATED=""
if [[ -z "$ADMIN_PW" ]]; then   # 2.0.9: gut lesbar, z. B. Xk7m-Rt4p-Hn2w-Qa9z (ohne 0/O, 1/l/I)
  ADMIN_PW=$(python3 -c 'import secrets as s;U="ABCDEFGHJKLMNPQRSTUVWXYZ";L="abcdefghijkmnpqrstuvwxyz";D="23456789";print("-".join(s.choice(U)+s.choice(L)+s.choice(D)+s.choice(L) for _ in range(4)))'); GENERATED=1
fi
printf '%s\n' "$ADMIN_PW" | lp passwd --user "$ADMIN_USER" --password-stdin >>"$LOG" 2>&1
msg_ok "Admin-Konto ${BL}${ADMIN_USER}${CL} angelegt"

if [[ $HTTPS == ja ]]; then
  msg_info "HTTPS-Zertifikat wird erstellt"
  run lp cert --trust
  msg_ok "HTTPS-Zertifikat erstellt ${DM}(10 Jahre gültig, mit allen IP-Adressen)${CL}"
fi

if [[ $FIREWALL == ja ]]; then
  msg_info "Firewall wird geprüft"
  FW=$(lp firewall 2>&1 || true); echo "$FW" >>"$LOG"
  if [[ "$FW" == Keine* ]]; then msg_ok "Keine Firewall aktiv – nichts freizugeben"; else msg_ok "Firewall: ${FW#*: }"; fi
fi

HINT="Details: sudo journalctl -u linprint -n 50"
msg_info "Dienst wird eingerichtet und gestartet"
run lp service install
systemctl is-active --quiet linprint
msg_ok "Dienst läuft, Autostart aktiviert ${DM}(systemd, Watchdog, Neustart bei Fehlern)${CL}"
HINT=""

if [[ $SDPROT == ja ]]; then
  msg_info "SD-Karte wird geschont"
  run lp sdcard on --force
  msg_ok "SD-Karte geschont ${DM}(Logs im Arbeitsspeicher, Statistik alle 15 Min.)${CL}"
fi

# Erreichbarkeit prüfen ohne curl (nicht mehr Pflicht): python3 ist immer installiert
lp_get() { python3 -c 'import ssl,sys,urllib.request as u;c=ssl.create_default_context();c.check_hostname=False;c.verify_mode=ssl.CERT_NONE
try: u.urlopen(sys.argv[1],timeout=2,context=c)
except u.HTTPError: pass' "$1" >/dev/null 2>&1; }
PORT=$([[ $HTTPS == ja ]] && echo "$WEB_HTTPS" || echo "$WEB_HTTP")
if [[ $WEB == ja ]]; then
msg_info "Weboberfläche wird geprüft"
PORT=$([[ $HTTPS == ja ]] && echo "$WEB_HTTPS" || echo "$WEB_HTTP")
for _ in $(seq 1 20); do
  lp_get "$([[ $HTTPS == ja ]] && echo https || echo http)://127.0.0.1:${PORT}/login" && break
  sleep 0.5
done
if lp_get "$([[ $HTTPS == ja ]] && echo https || echo http)://127.0.0.1:${PORT}/login"; then
  msg_ok "Weboberfläche antwortet auf Port ${PORT}"
else
  msg_warn "Weboberfläche antwortet (noch) nicht – später prüfen: linprint doctor"
fi
fi
msg_info "Druck-API wird geprüft"
if lp_get "http://127.0.0.1:${API_HTTP}/getPrinters"; then
  msg_ok "Druck-API antwortet auf Port ${API_HTTP}"
else
  msg_warn "Druck-API antwortet (noch) nicht – später prüfen: linprint doctor"
fi

if [[ $MOTD == ja ]]; then
  msg_info "Anzeige beim SSH-Login wird eingerichtet"
  run lp motd on
  msg_ok "Schriftzug und Status beim SSH-Login aktiviert"
fi

pb_draw 100; sleep 0.3; pb_end

# ------------------------------------------------------------------- Drucker
if [[ $SEARCH == ja ]]; then
  echo
  unset LINPRINT_NO_BANNER
  lp setup --printers-only || true
fi

# ------------------------------------------------------------------- Fertig
HOST=$(hostname)
PROTO=$([[ $HTTPS == ja ]] && echo https || echo http)
echo
printf '  %b━━━%b━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━%b\n' "$OR" $'\e[38;5;240m' "$CL"
echo "  ${GN}✓ LinPrint wurde erfolgreich installiert!${CL}"
echo
# 2.0.9: Erstanmeldung im Rahmen (Breite passt sich an)
BOX=()
if [[ $WEB == ja ]]; then
  BOX+=("Weboberfläche:")
  command -v avahi-daemon >/dev/null 2>&1 && BOX+=("  ${PROTO}://${HOST}.local:${PORT}")
  BOX+=("  ${PROTO}://${IP:-<IP>}:${PORT}" "")
elif [[ $WEB == status ]]; then
  BOX+=("Statusseite:" "  ${PROTO}://${IP:-<IP>}:${PORT}/status" "  (Weboberfläche einschalten: sudo linprint web on)" "")
else
  BOX+=("Weboberfläche: aus (Headless) – einschalten: sudo linprint web on" "")
fi
if [[ $TLS_AUTO == ja && $HTTPS == ja ]]; then   # 2.0.9 (Punkt 116): https-Portale blockieren http
  BOX+=("Druck-API für das Befundportal (mit https://):" "  https://${IP:-<IP>}:${API_HTTP}/" "")
else
  BOX+=("Druck-API für das Befundportal:" "  http://${IP:-<IP>}:${API_HTTP}/" "")
fi
BOX+=("Benutzer:  $ADMIN_USER")
[[ -n "$GENERATED" ]] && BOX+=("Passwort:  $ADMIN_PW") || BOX+=("Passwort:  (bei der Installation selbst gewählt)")
ulen(){ python3 -c 'import sys;print(len(sys.argv[1]))' "$1"; }   # Zeichen, nicht Bytes (ä, ü …)
BW=60; for l in "${BOX[@]}"; do n=$(ulen "$l"); (( n + 2 > BW )) && BW=$(( n + 2 )); done
HR=$(printf '─%.0s' $(seq 1 "$BW"))
echo; echo "  ┌${HR}┐"
for l in "${BOX[@]}"; do printf '  │ %s%*s│\n' "$l" $(( BW - 1 - $(ulen "$l") )) ""; done
echo "  └${HR}┘"; echo
if [[ -n "$GENERATED" ]]; then
  ZF=/root/linprint-zugang.txt
  ( umask 077; printf 'LinPrint – Erstanmeldung (%s)\n\n%s\n\nNach dem Ändern des Passworts löschen: sudo rm %s\n' "$(date '+%d.%m.%Y %H:%M')" "$(printf '%s\n' "${BOX[@]}")" "$ZF" >"$ZF" ) 2>/dev/null \
    && echo "  ${DM}Zugangsdaten gespeichert in ${ZF} (nur root)${CL}"
fi
echo "  ${DM}Passwort ändern:  Weboberfläche → Konto  oder  sudo linprint passwd ${ADMIN_USER}${CL}"
echo
echo "  ${DM}Status: linprint status · Hilfe: linprint --help · Diagnose: linprint doctor${CL}"
echo "  ${DM}Protokoll der Installation: ${LOG}${CL}"
printf '  %b━━━%b━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━%b\n' "$OR" $'\e[38;5;240m' "$CL"
echo
# 2.0.9 (Punkt 108): direkt in die LinPrint-Konsole – nur mit Bildschirm-Sitzung (nicht bei RMM/Skripten)
if [[ -t 0 && -t 1 ]] && command -v linprint >/dev/null 2>&1; then
  read -rp "  LinPrint-Konsole jetzt öffnen? (J/n) " _open || _open=n
  if [[ ! "$_open" =~ ^[nN] ]]; then
    echo "  ${DM}(zurück zur Shell mit: exit)${CL}"; echo
    exec linprint
  fi
fi
