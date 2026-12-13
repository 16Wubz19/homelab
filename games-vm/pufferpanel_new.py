#!/usr/bin/env python3
"""Create NEW public game servers in PufferPanel on the games VM (step 1: server + SteamCMD install).

Start scripts/configs are written afterwards (pufferpanel_new.py config <game>) once the files exist,
because binary names and default configs come from the download.

Run from saltbox:  pufferpanel_new.py create <game> [...]
"""
import secrets, sys, time
from pufferpanel_migrate import api, OWNER

# name -> (PufferPanel title, Steam app id, branch, stop command or signal)
NEW = {
    "l4d2":       ("Left 4 Dead 2", 222860, "", {"stop": "quit"}),
    "tf2":        ("Team Fortress 2", 232250, "", {"stop": "quit"}),
    "css":        ("Counter-Strike: Source", 232330, "", {"stop": "quit"}),
    "cs2":        ("Counter-Strike 2", 730, "", {"stop": "quit"}),
    "kf2":        ("Killing Floor 2", 232130, "", {"stopCode": 2}),
    "sandstorm":  ("Insurgency: Sandstorm", 581330, "", {"stopCode": 2}),
    "barotrauma": ("Barotrauma", 1026340, "", {"stop": "quit"}),
    "isle":       ("The Isle: Evrima", 412680, "evrima", {"stopCode": 2}),
    "dst":        ("Don't Starve Together", 343050, "", {"stopCode": 2}),
}


def create(g):
    title, app, branch, stop = NEW[g]
    have = {s["name"] for s in api("GET", "/api/servers?limit=200")["servers"]}
    if title in have:
        return print(f"{g}: exists")
    sid = secrets.token_hex(4)
    dl = {"type": "steamgamedl", "appId": str(app)}
    if branch:
        dl["branch"] = branch
    body = {"name": title, "display": title, "type": g, "node": 0, "users": [OWNER],
            "environment": {"type": "host"}, "data": {},
            "run": {"command": "./wubz-start.sh", "environmentVars": {}, "autostart": False, "autorecover": True,
                    "autorestart": False, "stdin": {"type": "stdin"}, **stop},
            "install": [dl], "uninstall": None, "requirements": {"os": "linux", "arch": "amd64"}}
    api("PUT", f"/api/servers/{sid}", body)
    api("POST", f"/api/servers/{sid}/install")
    print(f"{g}: created {sid}, downloading")


if __name__ == "__main__":
    if sys.argv[1] == "create":
        for g in sys.argv[2:]:
            create(g)
            time.sleep(2)


# Non-Steam games: install = shell commands run in the server folder (official download sites only)
OTHER = {
    "openttd": ("OpenTTD", {"stop": "quit"}, [
        "curl -fsSL -o ottd.tar.xz https://cdn.openttd.org/openttd-releases/15.3/openttd-15.3-linux-generic-amd64.tar.xz",
        "tar -xJf ottd.tar.xz --strip-components=1 && rm ottd.tar.xz",
        "mkdir -p baseset && curl -fsSL -o baseset/opengfx.zip https://cdn.openttd.org/opengfx-releases/8.0/opengfx-8.0-all.zip",
        "cd baseset && unzip -oq opengfx.zip && rm opengfx.zip"]),
    "luanti": ("Luanti (Mineclonia)", {"stopCode": 2}, [
        "mkdir -p games worlds",
        "curl -fsSL -o mc.zip https://content.luanti.org/packages/ryvnf/mineclonia/download/",
        "rm -rf games/mineclonia && unzip -oq mc.zip -d games && rm mc.zip && ls games"]),
    "xonotic": ("Xonotic", {"stop": "quit"}, [
        "curl -fsSL -o x.zip https://dl.xonotic.org/xonotic-0.8.6.zip",
        "unzip -oq x.zip && rm x.zip && cp -a Xonotic/. . && rm -rf Xonotic"]),
}


def create_other(g):
    title, stop, cmds = OTHER[g]
    have = {s["name"] for s in api("GET", "/api/servers?limit=200")["servers"]}
    if title in have:
        return print(f"{g}: exists")
    sid = secrets.token_hex(4)
    body = {"name": title, "display": title, "type": g, "node": 0, "users": [OWNER],
            "environment": {"type": "host"}, "data": {},
            "run": {"command": "./wubz-start.sh", "environmentVars": {}, "autostart": False, "autorecover": True,
                    "autorestart": False, "stdin": {"type": "stdin"}, **stop},
            "install": [{"type": "command", "commands": cmds}], "uninstall": None,
            "requirements": {"os": "linux", "arch": "amd64"}}
    api("PUT", f"/api/servers/{sid}", body)
    api("POST", f"/api/servers/{sid}/install")
    print(f"{g}: created {sid}, downloading")


if __name__ == "__main__" and sys.argv[1] == "other":
    for g in sys.argv[2:]:
        create_other(g)
