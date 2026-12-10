#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
n=${1:-10}
case "$n" in 10|50|100) ;; *) echo 'Use 10, 50 ou 100.'; exit 1;; esac
mkdir -p resultados
arquivo="resultados/escalabilidade-$n.jsonl"
if [ -e "$arquivo" ]; then echo "Renomeie $arquivo antes de repetir."; exit 1; fi
trap 'docker compose up -d --no-deps --scale pagamentos=1 pagamentos' EXIT
for w in 1 2 3; do
    docker compose up -d --no-deps --scale pagamentos="$w" pagamentos
    sleep 12
    resultado=$(docker compose exec -T web python manage.py benchmark --quantidade "$n" --workers "$w")
    printf '%s\n' "$resultado" | tee -a "$arquivo"
    sleep 8
done
