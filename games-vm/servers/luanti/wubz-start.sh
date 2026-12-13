#!/bin/bash
# Luanti + Mineclonia (PufferPanel). Name/listing/rules: luanti.conf
export HOME="$PWD" MINETEST_GAME_PATH="$PWD/games" LUANTI_GAME_PATH="$PWD/games"
exec /usr/games/luantiserver --logfile "$PWD/debug.txt" --config luanti.conf --world worlds/wubz --gameid mineclonia --port 3500
