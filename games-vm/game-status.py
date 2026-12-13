#!/usr/bin/env python3
"""Tiny read-only status endpoint for Uptime Kuma: GET /<game> -> 200 if that game's server process runs, else 503.
Used for games that answer no standard query (Valheim crossplay, Palworld, Factorio) and those run by PufferPanel.
Listens on the games VM only; ufw allows it from the k8s node (Kuma pod egress) alone."""
import http.server, subprocess
PROCS = {"valheim": "valheim_server.x86_64", "palworld": "PalServer-Linux", "factorio": "factorio",
         "rust": "RustDedicated", "sdtd": "7DaysToDieServer.x86_64", "zomboid": "ProjectZomboid64",
         "reforger": "ArmaReforgerServer", "unturned": "Unturned_Headless.x86_64", "gmod": "srcds_linux -game garrysmod",
         "l4d2": "srcds_linux -game left4dead2", "tf2": "srcds_linux64 -game tf", "css": "srcds_linux -game cstrike",
         "cs2": "linuxsteamrt64/cs2 -dedicated", "kf2": "KFGameSteamServer",
         "barotrauma": "/DedicatedServer", "isle": "TheIsleServer-Linux", "dst": "dontstarve_dedicated_server",
         "openttd": "openttd -D", "luanti": "luantiserver", "xonotic": "xonotic-linux64-dedicated"}


class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        name = self.path.strip("/")
        if name not in PROCS:
            return self.send_error(404)
        up = subprocess.run(["pgrep", "-f", PROCS[name]], capture_output=True).returncode == 0
        body = b"up\n" if up else b"down\n"
        self.send_response(200 if up else 503)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


http.server.ThreadingHTTPServer(("10.0.50.20", 8081), H).serve_forever()
