#!/bin/sh
# Starts Wellspent: checks its settings, updates the database, then runs the API and Nginx.
# This is the container's first program, so Docker's stop signal comes here.
set -eu
cd "$(dirname "$0")"

url=${PUBLIC_BASE_URL:-http://localhost:8000}
case "$url" in
    http://*|https://*) ;;
    *) echo "PUBLIC_BASE_URL must be an absolute HTTP(S) URL" >&2; exit 1 ;;
esac
authority_and_path=${url#*://}
case "$authority_and_path" in
    */*) PUBLIC_PATH=/${authority_and_path#*/} ;;
    *) PUBLIC_PATH= ;;
esac
while [ "${PUBLIC_PATH%/}" != "$PUBLIC_PATH" ]; do
    PUBLIC_PATH=${PUBLIC_PATH%/}
done
case "$PUBLIC_PATH" in
    *[!A-Za-z0-9._~/-]*|*//*|*/./*|*/../*|*/.|*/..)
        echo "PUBLIC_BASE_URL contains an invalid path" >&2
        exit 1 ;;
esac

TRUSTED_PROXY_ENTRIES=
has_trusted_proxy=0
old_ifs=$IFS
IFS=', '
set -f
for address in ${FORWARDED_ALLOW_IPS:-127.0.0.1,::1}; do
    case "$address" in
        ""|*[!0-9a-fA-F:./]*)
            echo "FORWARDED_ALLOW_IPS must contain only IP addresses or CIDRs" >&2
            exit 1 ;;
    esac
    TRUSTED_PROXY_ENTRIES="${TRUSTED_PROXY_ENTRIES}
        $address 1;"
    has_trusted_proxy=1
done
IFS=$old_ifs
if [ "$has_trusted_proxy" -eq 0 ]; then
    echo "FORWARDED_ALLOW_IPS must contain an IP address or CIDR" >&2
    exit 1
fi
PREFIX_REDIRECT=
if [ -n "$PUBLIC_PATH" ]; then
    PREFIX_REDIRECT="location = $PUBLIC_PATH { return 308 $PUBLIC_PATH/; }"
fi
PUBLIC_PATH=$PUBLIC_PATH TRUSTED_PROXY_ENTRIES=$TRUSTED_PROXY_ENTRIES \
    PREFIX_REDIRECT=$PREFIX_REDIRECT envsubst \
    '${PUBLIC_PATH} ${TRUSTED_PROXY_ENTRIES} ${PREFIX_REDIRECT}' \
    < nginx.conf.template > nginx.conf

# Everything below runs in the background, because the shell can act on a signal only
# between commands and while it waits.
programs=
stopping=
stop_programs() {
    # Without quotes, because it's a list. One that has already stopped is fine.
    [ -z "$programs" ] || kill $programs 2>/dev/null || true
}
trap 'stopping=1; stop_programs' TERM INT

start() {
    "$@" &
    started=$!
    programs="$programs $started"
    # The signal may have come before the line above.
    [ -z "$stopping" ] || stop_programs
}
is_running() { kill -0 "$1" 2>/dev/null; }
any_running() {
    for program in $programs; do
        if is_running "$program"; then return 0; fi
    done
    return 1
}
pause() { sleep "$1" & wait $! || true; }

stop_container() {
    [ -n "$stopping" ] || echo "$1" >&2
    stop_programs
    waited=0
    while any_running; do
        if [ "$waited" -eq 10 ]; then
            # Docker stops whatever is still running when this script ends.
            echo "Part of Wellspent didn't stop when asked, so it was cut off." >&2
            exit 1
        fi
        waited=$((waited + 1))
        pause 1
    done
    [ -n "$stopping" ] || exit 1
    exit 0
}

start python update_database.py
updated=0
wait "$started" || updated=$?
# A signal ends the wait early, so wait again for the update itself to stop.
while is_running "$started"; do wait "$started" || true; done
if [ -n "$stopping" ] || [ "$updated" -ne 0 ]; then
    stop_container "The database wasn't updated, so Wellspent didn't start."
fi
programs=

# Uvicorn would also read FORWARDED_ALLOW_IPS, which here names the owner's own proxy. It
# must trust only Nginx, which is at 127.0.0.1.
start uvicorn app.main:app --host 127.0.0.1 --port 8000 \
    --proxy-headers --forwarded-allow-ips 127.0.0.1 --no-access-log
api=$started

ask_api='import http.client
api = http.client.HTTPConnection("127.0.0.1", 8000, timeout=2)
api.request("GET", "/health")
raise SystemExit(api.getresponse().status != 200)'
answered=
while [ -z "$answered" ]; do
    if [ -n "$stopping" ] || ! is_running "$api"; then
        stop_container "The API stopped before it answered, so Wellspent didn't start."
    fi
    python -c "$ask_api" 2>/dev/null &
    if wait $!; then answered=1; else pause 0.2; fi
done

# Nginx gets none of the app's settings or passwords. "env -i" also clears PATH, so it needs
# the whole address of the program.
start env -i "$(command -v nginx)" -c "$PWD/nginx.conf" -g 'daemon off;'
nginx=$started

while [ -z "$stopping" ] && is_running "$api" && is_running "$nginx"; do pause 1; done
if is_running "$api"; then stopped=Nginx; else stopped="The API"; fi
stop_container "$stopped stopped, so Wellspent is stopping too."
