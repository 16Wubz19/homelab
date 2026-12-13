#!/bin/bash
# The Isle: Evrima (PufferPanel). Name/players: TheIsle/Saved/Config/LinuxServer/Game.ini
# EOS: the game-wide dedicated-server client id/secret used by all community hosts (CubeCoders AMP template),
# kept in .eos in this folder (not in git).
export HOME="$PWD"
. ./.eos
exec ./TheIsle/Binaries/Linux/TheIsleServer-Linux-Shipping -Port=3470 -QueryPort=3471 -log \
  -ini:Engine:[EpicOnlineServices]:DedicatedServerClientId="$EOS_ID" \
  -ini:Engine:[EpicOnlineServices]:DedicatedServerClientSecret="$EOS_SECRET"
