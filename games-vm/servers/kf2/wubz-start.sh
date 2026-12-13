#!/bin/bash
# Killing Floor 2 (PufferPanel). Server name/players: KFGame/Config/LinuxServer-KFGame.ini (created on first start)
export HOME="$PWD"
cfg=KFGame/Config/LinuxServer-KFGame.ini
if [ -f "$cfg" ]; then
  sed -i -E 's/^ServerName=.*/ServerName=Wubz Killing Floor 2 | Survival/' "$cfg"
fi
exec ./Binaries/Win64/KFGameSteamServer.bin.x86_64 \
  "KF-BioticsLab?Game=KFGameContent.KFGameInfo_Survival?Difficulty=1?MaxPlayers=6" -Port=3440 -QueryPort=3441
