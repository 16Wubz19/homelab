#!/bin/bash
# Mark a PufferPanel server ready: autostart on, optional /lib32 mount (32-bit games), reload + start.
# usage: pp-finish.sh <server-id> [lib32]
set -e
id=$1; lib=$2
ssh -i $HOME/.ssh/homelab_key -o BatchMode=yes -o LogLevel=ERROR admin@10.0.50.20 "sudo python3 -c '
import json; p=\"/var/lib/pufferpanel/servers/$id.json\"; d=json.load(open(p))
d[\"run\"][\"autostart\"]=True
if \"$lib\"==\"lib32\": d[\"environment\"]={\"type\":\"host\",\"mounts\":[\"/lib32\"]}
json.dump(d,open(p,\"w\"),indent=2)'"
eval "$(grep -E '^PP_' ~/.secrets/pufferpanel.env | sed 's/^/export /')"
T=$(curl -s -d grant_type=client_credentials -d client_id="$PP_CLIENT_ID" -d client_secret="$PP_CLIENT_SECRET" http://10.0.50.20:8080/oauth2/token | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')
curl -s -o /dev/null -X POST -H "Authorization: Bearer $T" http://10.0.50.20:8080/api/servers/$id/reload
curl -s -o /dev/null -w "start $id: %{http_code}\n" -X POST -H "Authorization: Bearer $T" http://10.0.50.20:8080/api/servers/$id/start
