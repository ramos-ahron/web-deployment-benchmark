#!/usr/bin/env bash
# Run ON THE WEB VM while no load test is running. It stops the site repeatedly.
# usage: bash startup_time.sh [trials]      (default 10; output: ./startup_time_<UTC>.csv)
# Times from the start command until WordPress serves its home page with status 200.
# Each trial starts native, docker and multi in turn, so all three see the same conditions.
# Whatever was running beforehand is started again on exit.
set -u
trials=${1:-10}
host=${SITE_HOST:-10.1.6.151}      # Host header the load balancer sends
single=seng533-wordpress
replicas="seng533-wordpress1 seng533-wordpress2"
limit=${LIMIT_S:-120}

die() { echo "STOP: $*" >&2; exit 1; }
[[ $trials =~ ^[1-9][0-9]*$ ]] || die "trials must be a positive number"
for c in $single $replicas; do
  docker inspect "$c" >/dev/null 2>&1 || die "container $c does not exist (docker must work without sudo)"
done
sudo -n true 2>/dev/null || die "needs sudo without a password for systemctl"

running() { [ "$(docker inspect -f '{{.State.Running}}' "$1")" = true ]; }
was_apache=no; sudo systemctl is-active --quiet apache2 && was_apache=yes
was_up=""; for c in $single $replicas; do running "$c" && was_up="$was_up $c"; done

stop_all() {
  sudo systemctl stop apache2 || die "could not stop apache2"
  docker stop $single $replicas >/dev/null || die "could not stop the containers"
}
restore() {
  echo "restoring: apache=$was_apache containers=${was_up:- none}"
  sudo systemctl stop apache2
  docker stop $single $replicas >/dev/null
  [ $was_apache = yes ] && sudo systemctl start apache2
  [ -n "$was_up" ] && docker start $was_up >/dev/null
}
trap restore EXIT
trap 'exit 130' INT TERM

serves() {
  local page
  page=$(curl -sf -m 10 -H "Host: $host" -w '\n%{http_code}' "http://127.0.0.1:$1/") || return 1
  [ "${page##*$'\n'}" = 200 ] && grep -qE '<body[^>]*class="[^"]*home' <<<"$page"
}

# measure <deployment> <ports> <start command...>
measure() {
  local dep=$1 ports=$2 t0 now port secs; shift 2
  stop_all
  for port in $ports; do serves "$port" && die "port $port still serves after stopping everything"; done
  sleep 3
  t0=$(date +%s.%N)
  "$@" >/dev/null || die "$dep: start command failed"
  for port in $ports; do
    until serves "$port"; do
      now=$(date +%s.%N)
      awk -v a="$t0" -v b="$now" -v l="$limit" 'BEGIN{exit !(b-a > l)}' && die "$dep: port $port not serving after ${limit}s"
      sleep 0.05
    done
  done
  now=$(date +%s.%N)
  secs=$(awk -v a="$t0" -v b="$now" 'BEGIN{printf "%.3f", b-a}')
  echo "$trial,$dep,$secs,$(date -u +%FT%TZ)" | tee -a "$out"
}

out=startup_time_$(date -u +%Y%m%dT%H%M%SZ).csv
echo "trial,deployment,seconds,utc" | tee "$out"
for trial in $(seq "$trials"); do
  measure native "80" sudo systemctl start apache2
  measure docker "80" docker start $single
  measure multi "8081 8082" docker start $replicas
done
echo "saved $out"
