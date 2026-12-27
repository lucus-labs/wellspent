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

for service in db api migrate; do
  for container in $(compose "$@" ps -aq "$service"); do
    [ -z "$(docker port "$container")" ] || fail "$service publishes a host port"
  done
done

reachable() {
  docker run --rm --network "${project}_$1" --entrypoint bash postgres:18 \
    -c "timeout 4 bash -c '</dev/tcp/$2/$3' 2>/dev/null"
}

# Positive controls: without these, a broken probe would look like isolation.
reachable data "$db_ip" 5432 || fail "control probe could not reach Postgres on data"
reachable gateway "$api_ip" 8000 || fail "control probe could not reach the API on gateway"

for network in frontend api-egress gateway; do
  for ip in $(addresses "$db"); do
    if reachable "$network" "$ip" 5432; then
      fail "Postgres is reachable from $network"
    fi
  done
done
for ip in $(addresses "$api"); do
  if reachable frontend "$ip" 8000; then
    fail "the API is reachable from frontend"
  fi
done
echo "Network isolation check passed."
