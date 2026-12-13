"""Keep Jellyfin's free-TV list to channels that actually play.

Reads the full list (/src/playlist.m3u, from git), decodes a few seconds of video from every
stream with ffmpeg, and writes only the working ones to /live/playlist.m3u, which `serve` publishes
as http://<iptv>:3000/live/playlist.m3u (Jellyfin's tuner URL). A stream must fail twice in a row
(a retry 2 minutes later) before it is left out; a dropped channel comes back by itself once it
plays again. Runs at start, then every 7 days. Summary goes to the pod log.
"""

import concurrent.futures
import os
import re
import shutil
import subprocess
import time

SRC, OUT = "/src/playlist.m3u", "/live/playlist.m3u"
WORKERS = int(os.environ.get("WORKERS", "4"))
EVERY = int(os.environ.get("EVERY_SECONDS", str(7 * 86400)))


def plays(url):
    # extension_picky 0: ad-inserted FAST streams (Amagi etc.) use segment URLs without .ts, ffmpeg 7 rejects them
    # SIGKILL, not SIGTERM: some streams (Pluto) left ffmpeg hung for hours after a plain TERM
    try:
        r = subprocess.run(
            ["timeout", "-s", "KILL", "30", "ffmpeg", "-hide_banner", "-nostats", "-loglevel", "error",
         "-rw_timeout", "15000000", "-extension_picky", "0", "-i", url, "-t", "6", "-threads", "1",
             "-map", "0:v:0", "-f", "null", "-"],
            capture_output=True, timeout=40)
    except subprocess.TimeoutExpired:
        return False
    return r.returncode == 0


def check():
    text = open(SRC).read()
    head, _, body = text.partition("\n")
    entries = re.findall(r"(#EXTINF[^\n]*\n(?:#[^\n]*\n)*)(http[^\n]+)", body + "\n")
    urls = [u.strip() for _, u in entries]
    print(f"{time.strftime('%F %T')} checking {len(urls)} channels", flush=True)
    with concurrent.futures.ThreadPoolExecutor(WORKERS) as ex:
        ok = dict(zip(urls, ex.map(plays, urls)))
    failed = [u for u in urls if not ok[u]]
    if failed:
        time.sleep(120)
        with concurrent.futures.ThreadPoolExecutor(WORKERS) as ex:
            ok.update(zip(failed, ex.map(plays, failed)))
    keep = [info + url.strip() + "\n" for info, url in entries if ok[url.strip()]]
    # a whole-network outage would empty the list; keep the previous list instead
    if len(keep) < len(entries) * 0.3:
        print(f"only {len(keep)}/{len(entries)} played, network problem? list left as it was", flush=True)
        return
    tmp = OUT + ".tmp"
    with open(tmp, "w") as f:
        f.write(head + "\n" + "".join(keep))
    os.replace(tmp, OUT)
    dead = [info.split("\n")[0].rsplit(",", 1)[-1] for info, url in entries if not ok[url.strip()]]
    print(f"{time.strftime('%F %T')} {len(keep)}/{len(entries)} channels play; left out: "
          + ", ".join(dead), flush=True)


if not os.path.exists(OUT):
    shutil.copy(SRC, OUT)  # never serve an empty list, even before the first check finishes
while True:
    try:
        check()
    except Exception as e:  # keep the last good list and try again next round
        print("check failed:", e, flush=True)
    time.sleep(EVERY)
