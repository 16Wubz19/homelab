#!/bin/bash
# Don't Starve Together (PufferPanel): overworld (Master) + Caves shards.
# Needs the Klei cluster token (accounts.klei.com > Games > DST Game Servers) in the "Klei cluster token" variable.
export HOME="$PWD"
C="$PWD/.klei/DoNotStarveTogether/Wubz"
if [ -z "$CLUSTER_TOKEN" ]; then echo "Set the Klei cluster token variable first."; exit 1; fi
printf '%s' "$CLUSTER_TOKEN" > "$C/cluster_token.txt"
cd bin64
B=./dontstarve_dedicated_server_nullrenderer_x64
$B -persistent_storage_root "$PWD/../.klei" -conf_dir DoNotStarveTogether -cluster Wubz -shard Caves >/dev/null 2>&1 &
caves=$!
trap 'kill -INT $caves 2>/dev/null; kill -INT $master 2>/dev/null; wait' INT TERM
$B -persistent_storage_root "$PWD/../.klei" -conf_dir DoNotStarveTogether -cluster Wubz -shard Master &
master=$!
wait $master; kill -INT $caves 2>/dev/null; wait
