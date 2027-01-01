#!/usr/bin/env bash
# BlinkerCode installer: interactive, in English (French in the first menu or with --lang fr), safe to re-run.
#
#   curl -fsSL https://raw.githubusercontent.com/MrDDream/BlinkerCode/main/install.sh | bash
#   # or, from a clone:
#   git clone https://github.com/MrDDream/BlinkerCode.git ~/blinkercode && ~/blinkercode/install.sh
#
# Quick installation: a summary, one agreement, then everything runs by itself; the rest (AI agents, Coolify, Dokploy,
# mobile access) happens in the browser. Nothing runs with sudo before that agreement. --help lists the options,
# --dry-run shows every action without changing anything.
set -euo pipefail
HOME=${HOME:-$(getent passwd "$(id -u)" | cut -d: -f6)}

REPO_URL="${BLINKERCODE_REPO:-https://github.com/MrDDream/BlinkerCode.git}"
ADMIN=/usr/local/lib/blinkercode/blinkercode-admin

# --- Options -------------------------------------------------------------------------------------
YES=0
DRY_RUN=0
QUICK=0
OPT_ADMIN=""
REMOVE_ADMIN=0
UNINSTALL=0
HEADLESS=0                       # no web interface: set up from the desktop app
AGREED=${BLINKERCODE_AGREED:-0}  # summary already accepted before the code was downloaded
VIA=${BLINKERCODE_VIA:-}        # "tunnel": BlinkerCode reached through SSH
OPT_LANG=""
OPT_MODE=""
OPT_DIR=""
OPT_PORT=""
OPT_NETWORKS=""
OPT_PROJECTS=""
ORIG_ARGS=("$@")
UI_LANG="en"
UPDATING=0
PASSWORD=""

usage() {
  cat <<'EOF'
BlinkerCode installer

Usage: install.sh [options]
   or: curl -fsSL https://raw.githubusercontent.com/MrDDream/BlinkerCode/main/install.sh | bash -s -- [options]

  --quick               Quick installation, without the first menu.
  --headless            Without a web interface: BlinkerCode is set up from the desktop app (systemd only).
  --yes                 Accept the default answers (non-interactive). Never installs packages and
                        never runs sudo: those defaults are "no".
  --lang en|fr          Language of the installer and initial language of BlinkerCode (default: en).
  --mode systemd|docker Installation mode (default: systemd).
  --dir PATH            Where to clone BlinkerCode when the installer is piped (default: ~/blinkercode).
  --projects PATH       Projects folder (default: ~/projects, or ~/projets in French, or the one that exists).
  --port N              Port of BlinkerCode, for the web interface and the apps (default: 8787).
  --networks CIDRs      Comma-separated networks allowed to connect (default: detected LAN + VPN).
  --admin               Let BlinkerCode install Coolify, Dokploy and the Codex and Antigravity sandboxes from the web interface
                        (sudo, once). On an existing installation, does only that.
  --no-admin            Do not give that permission.
  --remove-admin        Take that permission back, then stop.
  --uninstall           Remove BlinkerCode from this server. Says what goes and what stays, then asks twice (never with --yes).
  --dry-run             Print the actions without changing anything.
  --help                Show this help.
EOF
}

die() { printf '\n%s\n' "$*" >&2; exit 1; }

parse_args() {
  while [ $# -gt 0 ]; do
    local arg=$1 val=""
    case $arg in
      --*=*) val=${arg#*=}; arg=${arg%%=*} ;;
    esac
    case $arg in
      --lang|--mode|--dir|--port|--networks|--projects)
        if [ -z "$val" ]; then
          [ $# -ge 2 ] || die "Missing value for $arg"
          val=$2; shift
        fi ;;
    esac
    case $arg in
      -y|--yes) YES=1 ;;
      --dry-run) DRY_RUN=1 ;;
      --no-agents-install) ;;  # kept for old commands: agents are now installed from the web interface
      --quick) QUICK=1 ;;
      --headless) HEADLESS=1; QUICK=1 ;;
      --admin) OPT_ADMIN=1 ;;
      --no-admin) OPT_ADMIN=0 ;;
      --remove-admin) REMOVE_ADMIN=1 ;;
      --uninstall) UNINSTALL=1 ;;
      --lang) OPT_LANG=$val ;;
      --mode) OPT_MODE=$val ;;
      --dir) OPT_DIR=$val ;;
      --port) OPT_PORT=$val ;;
      --networks) OPT_NETWORKS=$val ;;
      --projects) OPT_PROJECTS=$val ;;
      -h|--help) usage; exit 0 ;;
      *) usage >&2; die "Unknown option: $1" ;;
    esac
    shift
  done
  case $OPT_LANG in ""|en|fr) ;; *) die "--lang must be en or fr" ;; esac
  case $OPT_MODE in ""|systemd|docker) ;; *) die "--mode must be systemd or docker" ;; esac
  if [ "$UNINSTALL" = 1 ] && [ "$YES" = 1 ]; then die "--uninstall always asks for confirmation: remove --yes."; fi
  if [ "$HEADLESS" = 1 ] && [ "$OPT_MODE" = docker ]; then die "--headless needs --mode systemd"; fi
  return 0
}

# --- Output and questions ------------------------------------------------------------------------
if [ -t 1 ]; then
  B=$'\033[1m' DIM=$'\033[2m' RED=$'\033[31m' GRN=$'\033[32m' YEL=$'\033[33m' CYA=$'\033[36m' R=$'\033[0m'
else
  B="" DIM="" RED="" GRN="" YEL="" CYA="" R=""
fi

L() { if [ "$UI_LANG" = fr ]; then printf '%s' "$2"; else printf '%s' "$1"; fi; }
say() { printf '%s\n' "$(L "$1" "$2")"; }
ok() { printf '%s\n' "${GRN}✓${R} $(L "$1" "$2")"; }
warn() { printf '%s\n' "${YEL}!${R} $(L "$1" "$2")"; }
step() { printf '\n%s\n' "${B}${CYA}[$1/7]${R} ${B}$(L "$2" "$3")${R}"; }

# Questions are read on descriptor 3: the script itself may come from a pipe, and the terminal of a root session cannot be
# opened again by the normal user BlinkerCode is installed for.
setup_tty() {
  if [ -t 0 ]; then exec 3<&0
  elif { : </dev/tty; } 2>/dev/null; then exec 3</dev/tty
  elif [ "$YES" = 1 ]; then exec 3</dev/null
  else die "No terminal to ask questions: run it from a terminal, or add --yes (bash -s -- --yes)."
  fi
}

# menu VAR "title" "choice 1" "explanation 1" "choice 2" "explanation 2"…  → VAR = 1, 2… (first one by default)
menu() {
  local __var=$1 __title=$2 __n __cur=1 __i __k __rest __cols __first=1; shift 2
  local __t=("$@"); __n=$(( $# / 2 ))
  printf '\n%s\n' "${B}$__title${R}"
  if [ "$YES" = 1 ]; then printf '  → %s\n' "${__t[0]}"; printf -v "$__var" 1; return 0; fi
  if [ ! -t 1 ] || [ "${TERM:-dumb}" = dumb ]; then
    for ((__i = 0; __i < __n; __i++)); do printf '  %s) %s: %s\n' $((__i + 1)) "${__t[__i * 2]}" "${__t[__i * 2 + 1]}"; done
    while :; do
      ask __k "$(L "Your choice" "Ton choix")" 1
      [[ $__k =~ ^[0-9]+$ ]] && [ "$__k" -ge 1 ] && [ "$__k" -le "$__n" ] && break
    done
    printf -v "$__var" '%s' "$__k"; return 0
  fi
  __cols=$(stty size <&3 2>/dev/null | cut -d' ' -f2); [ "${__cols:-0}" -gt 20 ] || __cols=80
  printf '%s\n\033[?25l' "${DIM}$(L "Arrow keys to choose, Enter to confirm" "Flèches pour choisir, Entrée pour valider")${R}"
  while :; do
    [ $__first = 1 ] || printf '\033[%dA' $((__n * 2))
    __first=0
    for ((__i = 0; __i < __n; __i++)); do
      if [ $((__i + 1)) = $__cur ]; then printf '\033[K%s\n' "${CYA}❯ ${B}${__t[__i * 2]:0:__cols - 4}${R}"; else printf '\033[K  %s\n' "${__t[__i * 2]:0:__cols - 4}"; fi
      printf '\033[K    %s\n' "${DIM}${__t[__i * 2 + 1]:0:__cols - 6}${R}"
    done
    __k=""; IFS= read -rsn1 __k <&3 || { printf '\033[?25h'; die "$(L "Stopped." "Arrêté.")"; }
    case $__k in
      $'\033') __rest=""; IFS= read -rsn2 -t 0.2 __rest <&3 || true
        case $__rest in '[A'|OA) [ $__cur -gt 1 ] && __cur=$((__cur - 1)) ;; '[B'|OB) [ $__cur -lt "$__n" ] && __cur=$((__cur + 1)) ;; esac ;;
      k) [ $__cur -gt 1 ] && __cur=$((__cur - 1)) ;;
      j) [ $__cur -lt "$__n" ] && __cur=$((__cur + 1)) ;;
      [1-9]) [ "$__k" -le "$__n" ] && __cur=$__k ;;
      "") break ;;
    esac
  done
  printf '\033[?25h'
  printf -v "$__var" '%s' "$__cur"
}
trap '[ -t 1 ] && printf "\033[?25h"' EXIT

# ask VAR "question" "default"
ask() {
  local __var=$1 __q=$2 __def=${3-} __ans=""
  if [ "$YES" = 1 ]; then
    printf '%s %s\n' "$__q" "${DIM}[${__def}]${R} → ${__def}"
    __ans=$__def
  else
    read -r -p "$__q [${__def}]: " __ans <&3 || true
    [ -n "$__ans" ] || __ans=$__def
  fi
  printf -v "$__var" '%s' "$__ans"
}

# ask_yn "question" y|n  → status 0 for yes. With --yes, the default is taken.
ask_yn() {
  local q=$1 def=$2 hint ans=""
  # y_no_sudo: "yes" for a person, but --yes never runs sudo
  if [ "$def" = y_no_sudo ]; then def=y; [ "$YES" = 1 ] && def=n; fi
  if [ "$def" = y ]; then hint="$(L "[Y/n]" "[O/n]")"; else hint="$(L "[y/N]" "[o/N]")"; fi
  if [ "$YES" = 1 ]; then
    printf '%s %s → %s\n' "$q" "$hint" "$def"
    ans=$def
  else
    read -r -p "$q $hint " ans <&3 || true
    [ -n "$ans" ] || ans=$def
  fi
  case $ans in y|Y|yes|Yes|YES|o|O|oui|Oui|OUI) return 0 ;; *) return 1 ;; esac
}

# --- Actions (printed, and skipped with --dry-run) -----------------------------------------------
run() {
  if [ "$DRY_RUN" = 1 ]; then
    printf '%s\n' "${DIM}[dry-run]${R} $*"
  else
    printf '%s\n' "${DIM}→ $*${R}"
    "$@"
  fi
}

# run_sh "pipeline" : for the official one-line installers (curl … | bash)
run_sh() {
  if [ "$DRY_RUN" = 1 ]; then
    printf '%s\n' "${DIM}[dry-run]${R} $1"
  else
    printf '%s\n' "${DIM}→ $1${R}"
    bash -c "$1"
  fi
}

# write_file PATH MODE CONTENT  (written with umask 077, then chmod MODE)
write_file() {
  local path=$1 mode=$2 content=$3
  if [ "$DRY_RUN" = 1 ]; then
    printf '%s\n' "${DIM}[dry-run]${R} write $path (chmod $mode):"
    printf '%s\n' "$content" | sed -e 's/^\(BLINKERCODE_PASSWORD=\).*/\1********/' -e 's/^/    /'
  else
    printf '%s\n' "${DIM}→ write $path${R}"
    (umask 077 && printf '%s\n' "$content" >"$path")
    chmod "$mode" "$path"
  fi
}

# task "label" function : one line with a tick; the detail goes to a log, shown only if it fails
LOG=""
task() {
  local label=$1 pid rc=0 i=0 spin='|/-\\'; shift
  if [ "$DRY_RUN" = 1 ]; then printf '\n%s\n' "${B}$label${R}"; "$@"; return 0; fi
  [ -n "$LOG" ] || LOG=$(mktemp "${TMPDIR:-/tmp}/blinkercode-install-XXXXXX.log")
  printf '\n== %s\n' "$label" >>"$LOG"
  ( set -e; "$@" ) >>"$LOG" 2>&1 </dev/null &
  pid=$!
  if [ -t 1 ]; then
    while kill -0 $pid 2>/dev/null; do printf '\r  %s %s' "${CYA}${spin:i++ % 4:1}${R}" "$label"; sleep 0.15; done
    printf '\r\033[K'
  fi
  wait $pid || rc=$?
  if [ $rc = 0 ]; then printf '  %s\n' "${GRN}✓${R} $label"; return 0; fi
  printf '  %s\n\n' "${RED}✗ $label${R}"
  tail -n 12 "$LOG" | sed 's/^/    /'
  return 1
}
stop_task() { die "$(L "$1" "$2")
$(L "Full detail: $LOG" "Détail complet : $LOG")
$(L "Fix it, then run the same command again: it continues where it stopped." "Corrige, puis relance la même commande : elle reprend là où elle s'est arrêtée.")"; }

expand_path() {
  local p=$1
  case $p in
    "~") p=$HOME ;;
    "~/"*) p="$HOME/${p#\~/}" ;;
  esac
  case $p in
    /*) ;;
    *) p="$PWD/$p" ;;
  esac
  printf '%s' "${p%/}"
}

# --- System helpers ------------------------------------------------------------------------------
USER=${USER:-$(id -un)}
SUDO=""
[ "$(id -u)" = 0 ] || SUDO="sudo"
PM=""
detect_pm() {
  if command -v apt-get >/dev/null 2>&1; then PM=apt
  elif command -v dnf >/dev/null 2>&1; then PM=dnf
  elif command -v pacman >/dev/null 2>&1; then PM=pacman
  elif command -v zypper >/dev/null 2>&1; then PM=zypper
  else PM=""
  fi
}

pkg_name() { if [ "$1" = python3 ] && [ "$PM" = pacman ]; then printf python; else printf '%s' "$1"; fi; }

pkg_install_cmd() {
  local s=${SUDO:+$SUDO }
  case $PM in
    apt) printf '%s' "${s}apt-get update && ${s}apt-get install -y $*" ;;
    dnf) printf '%s' "${s}dnf install -y $*" ;;
    pacman) printf '%s' "${s}pacman -Sy --needed --noconfirm $*" ;;
    zypper) printf '%s' "${s}zypper --non-interactive install $*" ;;
  esac
}

pkg_install() {
  case $PM in
    apt) run $SUDO env DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a apt-get update && run $SUDO env DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a apt-get install -y "$@" ;;
    dnf) run $SUDO dnf install -y "$@" ;;
    pacman) run $SUDO pacman -Sy --needed --noconfirm "$@" ;;
    zypper) run $SUDO zypper --non-interactive install "$@" ;;
    *) return 1 ;;
  esac
}

# BlinkerCode needs Python 3.10: some distributions keep an older python3 and offer a newer one beside it
PYTHON=""
python_ok() {
  local p
  for p in python3 python3.14 python3.13 python3.12 python3.11 python3.10; do
    if command -v "$p" >/dev/null 2>&1 && "$p" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then PYTHON=$(command -v "$p"); return 0; fi
  done
  return 1
}

# MISSING=(packages) : what has to be installed first
MISSING=()
find_missing() {
  local tool
  MISSING=()
  detect_pm
  if ! python_ok; then
    if ! command -v python3 >/dev/null 2>&1; then MISSING+=("$(pkg_name python3)")
    else
      case $PM in
        dnf) MISSING+=(python3.12) ;;
        zypper) MISSING+=(python312) ;;
        *) die "$(L "BlinkerCode needs Python 3.10 or newer (found $(python3 -V 2>&1)). Upgrade this server's system first." \
                    "BlinkerCode demande Python 3.10 ou plus (trouvé : $(python3 -V 2>&1)). Mets d'abord à jour le système de ce serveur.")" ;;
      esac
    fi
  fi
  for tool in tmux git curl $([ "$HEADLESS" = 0 ] || echo openssl); do command -v "$tool" >/dev/null 2>&1 || MISSING+=("$tool"); done
}

docker_ok() {
  if [ "$DRY_RUN" = 1 ]; then command -v docker >/dev/null 2>&1; else docker compose version >/dev/null 2>&1; fi
}

ip2int() {
  local a b c d
  IFS=. read -r a b c d <<<"$1"
  printf '%s' $(( (a << 24) + (b << 16) + (c << 8) + d ))
}
int2ip() { printf '%s' "$(( ($1 >> 24) & 255 )).$(( ($1 >> 16) & 255 )).$(( ($1 >> 8) & 255 )).$(( $1 & 255 ))"; }
# network_of 192.168.1.42/24 → 192.168.1.0/24 (optional 2nd argument: other prefix length)
network_of() {
  local ip=${1%/*} p=${2:-${1#*/}} n mask
  n=$(ip2int "$ip")
  mask=$(( p == 0 ? 0 : (0xFFFFFFFF << (32 - p)) & 0xFFFFFFFF ))
  printf '%s/%s' "$(int2ip $(( n & mask )))" "$p"
}
is_cgnat() { local n; n=$(ip2int "${1%/*}"); [ $(( n & 0xFFC00000 )) -eq $(( (100 << 24) | (64 << 16) )) ]; }

DEFAULT_IFACE=""
LAN_IP=""
detect_lan() {
  command -v ip >/dev/null 2>&1 || return 0
  DEFAULT_IFACE=$(ip -4 route show default 2>/dev/null | awk '{for (i = 1; i < NF; i++) if ($i == "dev") { print $(i + 1); exit }}')
  [ -n "$DEFAULT_IFACE" ] || return 0
  LAN_IP=$(ip -o -4 addr show dev "$DEFAULT_IFACE" scope global 2>/dev/null | awk '{print $4; exit}')
}

detect_networks() {
  local nets=() cidr iface addr
  if [ -n "$DEFAULT_IFACE" ]; then
    cidr=$(ip -4 route show dev "$DEFAULT_IFACE" scope link proto kernel 2>/dev/null | awk '$1 ~ /\// {print $1; exit}')
    if [ -z "$cidr" ] && [ -n "$LAN_IP" ]; then cidr=$(network_of "$LAN_IP"); fi
    [ -n "$cidr" ] && nets+=("$cidr")
  fi
  if command -v ip >/dev/null 2>&1; then
    while read -r iface addr; do
      case $iface in
        tailscale*|wt*|wg*|nb*|netbird*)
          if is_cgnat "$addr"; then nets+=("100.64.0.0/10"); else nets+=("$(network_of "$addr" 16)"); fi ;;
      esac
    done < <(ip -o -4 addr show 2>/dev/null | awk '{print $2, $4}')
  fi
  [ ${#nets[@]} -gt 0 ] || nets=("192.168.0.0/16" "100.64.0.0/10")
  # unique, in order
  printf '%s\n' "${nets[@]}" | awk '!seen[$0]++' | paste -sd, -
}

is_private() {  # private, VPN (100.64.0.0/10), link-local or loopback IPv4 address
  local n; n=$(ip2int "${1%/*}")
  [ $((n >> 24)) = 10 ] || [ $((n >> 24)) = 127 ] || [ $((n >> 20)) = $(((172 << 4) + 1)) ] || [ $((n >> 16)) = $(((192 << 8) + 168)) ] \
    || [ $((n >> 16)) = $(((169 << 8) + 254)) ] || is_cgnat "$1"
}
is_ipv4() { [[ ${1:-} =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ ]]; }

# Address this person connects from, when they are on SSH
CLIENT_IP=${SSH_CONNECTION:-}
CLIENT_IP=${CLIENT_IP%% *}
# Is this server reached from the Internet (public address, or an SSH connection coming from one)?
on_internet() {
  if [ -n "$LAN_IP" ] && ! is_private "$LAN_IP"; then return 0; fi
  is_ipv4 "$CLIENT_IP" && ! is_private "$CLIENT_IP"
}
vpn_networks() {
  command -v ip >/dev/null 2>&1 || return 0
  ip -o -4 addr show 2>/dev/null | awk '$2 ~ /^(tailscale|wt|wg|nb|netbird)/ {print $4}' | while read -r a; do
    if is_cgnat "$a"; then echo 100.64.0.0/10; elif is_private "$a"; then network_of "$a" 16; echo; fi
  done | awk 'NF && !s[$0]++' | paste -sd, -
}

port_free() { ! command -v ss >/dev/null 2>&1 || [ -z "$(ss -ltnH "sport = :$1" 2>/dev/null)" ]; }

FIREWALL=""
detect_firewall() {
  if grep -qs '^ENABLED=yes' /etc/ufw/ufw.conf; then FIREWALL=ufw
  elif systemctl is-active --quiet firewalld 2>/dev/null; then FIREWALL=firewalld
  fi
}
# Opens the port to the allowed networks only, never to everyone
open_firewall() {
  local net fam nets=()
  IFS=, read -r -a nets <<<"$NETWORKS"
  for net in "${nets[@]}"; do
    case $net in 127.*|::1*) continue ;; *:*) fam=ipv6 ;; *) fam=ipv4 ;; esac
    if [ "$FIREWALL" = ufw ]; then run $SUDO ufw allow from "$net" to any port "$PORT" proto tcp comment BlinkerCode
    else run $SUDO firewall-cmd --permanent --add-rich-rule="rule family=$fam source address=$net port port=$PORT protocol=tcp accept"
    fi
  done
  [ "$FIREWALL" != firewalld ] || run $SUDO firewall-cmd --reload
}

setup_admin() { run $SUDO bash "$APP_DIR/deploy/blinkercode-admin" setup "$USER"; }

initial_password_file() {
  local f
  for f in initial-password.txt mot-de-passe-initial.txt; do
    [ -f "$HOME/.config/$SVC/$f" ] && { printf '%s' "$HOME/.config/$SVC/$f"; return 0; }
  done
  return 1
}

enable_linger() { linger_enabled || run loginctl enable-linger "$USER" 2>/dev/null </dev/null || run $SUDO loginctl enable-linger "$USER"; }
linger_enabled() { loginctl show-user "$USER" -p Linger 2>/dev/null | grep -q yes; }

offer_linger() {
  linger_enabled && return 0
  say "Without this setting, BlinkerCode stops when you log out and does not start with the server." \
      "Sans ce réglage, BlinkerCode s'arrête à ta déconnexion et ne démarre pas avec le serveur."
  if ask_yn "$(L "Enable it now (sudo loginctl enable-linger $USER)?" "L'activer maintenant (sudo loginctl enable-linger $USER) ?")" y_no_sudo; then
    run $SUDO loginctl enable-linger "$USER" || warn "Failed: run it yourself later." "Échec : lance-la toi-même plus tard."
  else
    say "Later: sudo loginctl enable-linger $USER" "Plus tard : sudo loginctl enable-linger $USER"
  fi
}

# --- Bootstrap (installer piped from curl) -------------------------------------------------------
APP_DIR=""
find_checkout() {
  local src=${BASH_SOURCE[0]:-} dir
  [ -n "$src" ] && [ -f "$src" ] || return 1
  dir=$(cd "$(dirname "$src")" && pwd)
  [ -f "$dir/server.py" ] && [ -f "$dir/blinkercode/__init__.py" ] || return 1
  APP_DIR=$dir
}

# First screen: quick or custom, and the other language
choose_how() {
  local c other
  [ "$QUICK" = 1 ] && return 0
  [ "$YES" = 1 ] && return 0
  while :; do
    if [ "$UI_LANG" = fr ]; then other=English; else other=Français; fi
    menu c "$(L "How do you want to install BlinkerCode?" "Comment installer BlinkerCode ?")" \
      "$(L "Quick (recommended)" "Rapide (conseillé)")" "$(L "Everything by itself, after one question." "Tout se fait tout seul, après une seule question.")" \
      "$(L "Without a web page" "Sans page web")" "$(L "Only for the desktop app: everything is set up from your PC." "Pour l'application de bureau seulement : tout se règle depuis ton PC.")" \
      "$(L "Custom" "Personnalisé")" "$(L "Choose the folder, port, networks, Docker…" "Choisir le dossier, le port, les réseaux, Docker…")" \
      "$other" "$(L "Continuer en français" "Continue in English")"
    case $c in
      1) QUICK=1; return 0 ;;
      2) QUICK=1; HEADLESS=1; return 0 ;;
      3) return 0 ;;
      *) if [ "$UI_LANG" = fr ]; then UI_LANG=en; else UI_LANG=fr; fi ;;
    esac
  done
}

banner() {
  printf '\n%s\n' "${B}BlinkerCode${R} ${DIM}$1${R}"
  say "Your AI coding agents on your own server, from any browser." "Tes IA de programmation sur ton serveur, depuis n'importe quel navigateur."
}

clone_code() {
  local dest=$1
  if [ -f "$dest/install.sh" ] && [ -f "$dest/server.py" ]; then return 0; fi
  if [ -e "$dest" ] && [ -n "$(ls -A "$dest" 2>/dev/null)" ]; then
    printf '%s\n' "$(L "$dest exists and is not empty: choose another folder (--dir)." "$dest existe et n'est pas vide : choisis un autre dossier (--dir).")"; return 1
  fi
  run git clone "$REPO_URL" "$dest"
}

continue_from() {  # the downloaded copy takes over
  local dest=$1; shift
  if [ ! -f "$dest/install.sh" ]; then
    say "[dry-run] The installer would now continue with $dest/install.sh." \
        "[dry-run] L'installateur continuerait maintenant avec $dest/install.sh."
    exit 0
  fi
  exec bash "$dest/install.sh" ${ORIG_ARGS[@]+"${ORIG_ARGS[@]}"} --lang "$UI_LANG" --dir "$dest" "$@"
}

bootstrap() {
  local dest
  dest=$(expand_path "${OPT_DIR:-$HOME/blinkercode}")
  if [ "$QUICK" = 1 ]; then
    [ ! -f "$dest/server.py" ] || continue_from "$dest" --quick $([ "$HEADLESS" = 0 ] || echo --headless)
    quick_plan "$dest"
    quick_prereqs
    task "$(L "Download BlinkerCode" "Télécharger BlinkerCode")" clone_code "$dest" || stop_task "The download failed." "Le téléchargement a échoué."
    export BLINKERCODE_AGREED=1 BLINKERCODE_VIA=$VIA
    continue_from "$dest" --quick --port "$PORT" --networks "$NETWORKS" "$([ "$OPT_ADMIN" = 1 ] && echo --admin || echo --no-admin)" \
      $([ "$HEADLESS" = 0 ] || echo --headless)
  fi
  ask dest "$(L "Folder for BlinkerCode" "Dossier de BlinkerCode")" "$dest"
  dest=$(expand_path "$dest")
  check_prereqs
  clone_code "$dest" || exit 1
  continue_from "$dest"
}

# --- Started as root (new VPS): BlinkerCode runs as a normal user ----------------------------------
# "blinkercode" for every session, root's and the ones already open: ~/.local/bin is only found after logging in again.
# This file belongs to root and gives up root's rights first: nothing the user can change is ever run as root.
COMMAND=/usr/local/bin/blinkercode
COMMAND_MARK="# Written by the BlinkerCode installer"
command_ready() { grep -qF "$COMMAND_MARK: runs the command of $USER," "$COMMAND" 2>/dev/null && grep -qF 'clean_system ()' "$COMMAND"; }

# What BlinkerCode has outside the home folder, removed as root. Only what belongs to this user's installation.
# Copied as is into the command above, so it must stand on its own.
clean_system() {  # clean_system UID HOME KEEP_SETTINGS PORT
  local uid=$1 home=$2 keep=$3 port=$4 name rule line f=/etc/apparmor.d/blinkercode-antigravity
  name=$(id -nu "$uid") || return 1
  if grep -qsF "$home/" "$f"; then
    apparmor_parser -R "$f" 2>/dev/null || true
    rm -f "$f"
  fi
  rule=/etc/sudoers.d/blinkercode
  if [ ! -e "$rule" ] || grep -q "^#$uid ALL=" "$rule"; then
    rm -rf "$rule" /usr/local/lib/blinkercode
    [ "$keep" = 1 ] || rm -rf /var/lib/blinkercode-admin
  fi
  if [[ $port =~ ^[0-9]{1,5}$ ]]; then
    if command -v ufw >/dev/null 2>&1; then
      ufw show added 2>/dev/null | sed -n -E "s/^ufw (allow from [0-9a-fA-F.:\/]+ to any port $port proto tcp) comment 'BlinkerCode'\$/\1/p" | while read -r line; do
        # shellcheck disable=SC2086
        ufw delete $line >/dev/null </dev/null || true
      done || true
    fi
    if command -v firewall-cmd >/dev/null 2>&1 && firewall-cmd --state >/dev/null 2>&1; then
      firewall-cmd --permanent --list-rich-rules | grep -E "^rule family=\"ipv[46]\" source address=\"[0-9a-fA-F.:/]+\" port port=\"$port\" protocol=\"tcp\" accept\$" | while read -r line; do
        firewall-cmd --permanent --remove-rich-rule="$line" >/dev/null </dev/null || true
      done || true
      firewall-cmd --reload >/dev/null || true
    fi
  fi
  if grep -qsF "# Written by the BlinkerCode installer: runs the command of $name," /usr/local/bin/blinkercode; then rm -f /usr/local/bin/blinkercode; fi
}
# Port of a user's installation, read with that user's rights
user_port() {  # user_port USER HOME
  local port
  port=$(runuser -u "$1" -- sed -n -E 's/^(BLINKERCODE|HELMSHELL)_PORT=([0-9]{1,5})$/\2/p' "$2/.config/blinkercode/blinkercode.env" "$2/.config/helmshell/helmshell.env" 2>/dev/null | tail -n1)
  printf '%s' "${port:-8787}"
}

system_command() {  # system_command USER HOME
  local tmp
  if [ -e "$COMMAND" ] && ! grep -qF "$COMMAND_MARK" "$COMMAND" 2>/dev/null; then return 0; fi  # someone else's program
  [[ $1 =~ ^[A-Za-z0-9._-]+$ && $2 =~ ^[A-Za-z0-9._/-]+$ ]] || return 1
  tmp=$(mktemp)
  cat >"$tmp" <<EOF
#!/bin/bash
$COMMAND_MARK: runs the command of $1, the user BlinkerCode belongs to.
cmd=$2/.local/bin/blinkercode
if [ "\$(id -u)" = 0 ]; then
  cd /
  as=(runuser -u $1 -- env HOME=$2 USER=$1 LOGNAME=$1 XDG_RUNTIME_DIR=/run/user/$(id -u "$1"))
  [ "\${1:-}" = uninstall ] || exec "\${as[@]}" "\$cmd" "\$@"
  # The user's part first (questions included). It answers 77 or 78 once done: then root removes what is root's.
$(declare -f clean_system user_port)
  port=\$(user_port $1 $2)
  "\${as[@]}" BLINKERCODE_ROOT=1 "\$cmd" "\$@"
  rc=\$?
  case \$rc in 77) clean_system $(id -u "$1") $2 0 "\$port" ;; 78) clean_system $(id -u "$1") $2 1 "\$port" ;; *) exit \$rc ;; esac
  exit
fi
if [ "\$(id -un)" != $1 ]; then echo "BlinkerCode belongs to the user $1." >&2; exit 1; fi
exec "\$cmd" "\$@"
EOF
  run $SUDO mkdir -p "${COMMAND%/*}" && run $SUDO install -m 755 "$tmp" "$COMMAND" || { rm -f "$tmp"; return 1; }
  rm -f "$tmp"
}
offer_command() {
  if [ "$YES" = 1 ] || command_ready || ! can_sudo; then return 0; fi
  if ask_yn "$(L "Make the 'blinkercode' command work in every session (sudo)?" "Rendre la commande « blinkercode » utilisable dans toutes les sessions (sudo) ?")" y_no_sudo; then
    system_command "$USER" "$HOME" || warn "Not done: log in again to use it." "Pas fait : reconnecte-toi pour t'en servir."
  fi
}

as_normal_user() {
  local users=() args=() u c name home tmp
  if [ "$YES" = 1 ]; then
    die "$(L "You are root: create a normal user, then run this command as that user." "Tu es root : crée un utilisateur normal, puis lance cette commande avec lui.")"
  fi
  say "" ""
  say "You are connected as root, the server's administrator. For safety, BlinkerCode and your AI agents must run as a normal user." \
      "Tu es connecté en root, l'administrateur du serveur. Par sécurité, BlinkerCode et tes IA doivent tourner avec un utilisateur normal."
  while IFS=: read -r name _ u _ _ home _; do
    if [ "$u" -ge 1000 ] && [ "$u" -lt 60000 ] && [ -d "$home" ]; then users+=("$name"); fi
  done </etc/passwd
  for u in ${users[@]+"${users[@]}"}; do args+=("$u" "$(L "User already on this server" "Utilisateur déjà présent sur ce serveur")"); done
  menu c "$(L "Which user?" "Quel utilisateur ?")" ${args[@]+"${args[@]}"} \
    "$(L "Create a user" "Créer un utilisateur")" "$(L "You choose a name and a password." "Tu choisis un nom et un mot de passe.")"
  if [ "$c" -le ${#users[@]} ]; then name=${users[c - 1]}
  else
    while :; do
      ask name "$(L "Name (lowercase letters)" "Nom (lettres minuscules)")" blinker
      [[ $name =~ ^[a-z][a-z0-9_-]{0,30}$ ]] && ! id "$name" >/dev/null 2>&1 && break
      warn "This name is taken or not valid." "Ce nom est déjà pris ou n'est pas valable."
    done
    run useradd -m -s /bin/bash "$name"
    say "Choose this user's password (nothing shows while you type):" "Choisis le mot de passe de cet utilisateur (rien ne s'affiche pendant la frappe) :"
    if [ "$DRY_RUN" = 1 ]; then run passwd "$name"
    else until passwd "$name" <&3; do say "Try again." "Recommence."; done
    fi
    detect_pm
    command -v sudo >/dev/null 2>&1 || pkg_install sudo
    if getent group sudo >/dev/null; then run usermod -aG sudo "$name"; elif getent group wheel >/dev/null; then run usermod -aG wheel "$name"; fi
  fi
  find_missing
  if [ ${#MISSING[@]} -gt 0 ] && [ -n "$PM" ] && ask_yn "$(L "Install what is missing (${MISSING[*]})?" "Installer ce qui manque (${MISSING[*]}) ?")" y; then
    task "$(L "Install ${MISSING[*]}" "Installer ${MISSING[*]}")" pkg_install "${MISSING[@]}" || stop_task "These programs could not be installed." "Ces programmes n'ont pas pu être installés."
  fi
  run loginctl enable-linger "$name"
  if [ "$DRY_RUN" = 1 ]; then say "[dry-run] The installer would now continue as $name." "[dry-run] L'installateur continuerait maintenant avec $name."; exit 0; fi
  for _ in 1 2 3 4 5 6 7 8 9 10; do [ -S "/run/user/$(id -u "$name")/bus" ] && break; sleep 1; done
  tmp=$(mktemp -d); chmod 755 "$tmp"
  if [ -n "$APP_DIR" ]; then cp -r "$APP_DIR" "$tmp/code"; REPO_FROM="$tmp/code"; else REPO_FROM=""; fi
  home=$(getent passwd "$name" | cut -d: -f6)
  if [ -n "$REPO_FROM" ] && [ ! -e "$home/blinkercode" ]; then cp -r "$REPO_FROM" "$home/blinkercode"; chown -R "$name:" "$home/blinkercode"; fi
  if [ -f "$home/blinkercode/install.sh" ]; then set -- bash "$home/blinkercode/install.sh"
  else
    curl -fsSL "https://raw.githubusercontent.com/MrDDream/BlinkerCode/main/install.sh" -o "$tmp/install.sh" && chmod 644 "$tmp/install.sh"
    set -- bash "$tmp/install.sh"
  fi
  system_command "$name" "$home" || true
  cd /
  exec runuser -u "$name" -- env HOME="$home" USER="$name" LOGNAME="$name" XDG_RUNTIME_DIR="/run/user/$(id -u "$name")" \
    SSH_CONNECTION="${SSH_CONNECTION:-}" "$@" ${ORIG_ARGS[@]+"${ORIG_ARGS[@]}"} --lang "$UI_LANG"
}

# --- Quick installation ----------------------------------------------------------------------------
quick_networks() {
  local vpn c args=()
  if [ -n "$OPT_NETWORKS" ]; then NETWORKS=$OPT_NETWORKS; return 0; fi
  if ! on_internet; then NETWORKS=$(detect_networks); return 0; fi
  vpn=$(vpn_networks)
  say "" ""
  if [ "$HEADLESS" = 1 ]; then
    warn "This server is on the Internet. BlinkerCode gives full control of it: your PC reaches it through a VPN or SSH, never directly." \
         "Ce serveur est sur Internet. BlinkerCode en donne le contrôle complet : ton PC le joint par un VPN ou par SSH, jamais directement."
  else
    warn "This server is on the Internet. BlinkerCode gives full control of it, and its page is not encrypted (HTTP): do not open it to everyone." \
         "Ce serveur est sur Internet. BlinkerCode en donne le contrôle complet, et sa page n'est pas chiffrée (HTTP) : ne l'ouvre pas à tout le monde."
  fi
  [ -z "$vpn" ] || args+=("$(L "Through my VPN (recommended)" "Par mon VPN (conseillé)")" "$vpn")
  args+=("$(L "Through SSH$([ -n "$vpn" ] || echo ' (recommended)')" "Par SSH$([ -n "$vpn" ] || echo ' (conseillé)')")" "$([ "$HEADLESS" = 1 ] && L "Encrypted. The app on your PC opens the connection itself." "Chiffré. L'application de ton PC ouvre elle-même la connexion." || L "Encrypted. One command to run on your computer, shown at the end." "Chiffré. Une commande à lancer sur ton ordinateur, donnée à la fin.")")
  if [ "$HEADLESS" = 0 ] && is_ipv4 "$CLIENT_IP" && ! is_private "$CLIENT_IP"; then
    args+=("$(L "Only from my current address" "Seulement depuis mon adresse actuelle")" "$(L "$CLIENT_IP. Not encrypted, and stops working if your address changes." "$CLIENT_IP. Non chiffré, et ne marche plus si ton adresse change.")")
  fi
  menu c "$(L "How will you reach BlinkerCode?" "Comment joindras-tu BlinkerCode ?")" "${args[@]}"
  [ -n "$vpn" ] || c=$((c + 1))
  case $c in
    1) NETWORKS=$vpn ;;
    2) NETWORKS=127.0.0.1/32; VIA=tunnel ;;
    *) NETWORKS=$CLIENT_IP/32 ;;
  esac
}

can_sudo() { [ "$(id -u)" = 0 ] || { command -v sudo >/dev/null 2>&1 && { sudo -n true 2>/dev/null || id -nG | grep -qwE 'sudo|wheel|admin|root'; }; }; }

quick_plan() {
  local dest=$1 line
  find_missing
  detect_firewall
  PORT=${OPT_PORT:-8787}
  if [ -z "$OPT_PORT" ]; then while ! port_free "$PORT" && [ "$PORT" -lt 8887 ]; do PORT=$((PORT + 1)); done; fi
  quick_networks
  if [ "$NETWORKS" = 127.0.0.1/32 ]; then FIREWALL=""; fi
  if [ -z "$OPT_ADMIN" ]; then if [ "$YES" != 1 ] && can_sudo; then OPT_ADMIN=1; else OPT_ADMIN=0; fi; fi
  [ "$YES" != 1 ] || FIREWALL=""
  printf '\n%s\n' "${B}$(L "Here is what I am going to do:" "Voici ce que je vais faire :")${R}"
  item() { printf '  • %s\n' "$(L "$1" "$2")"; }
  [ ${#MISSING[@]} -eq 0 ] || item "install what is missing: ${MISSING[*]}" "installer ce qui manque : ${MISSING[*]}"
  [ -f "$dest/server.py" ] || item "download BlinkerCode into $dest" "télécharger BlinkerCode dans $dest"
  item "start BlinkerCode now, and each time the server starts" "lancer BlinkerCode maintenant, et à chaque démarrage du serveur"
  [ "$HEADLESS" = 0 ] || item "serve no web page: you set everything up from the desktop app" "ne servir aucune page web : tu règles tout depuis l'application de bureau"
  if [ "$VIA" = tunnel ]; then item "make it reachable only through SSH (port $PORT)" "le rendre accessible seulement par SSH (port $PORT)"
  else item "make it reachable only from: ${NETWORKS//,/, } (port $PORT)" "le rendre accessible seulement depuis : ${NETWORKS//,/, } (port $PORT)"; fi
  [ -z "$FIREWALL" ] || item "open this port in the $FIREWALL firewall, for these addresses only" "ouvrir ce port dans le pare-feu $FIREWALL, pour ces adresses seulement"
  if [ "$OPT_ADMIN" = 1 ]; then
    command_ready || item "add the 'blinkercode' command for every session" "ajouter la commande « blinkercode » pour toutes les sessions"
    item "let BlinkerCode install Coolify, Dokploy and the Codex and Antigravity sandboxes as administrator, only when you ask for it" \
         "permettre à BlinkerCode d'installer Coolify, Dokploy et les bacs à sable de Codex et d'Antigravity en administrateur, seulement quand tu le demandes"
    printf '    %s\n' "${DIM}$(L "To take this back later: $ADMIN remove (with sudo), or in Settings." "À retirer quand tu veux dans les Paramètres, ou avec : sudo $ADMIN remove")${R}"
  fi
  printf '\n'
  ask_yn "$(L "Shall I start?" "Je commence ?")" y || { say "Nothing was changed." "Rien n'a été changé."; exit 0; }
  AGREED=1
}

# One password, before the work: afterwards nothing waits for an answer
quick_sudo() {
  { [ -n "$SUDO" ] && [ "$DRY_RUN" != 1 ] && [ "$YES" != 1 ]; } || return 0
  if [ ${#MISSING[@]} -eq 0 ] && [ "$OPT_ADMIN" != 1 ] && [ -z "$FIREWALL" ]; then return 0; fi
  sudo -n true 2>/dev/null && return 0
  say "Your password on this server (nothing shows while you type):" "Ton mot de passe sur ce serveur (rien ne s'affiche pendant la frappe) :"
  if ! sudo -v; then
    [ ${#MISSING[@]} -eq 0 ] || die "$(L "Without it, I cannot install: ${MISSING[*]}." "Sans lui, je ne peux pas installer : ${MISSING[*]}.")"
    warn "I continue without the administrator steps." "Je continue sans les étapes d'administrateur."
    OPT_ADMIN=0 FIREWALL=""
  fi
}

quick_prereqs() {
  quick_sudo
  [ ${#MISSING[@]} -gt 0 ] || return 0
  [ -n "$PM" ] || die "$(L "Install ${MISSING[*]} with your package manager, then run the same command again." "Installe ${MISSING[*]} avec ton gestionnaire de paquets, puis relance la même commande.")"
  if [ "$YES" = 1 ] && [ "$DRY_RUN" != 1 ]; then die "$(L "Required: $(pkg_install_cmd "${MISSING[*]}")" "Requis : $(pkg_install_cmd "${MISSING[*]}")")"; fi
  task "$(L "Install ${MISSING[*]}" "Installer ${MISSING[*]}")" pkg_install "${MISSING[@]}" || stop_task "These programs could not be installed." "Ces programmes n'ont pas pu être installés."
  [ "$DRY_RUN" = 1 ] || { find_missing; [ ${#MISSING[@]} -eq 0 ] || die "$(L "Still missing: ${MISSING[*]}" "Il manque encore : ${MISSING[*]}")"; }
}

quick_install() {
  MODE=systemd
  if [ "$AGREED" = 1 ]; then find_missing; detect_firewall; PORT=${OPT_PORT:-8787}; NETWORKS=$OPT_NETWORKS; [ "$NETWORKS" != 127.0.0.1/32 ] || FIREWALL=""
  else quick_plan "$APP_DIR"
  fi
  quick_prereqs
  command -v systemctl >/dev/null 2>&1 || die "$(L "BlinkerCode needs systemd, missing on this system." "BlinkerCode demande systemd, absent de ce système.")"
  PROJECTS=${OPT_PROJECTS:-}
  if [ -z "$PROJECTS" ]; then
    if [ -d "$HOME/projets" ]; then PROJECTS="$HOME/projets"; elif [ -d "$HOME/projects" ]; then PROJECTS="$HOME/projects"
    elif [ "$UI_LANG" = fr ]; then PROJECTS="$HOME/projets"; else PROJECTS="$HOME/projects"; fi
  fi
  PROJECTS=$(expand_path "$PROJECTS")
  task "$(L "Start BlinkerCode" "Lancer BlinkerCode")" quick_service || stop_task "BlinkerCode did not start." "BlinkerCode n'a pas démarré."
  if [ "$YES" != 1 ]; then
    task "$(L "Start it with the server" "Le lancer avec le serveur")" enable_linger || warn "BlinkerCode will stop when you log out." "BlinkerCode s'arrêtera à ta déconnexion."
  fi
  if [ -n "$FIREWALL" ]; then
    task "$(L "Open port $PORT in the firewall" "Ouvrir le port $PORT dans le pare-feu")" open_firewall || warn "Open port $PORT yourself in $FIREWALL." "Ouvre toi-même le port $PORT dans $FIREWALL."
  fi
  if [ "$OPT_ADMIN" = 1 ] && ! command_ready; then
    task "$(L "Add the 'blinkercode' command" "Ajouter la commande « blinkercode »")" system_command "$USER" "$HOME" \
      || warn "Log in again to use it." "Reconnecte-toi pour t'en servir."
  fi
  if [ "$OPT_ADMIN" = 1 ]; then
    task "$(L "Allow installations from BlinkerCode" "Permettre les installations depuis BlinkerCode")" setup_admin \
      || warn "Not done: you can allow it later in Settings." "Pas fait : tu pourras l'autoriser plus tard dans les Paramètres."
  fi
  final_message "$PORT" systemd
}
# The `blinkercode` command (pair a PC, change the password, open or close the web interface…), next to the AI agents
link_command() {
  local to="$HOME/.local/bin/blinkercode"
  if [ -e "$to" ] && [ ! -L "$to" ]; then warn "$to already exists: not replaced." "$to existe déjà : pas remplacé."; return 0; fi
  run mkdir -p "$HOME/.local/bin"
  run ln -sfn "$APP_DIR/bin/blinkercode" "$to"
}
quick_service() { run mkdir -p "$PROJECTS"; install_service; wait_ready "$PORT"; }

# --- Existing installation: update ---------------------------------------------------------------
# Installed when the project was called Helmshell: the service and the data folder keep that name.
SVC=blinkercode
if [ ! -f "$HOME/.config/blinkercode/config.json" ] && { [ -f "$HOME/.config/helmshell/config.json" ] || [ -f "$HOME/.config/systemd/user/helmshell.service" ]; }; then
  SVC=helmshell
fi
SERVICE_FILE="$HOME/.config/systemd/user/$SVC.service"
ENV_FILE="$HOME/.config/$SVC/$SVC.env"

render_service() {
  local content py
  content=$(<"$APP_DIR/deploy/blinkercode.service")
  python_ok || true
  py=${PYTHON:-/usr/bin/python3}
  shopt -u patsub_replacement 2>/dev/null || true
  content=${content//"%h/.config/blinkercode/blinkercode.env"/"$ENV_FILE"}
  content=${content//"%h/blinkercode"/"$APP_DIR"}
  content=${content//"/usr/bin/python3"/"$py"}
  run mkdir -p "$HOME/.config/systemd/user"
  write_file "$SERVICE_FILE" 644 "$content"
}

# deploy/.env written before the rename: same values under the new names (a copy is kept as .env.bak).
migrate_docker_env() {
  local f="$APP_DIR/deploy/.env" content
  grep -q '^HELMSHELL_' "$f" 2>/dev/null || return 0
  backup "$f"
  content=$(sed -E 's/^(#?)HELMSHELL_/\1BLINKERCODE_/' "$f")
  if [ "$SVC" = helmshell ]; then content+=$'\n'"BLINKERCODE_CONFIG=.config/helmshell"; fi
  write_file "$f" 600 "$content"
}

update_existing() {
  local mode=$1
  if [ -e "$APP_DIR/.git" ]; then
    run git -C "$APP_DIR" pull --ff-only || die "$(L "git pull failed (local changes?). Fix it, then re-run the installer." "git pull a échoué (modifications locales ?). Corrige, puis relance l'installateur.")"
  else
    warn "$APP_DIR is not a git clone: code not updated." "$APP_DIR n'est pas un clone git : code non mis à jour."
  fi
  if [ "$mode" = docker ]; then
    migrate_docker_env
    run docker compose -f "$APP_DIR/deploy/docker-compose.yml" --env-file "$APP_DIR/deploy/.env" pull
    run docker compose -f "$APP_DIR/deploy/docker-compose.yml" --env-file "$APP_DIR/deploy/.env" up -d --remove-orphans
  else
    render_service
    link_command
    run systemctl --user daemon-reload
    run systemctl --user restart $SVC
    offer_command
  fi
  ok "BlinkerCode updated, settings kept." "BlinkerCode mis à jour, réglages conservés."
  UPDATING=1
  final_message "$(existing_port "$mode")" "$mode"
  exit 0
}

# Is the web interface closed on this installation?
without_web() { grep -qE '"web_enabled": *false' "$HOME/.config/$SVC/config.json" 2>/dev/null; }
existing_port() {
  local f p=""
  if [ "$1" = docker ]; then f="$APP_DIR/deploy/.env"; else f=$ENV_FILE; fi
  [ -f "$f" ] && p=$(sed -n -E 's/^(BLINKERCODE|HELMSHELL)_PORT=//p' "$f" | tail -n1)
  printf '%s' "${p:-8787}"
}

check_existing() {
  local mode=""
  if [ -f "$SERVICE_FILE" ] || [ -f "$ENV_FILE" ]; then mode=systemd
  elif [ -f "$APP_DIR/deploy/.env" ]; then mode=docker
  fi
  [ -n "$mode" ] || return 0
  printf '\n'
  ok "Existing BlinkerCode installation found ($mode)." "Installation existante de BlinkerCode trouvée ($mode)."
  if [ "$HEADLESS" = 1 ] && ! without_web; then
    say "It has a web interface. To do without it, once it is up to date: 'blinkercode pair' to pair your PC, then 'blinkercode web off'." \
        "Elle a une interface web. Pour t'en passer, une fois à jour : « blinkercode pair » pour relier ton PC, puis « blinkercode web off »."
    HEADLESS=0
  fi
  if ask_yn "$(L "Update it (git pull + restart, settings kept)?" "La mettre à jour (git pull + redémarrage, réglages conservés) ?")" y; then
    update_existing "$mode"
  fi
  say "Continuing with a full reconfiguration (current files are backed up as *.bak)." \
      "On continue avec une reconfiguration complète (les fichiers actuels sont sauvegardés en *.bak)."
}

backup() {
  [ -f "$1" ] || return 0
  run cp -p "$1" "$1.bak"
}

# --- Steps ---------------------------------------------------------------------------------------
check_prereqs() {
  step 1 "Required programs" "Programmes nécessaires"
  find_missing
  if [ ${#MISSING[@]} -eq 0 ]; then ok "Everything is there." "Tout est là."; return 0; fi
  warn "Missing: ${MISSING[*]}" "Manquant : ${MISSING[*]}"
  if [ -z "$PM" ]; then
    die "$(L "Install them with your package manager, then re-run the installer." "Installe-les avec ton gestionnaire de paquets, puis relance l'installateur.")"
  fi
  if ask_yn "$(L "Install them now ($(pkg_install_cmd "${MISSING[*]}"))?" "Les installer maintenant ($(pkg_install_cmd "${MISSING[*]}")) ?")" y_no_sudo; then
    pkg_install "${MISSING[@]}"
  elif [ "$DRY_RUN" = 1 ]; then
    warn "[dry-run] Continuing although ${MISSING[*]} is missing." "[dry-run] On continue malgré l'absence de ${MISSING[*]}."
    return 0
  else
    die "$(L "Required: $(pkg_install_cmd "${MISSING[*]}")" "Requis : $(pkg_install_cmd "${MISSING[*]}")")"
  fi
  if [ "$DRY_RUN" != 1 ]; then
    find_missing
    [ ${#MISSING[@]} -eq 0 ] || die "$(L "Still missing: ${MISSING[*]}" "Il manque encore : ${MISSING[*]}")"
  fi
}

choose_mode() {
  step 2 "How BlinkerCode runs" "Façon de faire tourner BlinkerCode"
  local c
  if [ -n "$OPT_MODE" ]; then
    MODE=$OPT_MODE
  elif docker_ok; then
    menu c "$(L "Directly or in a container?" "Directement ou dans un conteneur ?")" \
      "$(L "Directly on the server (recommended)" "Directement sur le serveur (conseillé)")" "$(L "A service of your user (systemd)." "Un service de ton utilisateur (systemd).")" \
      "$(L "In a Docker container" "Dans un conteneur Docker")" "ghcr.io/mrddream/blinkercode"
    case $c in 2) MODE=docker ;; *) MODE=systemd ;; esac
  else
    MODE=systemd
  fi
  if [ "$MODE" = docker ] && ! docker_ok; then
    die "$(L "docker compose does not work for $USER." "docker compose ne fonctionne pas pour $USER.")"
  fi
  if [ "$MODE" = systemd ] && ! command -v systemctl >/dev/null 2>&1; then
    die "$(L "systemd is required for this mode." "systemd est requis pour ce mode.")"
  fi
  ok "$MODE" "$MODE"
}

choose_projects() {
  step 3 "Projects folder" "Dossier des projets"
  local def
  if [ -n "$OPT_PROJECTS" ]; then def=$OPT_PROJECTS
  elif [ -d "$HOME/projets" ]; then def="$HOME/projets"
  elif [ -d "$HOME/projects" ]; then def="$HOME/projects"
  elif [ "$UI_LANG" = fr ]; then def="$HOME/projets"
  else def="$HOME/projects"
  fi
  say "Each sub-folder of this folder is a project." "Chaque sous-dossier de ce dossier est un projet."
  ask PROJECTS "$(L "Projects folder" "Dossier des projets")" "$def"
  PROJECTS=$(expand_path "$PROJECTS")
  if [ "$MODE" = docker ]; then
    case $PROJECTS/ in "$HOME"/*) ;; *) die "$(L "In docker mode the projects folder must be inside $HOME (the only folder mounted)." "En mode docker, le dossier des projets doit être dans $HOME (seul dossier monté).")" ;; esac
  fi
  [ -d "$PROJECTS" ] || run mkdir -p "$PROJECTS"
}

choose_port() {
  step 4 "Port" "Port"
  while :; do
    ask PORT "$(L "Port of the web interface" "Port de l'interface web")" "${OPT_PORT:-8787}"
    if [[ $PORT =~ ^[0-9]+$ ]] && [ "$PORT" -ge 1 ] && [ "$PORT" -le 65535 ]; then break; fi
    [ "$YES" = 1 ] && die "Invalid port: $PORT"
    warn "Invalid port." "Port invalide."
  done
  if command -v ss >/dev/null 2>&1 && [ -n "$(ss -ltnH "sport = :$PORT" 2>/dev/null)" ]; then
    warn "Port $PORT is already in use (fine if it is a previous BlinkerCode)." \
         "Le port $PORT est déjà utilisé (normal si c'est un BlinkerCode précédent)."
  fi
}

choose_networks() {
  step 5 "Who can open BlinkerCode" "Qui peut ouvrir BlinkerCode"
  local def item ok_all
  if on_internet && [ "$YES" != 1 ]; then quick_networks; def=$NETWORKS
  elif on_internet && [ -z "$OPT_NETWORKS" ]; then def=$(vpn_networks); def=${def:-127.0.0.1/32}  # never the provider's public network
  else def=${OPT_NETWORKS:-$(detect_networks)}
  fi
  say "Only these addresses can open BlinkerCode. You can change them later in Settings › Security." \
      "Seules ces adresses peuvent ouvrir BlinkerCode. À changer ensuite dans Paramètres › Sécurité."
  [ -n "$LAN_IP" ] && say "Detected: $LAN_IP on $DEFAULT_IFACE." "Détecté : $LAN_IP sur $DEFAULT_IFACE."
  while :; do
    ask NETWORKS "$(L "Addresses or networks, separated by commas" "Adresses ou réseaux, séparés par des virgules")" "$def"
    NETWORKS=${NETWORKS// /}
    ok_all=1
    IFS=, read -r -a _items <<<"$NETWORKS"
    for item in "${_items[@]}"; do
      [[ $item =~ ^[0-9A-Fa-f:.]+(/[0-9]{1,3})?$ ]] || ok_all=0
    done
    [ -n "$NETWORKS" ] && [ "$ok_all" = 1 ] && break
    [ "$YES" = 1 ] && die "Invalid networks: $NETWORKS"
    warn "Invalid list, example: 192.168.1.0/24,100.64.0.0/10" "Liste invalide, exemple : 192.168.1.0/24,100.64.0.0/10"
  done
}

choose_password() {
  step 6 "Password" "Mot de passe"
  PASSWORD=""
  if [ "$MODE" = docker ]; then
    say "BlinkerCode generates a random initial password on first start; change it in Settings › Security." \
        "BlinkerCode génère un mot de passe initial aléatoire au premier lancement ; change-le dans Paramètres › Sécurité."
    return 0
  fi
  local ans p2
  menu ans "$(L "Password of BlinkerCode" "Mot de passe de BlinkerCode")" \
    "$(L "Generated (recommended)" "Créé automatiquement (conseillé)")" "$(L "Shown at the end; you choose yours in the browser." "Affiché à la fin ; tu choisis le tien dans le navigateur.")" \
    "$(L "Fixed, chosen now" "Fixe, choisi maintenant")" "$(L "Stored in $ENV_FILE; cannot be changed from the browser." "Gardé dans $ENV_FILE ; pas modifiable depuis le navigateur.")"
  [ "$ans" = 2 ] || return 0
  while :; do
    read -r -s -p "$(L "Password (12 characters or more): " "Mot de passe (12 caractères ou plus) : ")" PASSWORD <&3 || true
    printf '\n'
    read -r -s -p "$(L "Again: " "Encore : ")" p2 <&3 || true
    printf '\n'
    if [ "${#PASSWORD}" -lt 12 ]; then warn "Too short." "Trop court."
    elif [ "$PASSWORD" != "$p2" ]; then warn "The two entries differ." "Les deux saisies diffèrent."
    else break
    fi
  done
}

# --- Installation --------------------------------------------------------------------------------
env_quote() {
  local v=${1//\\/\\\\}
  v=${v//\"/\\\"}
  printf '"%s"' "$v"
}

choose_admin() {
  step 7 "Installations from the browser" "Installations depuis le navigateur"
  if [ "$OPT_ADMIN" = 0 ]; then return 0; fi
  if [ "$OPT_ADMIN" != 1 ]; then
    say "BlinkerCode can install Coolify, Dokploy and the Codex and Antigravity sandboxes when you ask for it in the browser. For that, one small program of a fixed list of actions gets administrator rights. Anyone signed in to BlinkerCode could then start these installations." \
        "BlinkerCode peut installer Coolify, Dokploy et les bacs à sable de Codex et d'Antigravity quand tu le demandes dans le navigateur. Pour cela, un petit programme, limité à une liste fixe d'actions, reçoit les droits d'administrateur. Toute personne connectée à BlinkerCode pourrait alors lancer ces installations."
    ask_yn "$(L "Allow it (sudo, once)?" "L'autoriser (sudo, une seule fois) ?")" y_no_sudo || return 0
  fi
  setup_admin || warn "Not done: you can allow it later in Settings." "Pas fait : tu pourras l'autoriser plus tard dans les Paramètres."
}

install_systemd() {
  printf '\n%s\n' "${B}$(L "Installing (systemd)" "Installation (systemd)")${R}"
  install_service
  offer_linger
  offer_command
}

install_service() {
  [ -n "${XDG_RUNTIME_DIR:-}" ] || [ ! -d "/run/user/$(id -u)" ] || export XDG_RUNTIME_DIR="/run/user/$(id -u)"
  if [ "$DRY_RUN" != 1 ] && ! systemctl --user show-environment >/dev/null 2>&1; then
    die "$(L "The systemd user manager is not reachable (log in over SSH as $USER, not with su)." \
             "Le gestionnaire systemd utilisateur est injoignable (connecte-toi en SSH en tant que $USER, pas avec su).")"
  fi
  run mkdir -p "$HOME/.config/$SVC"
  run chmod 700 "$HOME/.config/$SVC"
  backup "$ENV_FILE"
  local content
  local host=0.0.0.0 extra=""
  if [ "$HEADLESS" = 1 ]; then
    extra=$'\n'"BLINKERCODE_HEADLESS=1"
    [ "$VIA" != tunnel ] || host=127.0.0.1
  fi
  content="# BlinkerCode settings, written by install.sh on $(date '+%Y-%m-%d %H:%M').
# All options: $APP_DIR/deploy/blinkercode.env.example. Apply changes with: systemctl --user restart $SVC
BLINKERCODE_HOST=$host
BLINKERCODE_PORT=$PORT
BLINKERCODE_LANGUAGE=$UI_LANG
PROJECTS_ROOT=$PROJECTS
BLINKERCODE_ALLOWED_NETWORKS=$NETWORKS$extra"
  if [ -n "$PASSWORD" ]; then content+=$'\n'"BLINKERCODE_PASSWORD=$(env_quote "$PASSWORD")"; fi
  write_file "$ENV_FILE" 600 "$content"
  backup "$SERVICE_FILE"
  render_service
  link_command
  run systemctl --user daemon-reload
  run systemctl --user enable $SVC
  run systemctl --user restart $SVC
}

install_docker() {
  printf '\n%s\n' "${B}$(L "Installing (docker)" "Installation (docker)")${R}"
  if [ "$DRY_RUN" != 1 ] && systemctl --user is-active --quiet $SVC 2>/dev/null; then
    warn "The systemd service \"$SVC\" is running and would conflict with the container." \
         "Le service systemd « $SVC » tourne et entrerait en conflit avec le conteneur."
    if ask_yn "$(L "Stop and disable it?" "L'arrêter et le désactiver ?")" y; then
      run systemctl --user disable --now $SVC
    fi
  fi
  run bash "$APP_DIR/deploy/prepare-host.sh"
  local envf="$APP_DIR/deploy/.env" content
  backup "$envf"
  content="# BlinkerCode container settings, written by install.sh on $(date '+%Y-%m-%d %H:%M').
# All options: deploy/.env.example
BLINKERCODE_HOME=$HOME
HOST_USER=$USER
HOST_UID=$(id -u)
HOST_GID=$(id -g)
BLINKERCODE_PORT=$PORT
BLINKERCODE_LANG=$UI_LANG
BLINKERCODE_ALLOWED_NETWORKS=$NETWORKS
BLINKERCODE_PROJECTS_ROOT=$PROJECTS"
  if [ "$SVC" = helmshell ]; then content+=$'\n'"BLINKERCODE_CONFIG=.config/helmshell"; fi
  write_file "$envf" 600 "$content"
  run docker compose -f "$APP_DIR/deploy/docker-compose.yml" --env-file "$envf" pull
  run docker compose -f "$APP_DIR/deploy/docker-compose.yml" --env-file "$envf" up -d --remove-orphans
  offer_linger
}

wait_ready() {
  local i
  [ "$DRY_RUN" != 1 ] || return 0
  for i in $(seq 1 60); do
    if (exec 9<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; then return 0; fi
    sleep 1
  done
  return 1
}

# Without a web interface: the password is chosen here, then the PC is paired
headless_end() {
  local port=$1 cmd="$APP_DIR/bin/blinkercode" i
  if [ "$DRY_RUN" = 1 ]; then run "$cmd" password; run "$cmd" pair; return 0; fi
  if ! wait_ready "$port"; then
    printf '\n'; warn "BlinkerCode is installed but does not answer yet." "BlinkerCode est installé mais ne répond pas encore."
    printf '%s\n' "${DIM}$(L "Look at:" "Regarde :") journalctl --user -u $SVC -e${R}"; return 1
  fi
  for i in 1 2 3 4 5 6 7 8 9 10; do "$cmd" status >/dev/null 2>&1 && break; sleep 1; done
  printf '\n%s\n\n' "${B}${GRN}$(L "BlinkerCode is ready." "BlinkerCode est prêt.")${R}"
  if [ "$UPDATING" = 1 ]; then
    say "Your paired PCs keep working. To add one: blinkercode pair" "Tes PC reliés continuent de marcher. Pour en ajouter un : blinkercode pair"
  elif [ "$YES" = 1 ]; then
    say "Now run these two commands on the server: blinkercode password, then blinkercode pair." \
        "Lance maintenant ces deux commandes sur le serveur : blinkercode password, puis blinkercode pair."
  else
    say "Choose the password of BlinkerCode. Your PC will ask for it before sensitive changes." \
        "Choisis le mot de passe de BlinkerCode. Ton PC le demandera avant les changements sensibles."
    until "$cmd" password <&3; do [ -t 3 ] || break; say "Try again." "Recommence."; done
    printf '\n'
    "$cmd" pair <&3 || say "To pair your PC later: blinkercode pair" "Pour relier ton PC plus tard : blinkercode pair"
  fi
  printf '\n%s\n' "${DIM}$(L "On this server, 'blinkercode help' lists what you can do without your PC." "Sur ce serveur, « blinkercode help » liste ce que tu peux faire sans ton PC.")${R}"
  if ! command_ready; then
    printf '%s\n' "${DIM}$(L "If the command is not found, log in again, or use $cmd" "Si la commande est introuvable, reconnecte-toi, ou utilise $cmd")${R}"
  fi
}

final_message() {
  if [ "$HEADLESS" = 1 ] || { [ "$UPDATING" = 1 ] && without_web; }; then headless_end "$1"; return; fi
  local port=$1 mode=$2 host pwfile="" up=1 n=1
  host=${LAN_IP%/*}
  [ -n "$host" ] || host=$(hostname -I 2>/dev/null | awk '{print $1}')
  [ -n "$host" ] || host="$(L "<server address>" "<adresse du serveur>")"
  if [ "$DRY_RUN" != 1 ]; then
    wait_ready "$port" || up=0
    pwfile=$(initial_password_file || true)
  fi
  if [ $up = 1 ]; then printf '\n%s\n\n' "${B}${GRN}$(L "BlinkerCode is ready." "BlinkerCode est prêt.")${R}"
  else printf '\n'; warn "BlinkerCode is installed but does not answer yet." "BlinkerCode est installé mais ne répond pas encore."; fi
  if [ "$VIA" = tunnel ]; then
    printf '  %s. %s\n     %s\n' $((n++)) "$(L "On your computer, open a terminal and leave this command running:" "Sur ton ordinateur, ouvre un terminal et laisse tourner cette commande :")" "${B}ssh -N -L $port:localhost:$port $USER@$host${R}"
    host=localhost
  fi
  printf '  %s. %s %s\n' $((n++)) "$(L "Open this page:" "Ouvre cette page :")" "${B}${CYA}http://$host:$port${R}"
  if [ -n "$pwfile" ]; then
    printf '  %s. %s %s\n' $((n++)) "$(L "Password:" "Mot de passe :")" "${B}$(<"$pwfile")${R}"
    printf '\n'
    say "The rest happens there: your password, your AI, putting projects online." "La suite se passe là : ton mot de passe, ton IA, la mise en ligne de tes projets."
  elif [ "$UPDATING" = 1 ]; then
    say "Password: unchanged." "Mot de passe : inchangé."
  elif [ -n "${PASSWORD:-}" ]; then
    say "Password: the one you typed (stored in $ENV_FILE)." "Mot de passe : celui que tu as saisi (stocké dans $ENV_FILE)."
  else
    say "Password: the one you already use, or the one written in ~/.config/$SVC/ on first start." \
        "Mot de passe : celui que tu utilises déjà, ou celui écrit dans ~/.config/$SVC/ au premier lancement."
  fi
  if [ "$mode" = docker ]; then
    printf '%s\n' "${DIM}$(L "Logs:" "Journaux :") docker compose -f $APP_DIR/deploy/docker-compose.yml --env-file $APP_DIR/deploy/.env logs -f${R}"
  else
    printf '%s\n' "${DIM}$(L "If something goes wrong:" "En cas de souci :") journalctl --user -u $SVC -e${R}"
  fi
}

# --- Uninstall -----------------------------------------------------------------------------------
# Started as root: the questions and the user's files with that user's rights, then root's own part
uninstall_as_root() {
  local name u home users=() args=() c=1 tmp port rc=0
  while IFS=: read -r name _ u _ _ home _; do
    if [ "$u" -ge 1000 ] && [ "$u" -lt 60000 ] && { [ -d "$home/.config/blinkercode" ] || [ -d "$home/.config/helmshell" ] || [ -f "$home/blinkercode/server.py" ]; }; then
      users+=("$name"); args+=("$name" "$home")
    fi
  done </etc/passwd
  [ ${#users[@]} -gt 0 ] || die "$(L "BlinkerCode is not installed on this server." "BlinkerCode n'est pas installé sur ce serveur.")"
  if [ ${#users[@]} -gt 1 ]; then menu c "$(L "Whose BlinkerCode?" "Le BlinkerCode de quel utilisateur ?")" "${args[@]}"; fi
  name=${users[c - 1]}; home=${args[c * 2 - 1]}; u=$(id -u "$name")
  tmp=$(mktemp -d); chmod 755 "$tmp"
  if [ -f "${BASH_SOURCE[0]:-}" ]; then cp "${BASH_SOURCE[0]}" "$tmp/install.sh"
  else curl -fsSL "https://raw.githubusercontent.com/MrDDream/BlinkerCode/main/install.sh" -o "$tmp/install.sh"; fi
  chmod 644 "$tmp/install.sh"
  port=$(user_port "$name" "$home")
  cd /
  runuser -u "$name" -- env HOME="$home" USER="$name" LOGNAME="$name" XDG_RUNTIME_DIR="/run/user/$u" BLINKERCODE_ROOT=1 \
    bash "$tmp/install.sh" ${ORIG_ARGS[@]+"${ORIG_ARGS[@]}"} <&3 || rc=$?
  rm -rf "$tmp"
  case $rc in 77) clean_system "$u" "$home" 0 "$port" ;; 78) clean_system "$u" "$home" 1 "$port" ;; *) exit "$rc" ;; esac
  exit 0
}

# Why the program's folder must stay: empty when it only holds what was downloaded
folder_kept() {
  local d=$1
  if [ ! -d "$d/.git" ]; then L "it is not a plain download" "ce n'est pas un simple téléchargement"; return; fi
  if [ -n "$(git -C "$d" status --porcelain --ignored 2>&1 | grep -vE '^!! (.*/)?(__pycache__/|deploy/\.env(\.bak)?)$')" ] \
    || [ -n "$(git -C "$d" stash list 2>&1)" ] || [ -n "$(git -C "$d" log -1 --oneline --branches --not --remotes --tags 2>&1)" ]; then
    L "it contains changes of yours" "il contient des modifications à toi"
  fi
}

stop_all() {  # stop_all MODE DIR
  local n own="" unit
  if [ "$1" = docker ]; then
    run docker compose -f "$2/deploy/docker-compose.yml" --env-file "$2/deploy/.env" --profile mobile down --remove-orphans
  fi
  for unit in $SVC $SVC-gateway $SVC-tmux; do
    if [ -f "$HOME/.config/systemd/user/$unit.service" ]; then run systemctl --user disable --now "$unit"; fi
  done
  [ "$1" = systemd ] || return 0
  # Conversations, terminals and sites opened by BlinkerCode; other tmux sessions stay, and so does the one this runs in
  [ -z "${TMUX:-}" ] || own=$(tmux display-message -p '#S' 2>/dev/null || true)
  tmux list-sessions -F '#{session_name}' 2>/dev/null | grep -E '^((claude|codex|agy|tache|blinkercode|helmshell)-|_(apercu|installation)$|_connexion-)' | while read -r n; do
    [ "$n" = "$own" ] || run tmux kill-session -t "=$n" </dev/null || true
  done || true
  return 0
}

remove_files() {  # remove_files KEEP_SETTINGS DIR (empty: the folder stays)
  local agy="$HOME/.local/bin/agy" f="$HOME/.gemini" link="$HOME/.local/bin/blinkercode"
  # Antigravity keeps the delegation tool in its own settings, the other agents do not
  if [ -x "$agy" ] && grep -qs '"blinkercode"' "$f/antigravity-cli/mcp_config.json" "$f/config/mcp_config.json"; then
    run timeout 20 "$agy" mcp remove blinkercode </dev/null || true
  fi
  if [ -L "$link" ]; then run rm -f "$link"; fi
  run rm -f "$HOME/.config/systemd/user/$SVC.service"{,.bak} "$HOME/.config/systemd/user/$SVC-gateway.service" "$HOME/.config/systemd/user/$SVC-tmux.service"
  run systemctl --user daemon-reload || true
  [ "$1" = 1 ] || run rm -rf "$HOME/.config/$SVC"
  [ -z "$2" ] || run rm -rf "$2"
}

uninstall() {
  local conf="$HOME/.config/$SVC" dir="" mode port c keep=0 stays="" gate="" sys=0 parts="" word="" n
  [ -n "${XDG_RUNTIME_DIR:-}" ] || [ ! -d "/run/user/$(id -u)" ] || export XDG_RUNTIME_DIR="/run/user/$(id -u)"
  cd /
  if [ -f "$SERVICE_FILE" ]; then
    mode=systemd; dir=$(sed -n 's/^WorkingDirectory=//p' "$SERVICE_FILE" | head -n1); dir=${dir/#%h/$HOME}
  else
    dir=${APP_DIR:-$HOME/blinkercode}
    if [ -f "$dir/deploy/.env" ]; then mode=docker
    elif [ -f "$HOME/.config/systemd/user/$SVC-tmux.service" ]; then mode=managed; dir=""
    else mode=systemd; fi
  fi
  [ -f "$dir/server.py" ] || dir=""
  if [ ! -f "$SERVICE_FILE" ] && [ ! -d "$conf" ] && [ "$mode" != docker ]; then
    die "$(L "BlinkerCode is not installed for the user $USER." "BlinkerCode n'est pas installé pour l'utilisateur $USER.")"
  fi
  if [ "$mode" = managed ] && curl -s -m 3 -o /dev/null --unix-socket "$conf/ctl.sock" http://x/ 2>/dev/null; then
    die "$(L "BlinkerCode runs in a container managed by Coolify or Dokploy: delete it there first, then run this command again." \
             "BlinkerCode tourne dans un conteneur géré par Coolify ou Dokploy : supprime-le d'abord là-bas, puis relance cette commande.")"
  fi
  if [ "$mode" != systemd ] && [ "${TMUX:-}" != "${TMUX#"$conf"/}" ]; then
    die "$(L "This terminal belongs to BlinkerCode and would close in the middle. Run the command from another terminal." \
             "Ce terminal appartient à BlinkerCode et se fermerait en plein milieu. Lance la commande depuis un autre terminal.")"
  fi
  port=$(existing_port "$mode")
  [ -z "$dir" ] || stays=$(folder_kept "$dir")
  if [ -f "$conf/config.json" ] && python_ok; then
    gate=$("$PYTHON" -c 'import json, sys; print((json.load(open(sys.argv[1])).get("mobile_gateway") or {}).get("kind") or "")' "$conf/config.json" 2>/dev/null || true)
  fi
  detect_firewall
  part() { sys=1; parts+="${parts:+, }$(L "$1" "$2")"; }
  if grep -qsF "$COMMAND_MARK: runs the command of $USER," "$COMMAND"; then part "the 'blinkercode' command" "la commande « blinkercode »"; fi
  if [ -e "$ADMIN" ] || [ -e /var/lib/blinkercode-admin ]; then part "the permission to install programs" "l'autorisation d'installer des programmes"; fi
  if grep -qsF "$HOME/" /etc/apparmor.d/blinkercode-antigravity; then part "the fix for Antigravity's sandbox" "la correction du bac à sable d'Antigravity"; fi
  if [ -n "$FIREWALL" ]; then part "the opening of port $port in the $FIREWALL firewall" "l'ouverture du port $port dans le pare-feu $FIREWALL"; fi

  printf '\n%s\n' "${B}$(L "Uninstall BlinkerCode" "Désinstaller BlinkerCode")${R}"
  menu c "$(L "What should be removed?" "Que faut-il supprimer ?")" \
    "$(L "Everything" "Tout")" "$(L "The program and all its settings." "Le programme et tous ses réglages.")" \
    "$(L "The program only" "Le programme seulement")" "$(L "Settings stay here for a later installation." "Les réglages restent ici pour une prochaine installation.")"
  [ "$c" = 1 ] || keep=1

  item() { printf '  %s %s\n' "$1" "$(L "$2" "$3")"; }
  printf '\n%s\n' "${B}${RED}$(L "This will be deleted:" "Voici ce qui sera supprimé :")${R}"
  if [ -n "$dir" ] && [ -z "$stays" ]; then item - "the program: $dir" "le programme : $dir"; fi
  item - "its services: BlinkerCode no longer runs or starts with the server" "ses services : BlinkerCode ne tourne plus et ne démarre plus avec le serveur"
  item - "AI conversations, terminals and test sites open right now: they are closed, work in progress stops" \
         "les conversations d'IA, terminaux et sites d'essai ouverts en ce moment : ils sont fermés, le travail en cours s'arrête"
  if [ $keep = 0 ]; then
    item - "the settings ($conf): password, paired PCs and phones, access to Coolify, Dokploy and Git, notifications" \
           "les réglages ($conf) : mot de passe, PC et téléphones reliés, accès à Coolify, Dokploy et Git, notifications"
    item - "scheduled tasks, history of background tasks and comparisons, usage statistics" \
           "les tâches planifiées, l'historique des tâches de fond et des comparaisons, les statistiques d'utilisation"
    n=$(find "$conf/sauvegardes" -name '*.sauvegarde' 2>/dev/null | wc -l || true)
    [ "$n" = 0 ] || item - "the automatic backups of these settings kept on this server ($n)" "les sauvegardes automatiques de ces réglages gardées sur ce serveur ($n)"
  fi
  if [ $sys = 1 ]; then
    item - "with administrator rights: $parts" "avec les droits d'administrateur : $parts"
  fi
  printf '\n%s\n' "${B}${GRN}$(L "This stays:" "Voici ce qui reste :")${R}"
  item + "your projects, with their files and Git history" "tes projets, avec leurs fichiers et leur historique Git"
  item + "Claude Code, Codex and Antigravity, with their accounts and conversations" "Claude Code, Codex et Antigravity, avec leurs comptes et leurs conversations"
  item + "Coolify, Dokploy and the sites they put online" "Coolify, Dokploy et les sites qu'ils ont mis en ligne"
  [ $keep = 0 ] || item + "BlinkerCode's settings: $conf" "les réglages de BlinkerCode : $conf"
  [ -z "$stays" ] || item + "the folder $dir: $stays" "le dossier $dir : $stays"
  case $gate in coolify|dokploy)
    item + "the mobile gateway in ${gate^} (service blinkercode-mobile): delete it there" "la passerelle mobile dans ${gate^} (service blinkercode-mobile) : supprime-la là-bas" ;;
  esac
  if [ -n "${TMUX:-}" ]; then
    printf '\n'; warn "If you are in BlinkerCode's own terminal, the page stops answering along the way: that is expected." \
                      "Si tu es dans le terminal de BlinkerCode, la page cessera de répondre en cours de route : c'est normal."
  fi

  if [ "$DRY_RUN" != 1 ]; then
    printf '\n'
    ask_yn "$(L "1 of 2. Uninstall BlinkerCode?" "1 sur 2. Désinstaller BlinkerCode ?")" n || { say "Nothing was changed." "Rien n'a été changé."; exit 0; }
    printf '\n'
    if [ $keep = 1 ]; then say "Last check. Work in progress will stop." "Dernière vérification. Le travail en cours va s'arrêter."
    else say "Last check. The settings cannot be recovered afterwards." "Dernière vérification. Les réglages ne pourront pas être récupérés ensuite."; fi
    read -r -p "$(L "2 of 2. Type 'uninstall' to confirm: " "2 sur 2. Tape « uninstall » pour confirmer : ")" word <&3 || true
    [ "$word" = uninstall ] || { say "Nothing was changed." "Rien n'a été changé."; exit 0; }
    printf '\n'
    if [ $sys = 1 ] && [ "${BLINKERCODE_ROOT:-0}" != 1 ] && ! sudo -n true 2>/dev/null; then
      say "Your password on this server (nothing shows while you type):" "Ton mot de passe sur ce serveur (rien ne s'affiche pendant la frappe) :"
      if ! can_sudo || ! sudo -v <&3; then
        warn "Without administrator rights, these parts would stay. As root, 'blinkercode uninstall' removes everything." \
             "Sans les droits d'administrateur, ces éléments resteraient. En root, « blinkercode uninstall » retire tout."
        ask_yn "$(L "Continue without them?" "Continuer sans les retirer ?")" n || { say "Nothing was changed." "Rien n'a été changé."; exit 0; }
        sys=2
      fi
    fi
  fi

  task "$(L "Stop BlinkerCode" "Arrêter BlinkerCode")" stop_all "$mode" "$dir" || stop_task "BlinkerCode could not be stopped: nothing was deleted." "BlinkerCode n'a pas pu être arrêté : rien n'a été supprimé."
  if [ $sys = 1 ] && [ "${BLINKERCODE_ROOT:-0}" != 1 ]; then
    if [ "$DRY_RUN" = 1 ]; then run sudo clean_system
    else
      task "$(L "Remove the administrator parts" "Retirer les éléments d'administrateur")" sudo bash -c "$(declare -f clean_system); clean_system \"\$@\"" clean "$(id -u)" "$HOME" $keep "$port" || true
    fi
  fi
  [ -z "$stays" ] || dir=""
  task "$(L "Delete its files" "Supprimer ses fichiers")" remove_files $keep "$dir" || stop_task "Some files could not be deleted." "Certains fichiers n'ont pas pu être supprimés."
  [ "$DRY_RUN" = 1 ] && exit 0
  rm -f "${TMPDIR:-/tmp}"/blinkercode-install-*.log 2>/dev/null || true
  printf '\n%s\n' "${B}${GRN}$(L "BlinkerCode is uninstalled." "BlinkerCode est désinstallé.")${R}"
  [ $keep = 0 ] || say "Its settings are waiting in $conf." "Ses réglages attendent dans $conf."
  say "To install it again:" "Pour le réinstaller :"
  printf '  curl -fsSL https://raw.githubusercontent.com/MrDDream/BlinkerCode/main/install.sh | bash\n'
  [ "${BLINKERCODE_ROOT:-0}" != 1 ] || exit $((77 + keep))  # root takes over for its own part
  exit 0
}

# --- Main ----------------------------------------------------------------------------------------
main() {
  parse_args "$@"
  UI_LANG=${OPT_LANG:-en}  # always English unless asked: the language of the system is not used
  if [ "$REMOVE_ADMIN" = 1 ]; then
    if [ -x "$ADMIN" ]; then run $SUDO "$ADMIN" remove; fi
    ok "BlinkerCode has no administrator permission any more." "BlinkerCode n'a plus d'autorisation d'administrateur."
    exit 0
  fi
  setup_tty
  [ "$DRY_RUN" = 1 ] && printf '%s\n' "${YEL}Dry run: nothing will be changed.${R}"
  find_checkout || true
  case $APP_DIR in
    *[[:space:]%]*) die "The BlinkerCode folder path must not contain spaces or %: $APP_DIR" ;;
  esac
  if [ "$UNINSTALL" = 1 ]; then
    if [ "$(id -u)" = 0 ]; then uninstall_as_root; fi
    uninstall
  fi
  [ "$AGREED" = 1 ] || banner "$(cat "$APP_DIR/VERSION" 2>/dev/null || true)"
  if [ "$(id -u)" = 0 ]; then as_normal_user; fi
  detect_lan
  if [ -n "$APP_DIR" ] && [ "$AGREED" != 1 ]; then
    if [ "$OPT_ADMIN" = 1 ] && { [ -f "$SERVICE_FILE" ] || [ -f "$APP_DIR/deploy/.env" ]; }; then
      setup_admin
      ok "BlinkerCode can now install Coolify, Dokploy and the Codex and Antigravity sandboxes from the browser." "BlinkerCode peut maintenant installer Coolify, Dokploy et les bacs à sable de Codex et d'Antigravity depuis le navigateur."
      exit 0
    fi
    check_existing
  fi
  choose_how
  if [ -z "$APP_DIR" ]; then bootstrap; fi
  if [ "$QUICK" = 1 ]; then quick_install; exit 0; fi
  check_prereqs
  choose_mode
  choose_projects
  choose_port
  choose_networks
  choose_password
  if [ "$MODE" = docker ]; then install_docker; else install_systemd; fi
  choose_admin
  final_message "$PORT" "$MODE"
}

main "$@"
