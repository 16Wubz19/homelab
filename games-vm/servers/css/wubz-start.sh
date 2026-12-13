#!/bin/bash
# Counter-Strike: Source (PufferPanel). Hostname etc: cstrike/cfg/server.cfg
export HOME="$PWD" LD_LIBRARY_PATH=".:bin"
mkdir -p .steam/sdk32 && ln -sf "$PWD/bin/steamclient.so" .steam/sdk32/steamclient.so
exec ./srcds_linux -game cstrike -console -strictportbind -ip 0.0.0.0 -port 3420 +clientport 3425 +tv_port 3426 \
  +map de_dust2 -maxplayers 24 -norestart
