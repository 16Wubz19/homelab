#!/bin/bash
# Counter-Strike 2 (PufferPanel). Steam token (GSLT, App ID 730) = the "Steam server token" variable;
# without it CS2 will not list publicly.
export HOME="$PWD"
mkdir -p .steam/sdk64   # steamclient.so is copied in from the Valheim install (CS2 does not ship it)
exec ./game/cs2.sh -dedicated -console -usercon -ip 0.0.0.0 -port 3430 -maxplayers 16 \
  +game_type 0 +game_mode 1 +map de_dust2 +hostname "Wubz CS2 | Casual" +sv_hibernate_when_empty 0 +bot_quota 8 +bot_quota_mode fill +bot_join_after_player 0 +bot_difficulty 1 ${GSLT:++sv_setsteamaccount $GSLT}
