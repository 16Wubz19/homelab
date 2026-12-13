#!/bin/bash
# OpenTTD (PufferPanel). Name/public listing: openttd.cfg [network]. Loads the newest autosave if there is one.
export HOME="$PWD"
last=$(ls -t save/autosave/*.sav 2>/dev/null | head -1)
exec ./openttd -D 0.0.0.0:3979 -c openttd.cfg -x ${last:+-g "$last"}
