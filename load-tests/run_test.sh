#!/usr/bin/env bash
# usage: BASE_URL=http://<target> load-tests/run_test.sh smoke
#        BASE_URL=http://<target> [NOTES="..."] load-tests/run_test.sh <deployment> <resource_size> <users> <rep>
# smoke: 1 user, 30 s, no warm-up, read-only. Saved in load-tests/smoke-output/, never in results/.
set -u
usage() { sed -n '2,4p' "$0"; exit 1; }
cd "$(dirname "$0")/.." || exit 1
: "${BASE_URL:?set BASE_URL, e.g. http://10.1.3.45}"

if [ $# -eq 1 ] && [ "$1" = smoke ]; then
  dep=smoke size=na users=1 rep=1
  id=smoke-$(date -u +%Y%m%dT%H%M%SZ)
  root=load-tests/smoke-output
  WARMUP=0s DURATION=30s WRITES=0
elif [ $# -eq 4 ]; then
  dep=$1 size=$2 users=$3 rep=$4
  [[ $dep =~ ^[a-z0-9-]+$ && $size =~ ^[a-z0-9-]+$ && $users =~ ^[1-9][0-9]*$ && $rep =~ ^[1-9][0-9]*$ ]] || usage
  id=${dep}_${size}_${users}users_rep${rep}
  root=results
  WARMUP=${WARMUP:-2m} DURATION=${DURATION:-5m} WRITES=${WRITES:-0}
else
  usage
fi
export BASE_URL WARMUP DURATION WRITES
export VUS=$users
export POST_IDS=${POST_IDS:-$(tr -d ' \r\n' < load-tests/post_ids.txt)}

out=$root/$id
[ -e "$out" ] && { echo "$out already exists, not overwriting"; exit 1; }
k6_version=$(k6 version) || { echo "k6 not found"; exit 1; }
mkdir -p "$out"
commit=$(git rev-parse --short HEAD)
[ -z "$(git status --porcelain -- load-tests)" ] || commit=$commit-dirty
echo "run_id=$id  target=$BASE_URL  users=$users  warmup=$WARMUP  duration=$DURATION"
start=$(date -u +%FT%TZ)
k6 run --summary-export="$out/summary.json" --out json="$out/raw.json.gz" \
  load-tests/wordpress_browse.js 2>&1 | tee "$out/k6.log"
code=${PIPESTATUS[0]}
end=$(date -u +%FT%TZ)

# one timestamp per measured request
times=$(gzip -dc "$out/raw.json.gz" 2>/dev/null | grep '"metric":"http_reqs"' | grep '"phase":"measure"' |
  grep -o '"time":"[^"]*"' | cut -d'"' -f4 | sort)
requests=$(printf '%s' "$times" | grep -c .)
# a run that measured nothing is a failed run, whatever k6 returned
[ "$code" -eq 0 ] && [ "$requests" -eq 0 ] && code=1

cat > "$out/metadata.txt" <<META
run_id=$id
deployment=$dep
resource_size=$size
users=$users
repetition=$rep
workload=$([ "$WRITES" = 1 ] && echo read-write-90-10-v2 || echo read-only-v2)
warmup=$WARMUP
duration=$DURATION
think_time=1-3s
start_utc=$start
end_utc=$end
measure_first_sample=$(printf '%s\n' "$times" | head -n 1)
measure_last_sample=$(printf '%s\n' "$times" | tail -n 1)
measure_requests=$requests
git_commit=$commit
script_sha256=$(sha256sum load-tests/wordpress_browse.js | cut -d' ' -f1)
k6_version=$k6_version
load_host=$(hostname)
base_url=$BASE_URL
post_ids=$POST_IDS
k6_exit_code=$code
notes=${NOTES:-}
META
echo "saved $out (k6 exit $code, $requests measured requests)"
exit "$code"
