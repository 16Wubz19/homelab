#!/bin/bash
# Team Fortress 2 (PufferPanel). Hostname etc: tf/cfg/server.cfg
export HOME="$PWD"
if [ -x ./srcds_linux64 ]; then
  export LD_LIBRARY_PATH=".:bin/linux64"; B=./srcds_linux64
  mkdir -p .steam/sdk64   # steamclient.so copied in from the Valheim install (TF2 does not ship a 64-bit one)
else
  export LD_LIBRARY_PATH=".:bin"; B=./srcds_linux
  mkdir -p .steam/sdk32 && ln -sf "$PWD/bin/steamclient.so" .steam/sdk32/steamclient.so
fi
exec $B -game tf -console -strictportbind -ip 0.0.0.0 -port 3410 +clientport 3415 +tv_port 3416 \
  +map ctf_2fort +maxplayers 24 -norestart
