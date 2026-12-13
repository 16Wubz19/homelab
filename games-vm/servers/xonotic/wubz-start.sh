#!/bin/bash
# Xonotic (PufferPanel). Name, bots, maps: userdata/data/server.cfg
export HOME="$PWD"
exec ./xonotic-linux64-dedicated -userdir "$PWD/userdata" -sessionid wubz +serverconfig server.cfg
