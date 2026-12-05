#!/usr/bin/env bash
# Install this repo's systemd units (every *.service / *.timer next to this script).
# Fills in @ECOWHEN_BASE_PATH@ (from ~/.config/ecowhen/env), @HOME@ and @USER@, copies the
# units to /etc/systemd/system, enables every timer and every service without a timer
# (templates like x@.service are only installed), and restarts those services.
#
#   deploy/install.sh        install (run as the service user, asks for sudo)
#   deploy/install.sh -n     only print the rendered units
#
# Same file in every ecowhen repo: change it in all of them.
set -euo pipefail

ENV_FILE="$HOME/.config/ecowhen/env"
DEPLOY_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_DIR="$(dirname "$DEPLOY_DIR")"
SERVICE_USER="$(id -un)"

[ "$(id -u)" -ne 0 ] || { echo "run as the service user, not as root" >&2; exit 1; }
[ -f "$ENV_FILE" ] || { echo "$ENV_FILE missing (template: ecowhen_forecast/deploy/env.example)" >&2; exit 1; }
# read only this one line: the env file also holds secrets, never source it
BASE="$(sed -n 's/^ECOWHEN_BASE_PATH=//p' "$ENV_FILE" | tail -1)"
[ -n "$BASE" ] || { echo "ECOWHEN_BASE_PATH not set in $ENV_FILE" >&2; exit 1; }
# the units point to $BASE/<repo>: installing from another checkout would run the wrong code
[ "$REPO_DIR" = "$BASE/$(basename "$REPO_DIR")" ] \
    || { echo "this repo is at $REPO_DIR, not under ECOWHEN_BASE_PATH=$BASE" >&2; exit 1; }

render() {
    sed -e "s|@ECOWHEN_BASE_PATH@|$BASE|g" -e "s|@HOME@|$HOME|g" -e "s|@USER@|$SERVICE_USER|g" "$1"
}

shopt -s nullglob
units=("$DEPLOY_DIR"/*.service "$DEPLOY_DIR"/*.timer)
[ ${#units[@]} -gt 0 ] || { echo "no units in $DEPLOY_DIR" >&2; exit 1; }

if [ "${1:-}" = "-n" ]; then
    for u in "${units[@]}"; do echo "### $(basename "$u")"; render "$u"; done
    exit 0
fi

timers=(); services=()
for u in "${units[@]}"; do
    name="$(basename "$u")"
    if render "$u" | grep -q '@[A-Z_]*@'; then echo "unknown placeholder in $name" >&2; exit 1; fi
    render "$u" | sudo tee "/etc/systemd/system/$name" > /dev/null
    echo "installed $name"
    case "$name" in
        *.timer) timers+=("$name") ;;
        *@.service) ;;
        *.service) [ -e "${u%.service}.timer" ] || services+=("$name") ;;
    esac
done

sudo systemctl daemon-reload
for t in "${timers[@]}"; do sudo systemctl enable --now "$t"; done
for s in "${services[@]}"; do sudo systemctl enable "$s"; sudo systemctl restart "$s"; done
systemctl --no-pager list-units "${timers[@]}" "${services[@]}"
