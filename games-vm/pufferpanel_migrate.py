#!/usr/bin/env python3
"""Move LinuxGSM game servers (docker, /srv/games/<game>) into PufferPanel on the games VM.

Per game: create the PufferPanel server (Steam updater as its Install step, safe stop command, autostart +
autorecover), stop + park the LinuxGSM container, MOVE its install/world into the PufferPanel server folder
(same disk: instant, no re-download), write wubz-start.sh (PufferPanel v3 splits its run command on spaces,
so the real command lives in a script and editable settings arrive as environment variables), start it and
wait for its game port.

Run from saltbox:  pufferpanel_migrate.py <game> [<game> ...]
Needs ~/.secrets/pufferpanel.env (PP_CLIENT_ID/SECRET) and ~/.secrets/games.env (RUST_RCON, PZ_ADMIN, GMOD_GSLT).
"""
import json, os, re, secrets, subprocess, sys, time, urllib.parse, urllib.request

PANEL = "http://10.0.50.20:8080"
VM = ["ssh", "-i", os.path.expanduser("~/.ssh/homelab_key"), "-o", "BatchMode=yes", "-o", "LogLevel=ERROR", "admin@10.0.50.20"]
OWNER = "wubzz"


def envfile(p):
    return dict(re.findall(r"^(\w+)=(.*)$", open(os.path.expanduser(p)).read(), re.M))


PP, G = envfile("~/.secrets/pufferpanel.env"), envfile("~/.secrets/games.env")


def token():
    data = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": PP["PP_CLIENT_ID"],
                                   "client_secret": PP["PP_CLIENT_SECRET"]}).encode()
    return json.load(urllib.request.urlopen(PANEL + "/oauth2/token", data, timeout=30))["access_token"]


TOK = token()


def api(method, path, body=None):
    req = urllib.request.Request(PANEL + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": "Bearer " + TOK, "Content-Type": "application/json"})
    r = urllib.request.urlopen(req, timeout=60).read()
    return json.loads(r) if r else None


def vm(script, check=True):
    r = subprocess.run(VM + ["bash -s"], input=script, text=True, capture_output=True)
    if check and r.returncode:
        sys.exit(f"VM step failed:\n{script}\n{r.stdout}\n{r.stderr}")
    return r.stdout.strip()


def var(display, value, desc="", edit=True, typ="string"):
    return {"type": typ, "value": value, "display": display, "desc": desc, "required": True, "userEdit": edit}


steam = lambda app: [{"type": "steamgamedl", "appId": str(app)}]
HOME = 'export HOME="$PWD"   # game data that lives under ~ stays inside this server folder\n'

GAMES = {
    "rust": dict(
        title="Rust", app=258550, ports=[3015, 3016], stop={"stop": "quit"},
        data={"name": var("Server name", "Wubz Rust | Vanilla | Monthly wipe"),
              "seed": var("Map seed", "155386378", "Changed automatically by the monthly wipe."),
              "maxplayers": var("Max players", "100"), "worldsize": var("World size (m)", "3500"),
              "rcon": var("RCON password", G.get("RUST_RCON", ""), "Web RCON on 127.0.0.1:28016 only.", edit=False)},
        env={"SERVER_NAME": "${name}", "SEED": "${seed}", "MAXPLAYERS": "${maxplayers}", "WORLDSIZE": "${worldsize}", "RCON_PASSWORD": "${rcon}"},
        script=HOME + 'export LD_LIBRARY_PATH="$PWD:$PWD/RustDedicated_Data/Plugins/x86_64"\n'
        'exec ./RustDedicated -batchmode +app.listenip 0.0.0.0 +app.port 28082 +server.ip 0.0.0.0 +server.port 3015 \\\n'
        '  +server.queryport 3016 +server.tickrate 30 +server.hostname "$SERVER_NAME" +server.identity rustserver \\\n'
        '  +server.gamemode vanilla +server.level "Procedural Map" +server.seed "$SEED" +server.salt 0 \\\n'
        '  +server.maxplayers "$MAXPLAYERS" +server.worldsize "$WORLDSIZE" +server.saveinterval 300 \\\n'
        '  +server.url "https://example.com/games/rust" +server.description "Vanilla, monthly wipe. More free servers, rules and live status: example.com/games" \\\n'
        '  +rcon.web 1 +rcon.ip 127.0.0.1 +rcon.port 28016 +rcon.password "$RCON_PASSWORD"\n'),
    "palworld": dict(
        title="Palworld", app=2394010, ports=[3211, 3212], stop={"stopCode": 2},
        data={"name": var("Server name", "Wubz Palworld | Community")},
        env={"SERVER_NAME": "${name}"},
        script=HOME + 'cd Pal/Binaries/Linux\n'
        'exec ./PalServer-Linux-Shipping -publiclobby -useperfthreads -NoAsyncLoadingThread -UseMultithreadForDS \\\n'
        '  -servername="$SERVER_NAME" -port=3211 -queryport=3212\n'),
    "sdtd": dict(
        title="7 Days to Die", app=294420, ports=[3300, 3302], stop={"stop": "shutdown"}, data={}, env={},
        script=HOME + 'export LD_LIBRARY_PATH="$PWD/7DaysToDieServer_Data/Plugins/x86_64"\n'
        '# name, port, players etc: sdtdserver.xml (file manager)\n'
        'exec ./7DaysToDieServer.x86_64 -quit -batchmode -nographics -dedicated -configfile=sdtdserver.xml\n'),
    "zomboid": dict(
        title="Project Zomboid", app=380870, ports=[3261, 3262], stop={"stop": "quit"},
        data={"adminpw": var("Admin password", G.get("PZ_ADMIN", ""), edit=False)},
        env={"ADMIN_PASSWORD": "${adminpw}"},
        script=HOME + 'export PATH="$PWD/jre64/bin:$PATH" LD_LIBRARY_PATH="$PWD/linux64:$PWD:$PWD/jre64/lib:$PWD/jre64/lib/server" LD_PRELOAD="$PWD/jre64/lib/libjsig.so"\n'
        '# game updates reset the Java heap to 8g, above what this VM gives Zomboid: keep it at 4g\n'
        'sed -i -E \'s/"-Xmx[0-9]+g"/"-Xmx4g"/\' ProjectZomboid64.json\n'
        '# server name/public listing/players: Zomboid/Server/pzserver.ini (file manager)\n'
        'exec ./ProjectZomboid64 -cachedir="$PWD/Zomboid" -servername pzserver -adminpassword "$ADMIN_PASSWORD"\n'),
    "reforger": dict(
        title="Arma Reforger", app=1874900, ports=[2001, 2002], stop={"stopCode": 2}, data={}, env={},
        script=HOME + '# name, players, scenario, crossplay: armarserver_config.json (file manager)\n'
        'exec ./ArmaReforgerServer -config ./armarserver_config.json -profile ./profiles/server -maxFPS 60\n'),
    "unturned": dict(
        title="Unturned", app=1110390, ports=[3115], stop={"stop": "shutdown"}, data={}, env={},
        script=HOME + 'export LD_LIBRARY_PATH="$PWD:$PWD/Unturned_Headless_Data/Plugins/x86_64"\n'
        '# name, port, players, map: Servers/untserver/Server/Commands.dat (file manager)\n'
        'exec ./Unturned_Headless.x86_64 -nographics -batchmode -bind 0.0.0.0 +InternetServer/untserver\n'),
    "gmod": dict(
        title="Garry's Mod", app=4020, ports=[3215], stop={"stop": "exit"},
        data={"maxplayers": var("Max players", "24"), "gamemode": var("Gamemode", "sandbox"), "map": var("Map", "gm_construct"),
              "gslt": var("Steam server token (GSLT)", G.get("GMOD_GSLT", ""), "From steamcommunity.com/dev/managegameservers (app 4000).", edit=False)},
        env={"MAXPLAYERS": "${maxplayers}", "GAMEMODE": "${gamemode}", "MAP": "${map}", "GSLT": "${gslt}"},
        script=HOME + 'export LD_LIBRARY_PATH=".:bin"\n'
        '# hostname etc: garrysmod/cfg/gmodserver.cfg (file manager)\n'
        'exec ./srcds_linux -game garrysmod -strictportbind -ip 0.0.0.0 -port 3215 -tickrate 66 +clientport 3205 +tv_port 3220 \\\n'
        '  +gamemode "$GAMEMODE" +map "$MAP" +sv_setsteamaccount "$GSLT" +servercfgfile gmodserver.cfg -maxplayers "$MAXPLAYERS" -disableluarefresh\n'),
    "factorio": dict(
        title="Factorio", app=None, ports=[3197], stop={"stop": "/quit"}, data={}, env={},
        install=[{"type": "command", "commands": ["./wubz-update.sh"]}],
        extra={"wubz-update.sh": '#!/bin/bash\n# Install/update button: latest stable headless server over this folder (saves and settings are kept)\nset -e\n'
               't=$(mktemp -d); curl -fsSL -o "$t/f.tar.xz" https://factorio.com/get-download/stable/headless/linux64\n'
               'tar -xJf "$t/f.tar.xz" -C "$t"; cp -a "$t"/factorio/. .; rm -rf "$t"\n'},
        script=HOME + 'cd bin/x64\n# name, public listing (needs factorio.com token), players: data/fctrserver.json (file manager)\n'
        'exec ./factorio --bind 0.0.0.0 --start-server-load-latest --server-settings ../../data/fctrserver.json --port 3197\n'),
}


def migrate(g):
    c = GAMES[g]
    existing = {s["name"]: s["id"] for s in api("GET", "/api/servers?limit=100")["servers"]}
    if c["title"] in existing:
        print(f"{g}: already in PufferPanel ({existing[c['title']]}), skipping"); return
    sid = secrets.token_hex(4)
    run = {"command": "./wubz-start.sh", "environmentVars": c["env"], "autostart": True, "autorecover": True,
           "autorestart": False, "stdin": {"type": "stdin"}, **c["stop"]}
    body = {"name": c["title"], "display": c["title"], "type": g, "node": 0, "users": [OWNER],
            "environment": {"type": "host"}, "data": c["data"], "run": run,
            "install": c.get("install") or steam(c["app"]), "uninstall": None,
            "requirements": {"os": "linux", "arch": "amd64"}}
    api("PUT", f"/api/servers/{sid}", body)
    print(f"{g}: created server {sid}")
    files = {"wubz-start.sh": "#!/bin/bash\n# PufferPanel start script (settings from the server's variables arrive as env vars)\n" + c["script"], **c.get("extra", {})}
    writes = "".join(f"sudo tee \"$D/{n}\" >/dev/null <<'WUBZEOF'\n{t}WUBZEOF\nsudo chmod 755 \"$D/{n}\"\n" for n, t in files.items())
    out = vm(f"""set -e
G=/srv/games/{g}; D=/var/lib/pufferpanel/servers/{sid}
docker stop {g} >/dev/null; docker update --restart=no {g} >/dev/null
sed -i -E 's/^(  {g}: *\\{{<<: \\*lgsm,)( profiles: \\[[^]]*\\],)?/\\1 profiles: ["moved-to-pufferpanel"],/' /srv/games/compose.yaml
sudo mkdir -p "$D"
sudo sh -c "mv '$G'/serverfiles/* '$G'/serverfiles/.[!.]* '$D'/ 2>/dev/null || true"
for h in .steam .local .config Zomboid; do [ -e "$G/$h" ] && sudo mv "$G/$h" "$D/" || true; done
{writes}sudo chown -R pufferpanel:pufferpanel "$D"
echo "$G -> $D: $(sudo du -sh "$D" | cut -f1)"
""")
    print(f"{g}: {out}")
    api("POST", f"/api/servers/{sid}/start")
    want = set(c["ports"])
    for _ in range(60):
        have = set(int(p) for p in re.findall(r":(\d+)\s", vm("sudo ss -ulnH; sudo ss -ltnH", check=False)))
        if want <= have:
            print(f"{g}: up on {sorted(want)} under PufferPanel"); return sid
        time.sleep(10)
    print(f"{g}: WARNING not listening on {sorted(want - have)} after 10 min - check its console in PufferPanel")
    return sid


if __name__ == "__main__":
    for g in sys.argv[1:]:
        migrate(g)
