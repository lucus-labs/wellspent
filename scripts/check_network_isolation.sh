#!/usr/bin/env sh
# Prove that Postgres is reachable only from its private network, and that the network an
# external proxy joins can reach the app's port 80 but not the API behind it. Requires a
# running stack: pass the same -f/-p options used to start it.
set -eu

fail() { echo "FAIL: $1" >&2; exit 1; }
compose() { docker compose "$@"; }

db=$(compose "$@" ps -q db)
app=$(compose "$@" ps -q app)
[ -n "$db" ] && [ -n "$app" ] || fail "the stack is not running"
project=$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project"}}' "$db")
address() {
  docker inspect -f "{{(index .NetworkSettings.Networks \"${project}_$2\").IPAddress}}" "$1"
}
# A container has one address per network, so a stray attachment adds another.
addresses() {
  docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}' "$1"
}
db_ip=$(address "$db" data)
app_ip=$(address "$app" frontend)
db_ips=$(addresses "$db")
app_ips=$(addresses "$app")

# Each result is saved before it's used, so a command that fails stops the check.
containers=$(compose "$@" ps -aq db)
for container in $containers; do
  ports=$(docker port "$container")
  [ -z "$ports" ] || fail "db publishes a host port"
done
containers=$(compose "$@" ps -aq app)
for container in $containers; do
  ports=$(docker port "$container")
  [ -n "$ports" ] || fail "app doesn't publish port 80"
  while IFS= read -r port; do
    case "$port" in
      "80/tcp -> "*) ;;
      *) fail "app publishes a port other than 80" ;;
    esac
  done <<EOT
$ports
EOT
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
probe reachable frontend "$app_ip" 80 app

for ip in $db_ips; do
  probe blocked frontend "$ip" 5432 Postgres
done
for ip in $app_ips; do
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
