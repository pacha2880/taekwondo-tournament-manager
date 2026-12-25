cd /tmp/t-4
export WRANGLER_SEND_METRICS=false CLOUDFLARE_HYPERDRIVE_LOCAL_CONNECTION_STRING_DB="postgresql://taekwondo:taekwondo@127.0.0.1:${2}/${3:-tkd_t2}?sslmode=disable" HOME=/tmp/t-4/home
exec /home/claude/work/wpy/node_modules/.bin/wrangler dev --port $1 --ip 127.0.0.1 --inspector-port $(( $1 + 20 )) --log-level error --show-interactive-dev-session=false > wrangler-$1.log 2>&1
