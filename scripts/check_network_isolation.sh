#!/usr/bin/env sh
# Prove that Postgres is reachable only from its private network and that the API
# is unreachable from the network an external proxy joins. Requires a running
# stack: pass the same -f/-p options used to start it.
set -eu

fail() { echo "FAIL: $1" >&2; exit 1; }
compose() { docker compose "$@"; }

db=$(compose "$@" ps -q db)
api=$(compose "$@" ps -q api)
[ -n "$db" ] && [ -n "$api" ] || fail "the stack is not running"
project=$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project"}}' "$db")
address() {
  docker inspect -f "{{(index .NetworkSettings.Networks \"${project}_$2\").IPAddress}}" "$1"
}
# A container has one address per network, so a stray attachment adds another.
addresses() {
  docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}' "$1"
}
db_ip=$(address "$db" data)
api_ip=$(address "$api" gateway)
db_ips=$(addresses "$db")
api_ips=$(addresses "$api")

# Each result is saved before it's used, so a command that fails stops the check.
for service in db api migrate; do
  containers=$(compose "$@" ps -aq "$service")
  for container in $containers; do
    ports=$(docker port "$container")
    [ -z "$ports" ] || fail "$service publishes a host port"
  done
done

# A blocked probe takes 4 seconds, so they all run at the same time. Each exits with 0 if
# it connected and 10 if it was refused or timed out. Any other code means it couldn't
# run, which says nothing about isolation.
probes=""
probe() {
  docker run --rm --network "${project}_$2" --entrypoint bash postgres:18 -c '
    timeout 4 bash -c "</dev/tcp/$0/$1" 2>/dev/null
    case $? in
      0) exit 0 ;;
      1 | 124) exit 10 ;;
      *) exit 11 ;;
    esac' "$3" "$4" &
  probes="$probes $!:$1:$2:$5"
}

# Positive controls: without these, a broken probe would look like isolation.
probe reachable data "$db_ip" 5432 Postgres
probe reachable gateway "$api_ip" 8000 API

for network in frontend api-egress gateway; do
  for ip in $db_ips; do
    probe blocked "$network" "$ip" 5432 Postgres
  done
done
for ip in $api_ips; do
  probe blocked frontend "$ip" 8000 API
done

result=0
problem() { echo "FAIL: $1" >&2; result=1; }
for entry in $probes; do
  IFS=: read -r pid expected network service <<EOT
$entry
EOT
  status=0
  wait "$pid" || status=$?
  case "$expected:$status" in
    reachable:0 | blocked:10) ;;
    reachable:10) problem "control probe could not reach $service on $network" ;;
    blocked:0) problem "$service is reachable from $network" ;;
    *) problem "the probe of $service from $network could not run" ;;
  esac
done
[ "$result" -eq 0 ] || exit 1
echo "Network isolation check passed."
