#!/bin/sh
set -eu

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
export PUBLIC_PATH TRUSTED_PROXY_ENTRIES PREFIX_REDIRECT
envsubst '${PUBLIC_PATH} ${TRUSTED_PROXY_ENTRIES} ${PREFIX_REDIRECT}' \
    < /etc/nginx/wellspent.conf.template > /etc/nginx/conf.d/default.conf

exec "$@"
