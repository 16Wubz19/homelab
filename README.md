# homelab

The configuration behind [wubz.org](https://wubz.org): a home server setup that runs a Kubernetes cluster, a media stack, monitoring, and a pile of free public game servers anyone can join.

This is a cleaned-up public copy of my private repo. Secrets, addresses and anything personal have been removed or replaced with placeholders (`example.com`, `10.0.x.x`), so it won't apply as-is. It's here to read and borrow from.

## What's in here

**`kubernetes/`** — Talos Linux cluster managed with Flux (GitOps). Everything is a HelmRelease or plain manifest, reconciled from git.
- `apps/media` — Jellyfin-adjacent tools, the *arr stack, Tdarr, Whisper subtitles
- `apps/observability` — Prometheus, Grafana, Loki, Alloy, a NetFlow-to-map pipeline, uptime checks
- `apps/network` — ingress, Cloudflare DDNS, DNS
- `apps/security` — Authentik single sign-on
- Secrets are SOPS-encrypted in the private repo; those files are not included here.

**`games-vm/`** — the public game servers. They run on one Linux VM and are managed through PufferPanel.
- `servers/<game>/` — start scripts and configs for each game
- `pufferpanel_*.py` — create and migrate servers through the PufferPanel API
- `games-maint.py` — nightly backup, update and restart, plus the monthly Rust wipe
- `game-status.py` — small status endpoint the uptime checks read

## The game servers

Rust, ARK: Survival Ascended, Palworld, Valheim, Counter-Strike 2, Team Fortress 2, Project Zomboid, 7 Days to Die and more. All free, no whitelist. Join info and live status: **[wubz.org/games](https://wubz.org/games)**.

## Hardware

- Dell Precision 7810 running VMware ESXi (two Xeons, 36 cores)
- Supermicro 36-bay storage server running TrueNAS

More write-ups on the [blog](https://wubz.org/blog).
