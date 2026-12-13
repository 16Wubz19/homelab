#!/bin/bash
# Left 4 Dead 2 (PufferPanel). Hostname/matchmaking: left4dead2/cfg/server.cfg
export HOME="$PWD" LD_LIBRARY_PATH=".:bin"
mkdir -p .steam/sdk32 && ln -sf "$PWD/bin/steamclient.so" .steam/sdk32/steamclient.so
exec ./srcds_linux -game left4dead2 -console -strictportbind -ip 0.0.0.0 -port 3400 +clientport 3405 \
  +map c1m1_hotel -norestart
