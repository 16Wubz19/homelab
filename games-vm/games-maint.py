#!/usr/bin/env python3
"""Public game servers maintenance, PufferPanel edition (runs as root from /etc/cron.d/games on the games VM).

  backup   nightly 04:45: tar each game's world/settings to /srv/games/_backups/<date>/<game>.tar.zst
           (saltbox pulls these to the NAS at 05:50, keeps 14 days; local copies kept 3 days)
  nightly  05:00: one server at a time: stop -> PufferPanel Install (= SteamCMD update) -> start
  wipe     first Thursday 14:30: Rust map wipe with a new seed (after Facepunch's forced update)

Servers are found by their PufferPanel name. API client: /root/pufferpanel-maint.env (root-only).
"""
import datetime, glob, json, os, random, re, shutil, subprocess, sys, time, urllib.parse, urllib.request

PANEL = "http://127.0.0.1:8080"
SERVERS = "/var/lib/pufferpanel/servers"
BACKUPS = "/srv/games/_backups"
SAVES = {  # PufferPanel server name -> paths (inside its folder) holding the world + settings
    "Rust": ["server/rustserver"],
    "Palworld": ["Pal/Saved"],
    "Valheim": ["saves"],
    "7 Days to Die": [".local/share/7DaysToDie", "sdtdserver.xml"],
    "Project Zomboid": ["Zomboid"],
    "Arma Reforger": ["profiles", "armarserver_config.json"],
    "Unturned": ["Servers/untserver"],
    "Garry's Mod": ["garrysmod/data", "garrysmod/sv.db", "garrysmod/cfg/gmodserver.cfg"],
    "Factorio": ["saves", "data/fctrserver.json"],
    "Left 4 Dead 2": ["left4dead2/cfg/server.cfg"],
    "Team Fortress 2": ["tf/cfg/server.cfg"],
    "Counter-Strike: Source": ["cstrike/cfg/server.cfg"],
    "Counter-Strike 2": [],
    "Killing Floor 2": ["KFGame/Config"],
    "Barotrauma": ["serversettings.xml", ".local/share"],
    "The Isle: Evrima": ["TheIsle/Saved"],
    "Don't Starve Together": [".klei"],
    "OpenTTD": ["save", "openttd.cfg"],
    "Luanti (Mineclonia)": ["worlds", "luanti.conf"],
    "Xonotic": ["userdata"],
}
ENV = dict(re.findall(r"^(\w+)=(.*)$", open("/root/pufferpanel-maint.env").read(), re.M))


def log(*a):
    print(time.strftime("%F %T"), *a, flush=True)


def token():
    d = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": ENV["PP_CLIENT_ID"],
                                "client_secret": ENV["PP_CLIENT_SECRET"]}).encode()
    return json.load(urllib.request.urlopen(PANEL + "/oauth2/token", d, timeout=30))["access_token"]


TOK = None


def api(method, path, body=None):
    global TOK
    TOK = TOK or token()
    req = urllib.request.Request(PANEL + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": "Bearer " + TOK, "Content-Type": "application/json"})
    r = urllib.request.urlopen(req, timeout=120).read()
    return json.loads(r) if r else None


def servers():
    """{name: id} for PufferPanel servers on this VM (local node)."""
    return {s["name"]: s["id"] for s in api("GET", "/api/servers?limit=100")["servers"]
            if (s.get("node") or {}).get("id", s.get("nodeId", 0)) == 0}


def status(sid):
    return api("GET", f"/api/servers/{sid}/status") or {}


def wait(sid, key, want, timeout):
    end = time.time() + timeout
    while time.time() < end:
        if bool(status(sid).get(key)) == want:
            return True
        time.sleep(5)
    return False


def stop(sid):
    api("POST", f"/api/servers/{sid}/stop")
    if not wait(sid, "running", False, 180):
        api("POST", f"/api/servers/{sid}/kill"); wait(sid, "running", False, 30)


def backup():
    d = f"{BACKUPS}/{datetime.date.today()}"
    os.makedirs(d, exist_ok=True)
    for name, sid in servers().items():
        root = f"{SERVERS}/{sid}"
        paths = [p for p in SAVES.get(name, []) + ["wubz-start.sh"] if os.path.exists(f"{root}/{p}")]
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
        tar = subprocess.run(["tar", "-C", root, "--warning=no-file-changed", "-cf", "-", *paths, f"../{sid}.json"],
                             capture_output=True)
        subprocess.run(["zstd", "-q", "-T2", "-f", "-o", f"{d}/{slug}.tar.zst"], input=tar.stdout, check=True)
    shutil.copy(__file__, d)
    subprocess.run(["chown", "-R", "1000:1000", BACKUPS])
    cutoff = time.time() - 3 * 86400
    for old in glob.glob(f"{BACKUPS}/*/"):
        if os.path.getmtime(old) < cutoff:
            shutil.rmtree(old)
    log("backup done:", d)


def nightly():
    for name, sid in sorted(servers().items()):
        was_running = bool(status(sid).get("running"))
        log(name, "stop"); stop(sid)
        log(name, "update"); api("POST", f"/api/servers/{sid}/install")
        time.sleep(5)
        if not wait(sid, "installing", False, 1800):
            log(name, "update still running after 30 min, starting anyway")
        if was_running:
            log(name, "start"); api("POST", f"/api/servers/{sid}/start")
            time.sleep(30)


def wipe():
    if datetime.date.today().isoweekday() != 4:  # cron fires days 1-7; only act on the Thursday
        return
    sid = servers().get("Rust")
    if not sid:
        return log("no Rust server")
    stop(sid)
    api("POST", f"/api/servers/{sid}/install")
    wait(sid, "installing", False, 1800)
    ident = f"{SERVERS}/{sid}/server/rustserver"
    # map wipe: map + entity saves + player states go; blueprints, identities and Rust+ pairings stay
    for f in glob.glob(f"{ident}/*.map") + glob.glob(f"{ident}/*.sav*") + glob.glob(f"{ident}/player.states.*.db*"):
        os.remove(f)
    api("POST", f"/api/servers/{sid}/data", {"seed": str(random.randint(1, 2147483647))})
    api("POST", f"/api/servers/{sid}/start")
    log("rust map wiped")


if __name__ == "__main__":
    {"backup": backup, "nightly": nightly, "wipe": wipe}[sys.argv[1]]()
