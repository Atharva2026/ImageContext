#!/usr/bin/env bash
# Select part of the screen (or pass a file), analyse it with ImageContext, and open the result.
#
#   imagecontext-capture.sh                 # drag to select an area (macOS screencapture)
#   imagecontext-capture.sh --window        # click a window instead
#   imagecontext-capture.sh --file shot.png # analyse an existing image
#   imagecontext-capture.sh --mode diagram  # auto | ui | diagram | document | chart | general
#
# Settings come from the environment or ~/.config/imagecontext/config (KEY=value lines):
#   IMAGECONTEXT_API_URL   default http://localhost:8000
#   IMAGECONTEXT_APP_URL   default http://localhost:5173
#   IMAGECONTEXT_TOKEN     an ick_… token from Settings → API tokens (needed once sign-in is on)
set -euo pipefail

CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}/imagecontext/config"
if [[ -f "$CONFIG" ]]; then
  # Only KEY=value lines for our own keys; the file is never executed.
  while IFS='=' read -r key value; do
    case "$key" in
      IMAGECONTEXT_API_URL|IMAGECONTEXT_APP_URL|IMAGECONTEXT_TOKEN) [[ -z "${!key:-}" ]] && export "$key=$value" ;;
    esac
  done < <(grep -E '^IMAGECONTEXT_[A-Z_]+=' "$CONFIG")
fi
API="${IMAGECONTEXT_API_URL:-http://localhost:8000}"; API="${API%/}"
APP="${IMAGECONTEXT_APP_URL:-http://localhost:5173}"; APP="${APP%/}"
TOKEN="${IMAGECONTEXT_TOKEN:-}"
MODE="auto"; FILE=""; HOW="-i"; OPEN=1

while [[ $# -gt 0 ]]; do
  case "$1" in
    --file) FILE="$2"; shift 2 ;;
    --mode) MODE="$2"; shift 2 ;;
    --window) HOW="-iW"; shift ;;
    --no-open) OPEN=0; shift ;;
    -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
done
case "$MODE" in auto|ui|diagram|document|chart|general) ;; *) echo "Unknown mode: $MODE" >&2; exit 2 ;; esac

notify() { command -v osascript >/dev/null && osascript -e "display notification \"$1\" with title \"ImageContext\"" >/dev/null 2>&1 || true; }
fail() { echo "imagecontext: $1" >&2; notify "$1"; exit 1; }

TMP=""
if [[ -z "$FILE" ]]; then
  command -v screencapture >/dev/null || fail "screencapture not found; pass --file on this system."
  TMP="$(mktemp -t imagecontext).png"
  trap 'rm -f "$TMP"' EXIT
  screencapture "$HOW" -x "$TMP"
  [[ -s "$TMP" ]] || exit 0   # selection cancelled with Esc
  FILE="$TMP"
fi
[[ -f "$FILE" ]] || fail "No such file: $FILE"

AUTH=()
[[ -n "$TOKEN" ]] && AUTH=(-H "Authorization: Bearer $TOKEN")

json_field() { python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get(sys.argv[1]) or (d.get("error") or {}).get("message",""))' "$1"; }

upload="$(curl -sS "${AUTH[@]}" -F "file=@${FILE};filename=screen-$(date +%Y%m%d-%H%M%S).png" "$API/api/v1/images")" \
  || fail "Could not reach $API."
image_id="$(printf '%s' "$upload" | json_field id)"
[[ "$image_id" =~ ^[0-9a-f-]{36}$ ]] || fail "Upload failed: $image_id"

run="$(curl -sS "${AUTH[@]}" -H 'Content-Type: application/json' \
  -d "{\"image_id\":\"$image_id\",\"mode\":\"$MODE\"}" "$API/api/v1/analyses")" || fail "Could not reach $API."
analysis_id="$(printf '%s' "$run" | json_field analysis_id)"
[[ "$analysis_id" =~ ^[0-9a-f-]{36}$ ]] || fail "Could not start the analysis: $analysis_id"

url="$APP/analyses/$analysis_id"
echo "$url"
if [[ $OPEN -eq 1 ]]; then
  if command -v open >/dev/null; then open "$url"; elif command -v xdg-open >/dev/null; then xdg-open "$url"; fi
fi
