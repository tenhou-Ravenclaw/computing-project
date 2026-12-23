#!/bin/sh
# Stage1（ログが1つか？）の Rasa（log-rasa）の学習・起動・停止。kit の rasa-nlu/train.sh と同じ image・同じ方法で行う。
# usage: sh log-rasa.sh train | start | stop | check
#   kit の場所が違うときは  RWCP2_KIT=<kit のフォルダ> sh log-rasa.sh start
# start は kit の sh start.sh の後に実行する（start.sh を実行し直すと許可の設定が元に戻るので、その後にもう一度 start する）。
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
IMAGE="${RWCP2_RASA_IMAGE:-rwcp2/rasa-ja:3.6.21-arm64-candidate}"
PORT="${LOG_RASA_PORT:-5006}"
URL="http://localhost:$PORT"

find_kit() {
  for d in "${RWCP2_KIT:-}" "$HOME/rwcp2/rwcp2-dify/rwcp2-dify-1.17.1-arm64" "$HOME/Documents/rwcp2-dify/rwcp2-dify-1.17.1-arm64"; do
    [ -n "$d" ] && [ -f "$d/dify/.env" ] && { echo "$d"; return 0; }
  done
  echo "kit のフォルダが見つかりません。RWCP2_KIT=<kit のフォルダ> を付けて実行してください。" >&2
  return 1
}

# kit の compose に compose.log-rasa.yaml を重ねる
dc() {
  KIT="$(find_kit)" || exit 1
  cf="$(sed -n 's/^COMPOSE_FILE=//p' "$KIT/dify/.env" | tail -1)"
  (cd "$KIT/dify" && COMPOSE_FILE="$cf:$HERE/compose.log-rasa.yaml" LOG_RASA_DIR="$HERE" LOG_RASA_PORT="$PORT" docker compose "$@")
}

train() {
  echo "== 学習しています（data/nlu.yml）"
  mkdir -p "$HERE/models"
  if ! docker run --rm -v "$HERE":/app -w /app "$IMAGE" train nlu --nlu data/nlu.yml --out models > "$HERE/train.log" 2>&1; then
    echo "学習に失敗しました（全体は train.log）。" >&2; tail -15 "$HERE/train.log" >&2; exit 1
  fi
  echo "学習しました: models/$(basename "$(ls -t "$HERE/models/"*.tar.gz | head -1)")"
}

wait_ready() {
  i=0
  until curl -s -m 2 "$URL/status" 2>/dev/null | grep -q '"model_file"'; do
    i=$((i + 1)); [ "$i" -le 90 ] || { echo "Rasa が起動しません。docker logs で log-rasa を確かめてください。" >&2; exit 1; }
    sleep 1
  done
}

case "${1:-}" in
  train|start|stop)
    docker info >/dev/null 2>&1 || { echo "Docker に接続できません。OrbStack を起動してから再実行してください（open -a OrbStack）。" >&2; exit 1; } ;;
esac

case "${1:-}" in
  train)
    train
    if [ -n "$(dc ps -q --status running log-rasa)" ]; then dc restart log-rasa; wait_ready; echo "読み込みました"; fi ;;
  start)
    ls "$HERE/models/"*.tar.gz >/dev/null 2>&1 || train
    dc up -d --pull never --no-deps log-rasa ssrf_proxy
    wait_ready
    echo "起動しました: Dify からは http://log-rasa:5005/model/parse 、ターミナルからは $URL" ;;
  stop)
    dc rm -sf log-rasa ;;
  check)
    python3 "$HERE/check_rules.py" --url "$URL/model/parse" "$HERE"/tests/*.txt ;;
  *)
    echo "usage: sh log-rasa.sh train | start | stop | check" >&2; exit 1 ;;
esac
