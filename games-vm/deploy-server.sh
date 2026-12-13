#!/bin/bash
# Copy games-vm/servers/<game>/ (start script + configs at their real paths) into a PufferPanel server folder.
# usage: deploy-server.sh <game> <server-id>
set -e
g=$1; id=$2; here=$(cd "$(dirname "$0")" && pwd)
tar -C "$here/servers/$g" -cf - . | ssh -i "$HOME/.ssh/homelab_key" -o BatchMode=yes -o LogLevel=ERROR admin@10.0.50.20 \
  "sudo sh -c 'D=/var/lib/pufferpanel/servers/$id; tar -C \$D --no-same-owner -xf - && chmod 755 \$D/wubz-*.sh && chown -R pufferpanel:pufferpanel \$D' && echo deployed $g"
