#!/usr/bin/env python3
"""
Auto-sort unsorted downloads into anime / tv / movies folders.
Identifies content by:
  1. Filename patterns (anime release group brackets, language tags)
  2. AniList GraphQL API (free, no key)
  3. TMDB API for movie vs TV disambiguation

Usage:
  python3 sort_downloads.py            # dry run (print actions only)
  python3 sort_downloads.py --move     # actually move files
  python3 sort_downloads.py --move --dupes  # also report duplicates
"""

import os, re, json, sys, shutil, time, unicodedata
import urllib.request, urllib.parse, urllib.error
from pathlib import Path

DOWNLOADS   = Path('/mnt/nas/downloads')
TV_DIR      = Path('/mnt/nas/tv')
MOVIE_DIR   = Path('/mnt/nas/movies')
ANIME_DIR   = Path('/mnt/nas/anime')
TMDB_KEY    = os.environ['TMDB_KEY']  # from the sort-api secret (sops)

SKIP_NAMES  = {'complete', 'incomplete', '.recycle', '@eaDir', '#recycle',
               '_broken', '_quarantine_malware'}

# ── Safety gates (added 2026-09-29) ───────────────────────────────────────
# This script used to move *everything* in downloads, which put malware (.exe
# disguised as episodes), half-finished downloads, and loose episodes into the
# library. Now an item is only sorted if it passes every check below.
VIDEO_EXTS   = {'.mkv', '.mp4', '.avi', '.m4v', '.mov', '.ts', '.m2ts', '.wmv', '.webm'}
BAD_EXTS     = {'.exe', '.scr', '.bat', '.cmd', '.com', '.lnk', '.msi', '.vbs', '.ps1', '.jar', '.pif'}
PARTIAL_EXTS = {'.!qb', '.part', '.tmp', '.crdownload', '.aria2'}
MIN_AGE_HOURS = 6   # give Sonarr/Radarr time to import their own downloads first
QUARANTINE   = DOWNLOADS / '_quarantine_malware'
QBIT_URL     = os.environ.get('QBIT_URL', 'http://10.0.10.215:8080')


def _files(item):
    return [item] if item.is_file() else [p for p in item.rglob('*') if p.is_file()]


# TV and movies are handed to Sonarr/Radarr instead of being moved into the
# library roots ourselves (doing that created split shows and duplicate copies).
SONARR_URL = os.environ.get('SONARR_URL', 'http://10.0.10.215:8989')
RADARR_URL = os.environ.get('RADARR_URL', 'http://10.0.10.215:7878')
ARR_DOWNLOADS = '/downloads'   # DOWNLOADS as Sonarr/Radarr see it


def _setting(name):
    """Env var, else the same name in the downloadbox .env (host cron has no env)."""
    if os.environ.get(name):
        return os.environ[name]
    try:
        for line in Path('/home/admin/downloadbox/.env').read_text().splitlines():
            if line.startswith(name + '='):
                return line.split('=', 1)[1].strip().strip('"')
    except OSError:
        pass
    return None


def hand_to_arr(kind, item):
    """Ask Sonarr (tv) or Radarr (movie) to import this download. True if accepted."""
    url, key, cmd = ((SONARR_URL, _setting('SONARR_API_KEY'), 'DownloadedEpisodesScan') if kind == 'tv'
                     else (RADARR_URL, _setting('RADARR_API_KEY'), 'DownloadedMoviesScan'))
    if not key:
        return False
    body = json.dumps({'name': cmd, 'path': f'{ARR_DOWNLOADS}/{item.name}', 'importMode': 'Move'}).encode()
    req = urllib.request.Request(f'{url}/api/v3/command', data=body, method='POST',
                                 headers={'X-Api-Key': key, 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status < 300
    except Exception:
        return False


def _arr_managed():
    """Names in downloads/ that Sonarr/Radarr grabbed themselves (they import those on
    their own). The torrent name often differs from the file/folder on disk, so match
    qBittorrent's content_path too, plus every outputPath in the Sonarr/Radarr queues
    (covers torrents qBittorrent already removed after seeding)."""
    names = set()
    try:
        with urllib.request.urlopen(f'{QBIT_URL}/api/v2/torrents/info', timeout=10) as r:
            for t in json.load(r):
                if any(a in (t.get('category') or '').lower() for a in ('sonarr', 'radarr')):
                    names.add(t['name'])
                    if t.get('content_path') and t.get('save_path'):
                        rel = os.path.relpath(t['content_path'], t['save_path'])
                        names.add(rel.split(os.sep)[0])
    except Exception:
        return None
    for url, key in ((SONARR_URL, _setting('SONARR_API_KEY')), (RADARR_URL, _setting('RADARR_API_KEY'))):
        try:
            req = urllib.request.Request(f'{url}/api/v3/queue?pageSize=1000', headers={'X-Api-Key': key})
            with urllib.request.urlopen(req, timeout=20) as r:
                for q in json.load(r).get('records', []):
                    if q.get('outputPath'):
                        names.add(Path(q['outputPath']).name)
        except Exception:
            return None  # can't tell what the arrs still need: don't touch anything
    return names


def _unfinished_torrents():
    """Names of torrents qBittorrent is still downloading (empty set if unreachable)."""
    try:
        with urllib.request.urlopen(f'{QBIT_URL}/api/v2/torrents/info', timeout=10) as r:
            return {t['name'] for t in json.load(r) if t.get('progress', 0) < 1}
    except Exception:
        return None


def safety_check(item, unfinished):
    """Return a reason to skip this item, or None if it is safe to sort."""
    files = _files(item)
    if any(f.suffix.lower() in BAD_EXTS or f.name.lower().endswith(('.mkv.exe', '.mp4.exe')) for f in files):
        return 'EXECUTABLE'
    videos = [f for f in files if f.suffix.lower() in VIDEO_EXTS]
    if not videos:
        return 'no video file'
    if any(f.suffix.lower() in PARTIAL_EXTS for f in files):
        return 'partial download'
    if unfinished is None:
        return 'qBittorrent unreachable (not sorting blind)'
    if item.name in unfinished or any(v.stem in unfinished for v in videos):
        return 'still downloading'
    for v in videos:
        st = v.stat()
        if st.st_size > 50_000_000 and st.st_blocks * 512 < st.st_size * 0.9:
            return 'incomplete (file mostly empty)'
    newest = max(f.stat().st_mtime for f in files)
    if time.time() - newest < MIN_AGE_HOURS * 3600:
        return f'newer than {MIN_AGE_HOURS}h (waiting for Sonarr/Radarr)'
    return None

DRY_RUN     = '--move' not in sys.argv
CHECK_DUPES = '--dupes' in sys.argv

# ── Filename heuristics ────────────────────────────────────────────────────

ANIME_GROUP_RE = re.compile(r'^\[.{1,30}\]')  # [SubsPlease], [HorribleSubs], etc.

ANIME_HINTS = re.compile(
    r'\b(Hi10|Hi10P|FLAC|DualAudio|Dual[\.\-]Audio|JPN|BDRip|BD\s+\d{3,4}x\d{3,4}|'
    r'SubsPlease|HorribleSubs|Erai-raws|ASW|UTW|Commie|GJM|FFF|Vivid)\b',
    re.IGNORECASE
)

SEASON_RE   = re.compile(r'[Ss](\d{1,2})(?:[Ee]\d|$|\.)')
YEAR_RE     = re.compile(r'\b(19\d{2}|20\d{2})\b')


def is_likely_anime_filename(name: str) -> bool:
    if ANIME_GROUP_RE.match(name):
        return True
    if ANIME_HINTS.search(name):
        return True
    return False

def is_likely_series_filename(name: str) -> bool:
    return bool(SEASON_RE.search(name))

def clean_for_search(name: str) -> str:
    """Strip quality/group tags to get a searchable title."""
    s = name
    s = re.sub(r'\[.*?\]|\(.*?\)', ' ', s)
    # Cut off at S01, season markers, year
    s = re.sub(r'\.[Ss]\d{2}.*', '', s)
    s = re.sub(r'\b[Ss]\d{2}[Ee]\d{2}.*', '', s)
    s = re.sub(r'\b(1080p|720p|2160p|4K|UHD|BluRay|BDRip|WEB-DL|WEBRip|HDTV|'
               r'x264|x265|AV1|HEVC|H\.264|H\.265|AAC|FLAC|AC3|DDP\d\.\d|'
               r'Hi10|Hi10P|MSubs|YIFY|REPACK|PROPER)\b.*', '', s, flags=re.IGNORECASE)
    s = re.sub(r'[\._\-]+', ' ', s).strip()
    return s


# ── AniList check ──────────────────────────────────────────────────────────

def anilist_is_anime(title: str) -> bool:
    query = 'query($s:String){Media(search:$s,type:ANIME){id}}'
    payload = json.dumps({'query': query, 'variables': {'search': title}}).encode()
    req = urllib.request.Request(
        'https://graphql.anilist.co', data=payload,
        headers={
            'Content-Type': 'application/json',
            'Accept': 'application/json',
            'User-Agent': 'Mozilla/5.0',
        })
    try:
        with urllib.request.urlopen(req, timeout=6) as r:
            data = json.loads(r.read())
        return bool(data.get('data', {}).get('Media'))
    except Exception:
        return False


# ── TMDB search ────────────────────────────────────────────────────────────

def tmdb_get(path: str) -> dict:
    url = f'https://api.themoviedb.org/3{path}&api_key={TMDB_KEY}'
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    try:
        with urllib.request.urlopen(req, timeout=6) as r:
            return json.loads(r.read())
    except Exception:
        return {}

def tmdb_classify(title: str, prefer_series: bool) -> str:
    """Returns 'anime', 'tv', 'movie', or 'unknown'."""
    q = urllib.parse.quote(title)

    # Try multi-search first
    data = tmdb_get(f'/search/multi?query={q}&include_adult=false')
    results = data.get('results', [])

    # Prefer exact-ish matches
    best = None
    for r in results[:5]:
        mt = r.get('media_type', '')
        if prefer_series and mt == 'tv':
            best = r
            break
        if not prefer_series and mt == 'movie':
            best = r
            break
    if not best and results:
        best = results[0]

    if not best:
        return 'unknown'

    media_type = best.get('media_type', '')
    genre_ids  = best.get('genre_ids', [])

    # genre 16 = Animation; origin_country JP or language ja
    origin_countries = best.get('origin_country', [])
    orig_lang        = best.get('original_language', '')

    is_animation = 16 in genre_ids
    is_japanese  = orig_lang == 'ja' or 'JP' in origin_countries

    if is_animation and is_japanese:
        return 'anime'
    if media_type == 'tv':
        return 'tv'
    if media_type == 'movie':
        return 'movie'
    return 'unknown'


# ── Duplicate detection ────────────────────────────────────────────────────

def fuzzy_exists(dest_dir: Path, name: str) -> bool:
    """Check if something similar already exists in dest_dir.
    Compares the full cleaned name to avoid treating different seasons as duplicates."""
    clean = clean_for_search(name).lower()
    if not dest_dir.exists():
        return False
    for entry in dest_dir.iterdir():
        existing = clean_for_search(entry.name).lower()
        # Must share at least 20 chars in common to count as a duplicate
        if len(clean) >= 12 and len(existing) >= 12 and clean[:20] == existing[:20]:
            return True
    return False


# ── Main ───────────────────────────────────────────────────────────────────

# ── Offline anime title list ───────────────────────────────────────────────
# anime-offline-database (manami-project, ~40k anime with every alternate title),
# refreshed weekly, plus the hand-made lists in config/anime-lists/*.txt if present.
AOD_URL   = 'https://github.com/manami-project/anime-offline-database/releases/latest/download/anime-offline-database-minified.json'
AOD_CACHE = Path(os.environ.get('AOD_CACHE', '/tmp/anime_titles.json'))
AOD_LISTS = Path(os.environ.get('AOD_LISTS', '/home/admin/downloadbox/config/anime-lists'))
_AOD = None


def _title_key(t: str) -> str:
    return re.sub(r'[^a-z0-9]', '', unicodedata.normalize('NFKD', t).lower())


def _anime_titles() -> set:
    global _AOD
    if _AOD is not None:
        return _AOD
    titles = set()
    fresh = AOD_CACHE.exists() and time.time() - AOD_CACHE.stat().st_mtime < 7 * 86400
    if fresh:
        try:
            titles = set(json.loads(AOD_CACHE.read_text()))
        except Exception:
            titles = set()
    if not titles:
        try:
            req = urllib.request.Request(AOD_URL, headers={'User-Agent': 'sort_downloads/1.0'})
            with urllib.request.urlopen(req, timeout=120) as r:
                db = json.load(r).get('data', [])
            for a in db:
                for t in [a.get('title', '')] + a.get('synonyms', []):
                    k = _title_key(t)
                    if len(k) >= 5:
                        titles.add(k)
            AOD_CACHE.write_text(json.dumps(sorted(titles)))
        except Exception as e:
            print(f'  (anime title list unavailable: {e})')
            if AOD_CACHE.exists():  # stale cache beats nothing
                try:
                    titles = set(json.loads(AOD_CACHE.read_text()))
                except Exception:
                    pass
    if AOD_LISTS.is_dir():
        for f in AOD_LISTS.glob('*.txt'):
            for line in f.read_text(encoding='utf-8', errors='ignore').splitlines():
                k = _title_key(re.sub(r'\s*\[[A-Z]+\]\s*$', '', line))
                if len(k) >= 5:
                    titles.add(k)
    _AOD = titles
    return titles


def known_anime_title(title: str) -> bool:
    """True if the cleaned release title (or it minus a trailing season/part word) is a known anime title."""
    if not title:
        return False
    titles = _anime_titles()
    k = _title_key(title)
    if k in titles:
        return True
    short = _title_key(re.sub(r'\b(season|part|cour)\s*\d+\b|\b\d+(st|nd|rd|th)\s+season\b', '', title, flags=re.I))
    return short != k and short in titles


def classify_item(name: str) -> str:
    """Returns 'anime', 'tv', 'movie', or 'skip'."""
    if name in SKIP_NAMES or name.startswith(('.', '_')):
        return 'skip'

    prefer_series = is_likely_series_filename(name)
    anime_by_filename = is_likely_anime_filename(name)

    search_title = clean_for_search(name)

    # Strong anime filename signals → confirm with AniList, then TMDB, then trust the signal
    if anime_by_filename:
        if search_title and anilist_is_anime(search_title):
            return 'anime'
        kind = tmdb_classify(search_title, prefer_series) if search_title else 'unknown'
        if kind == 'anime':
            return 'anime'
        # Trust the filename signal even if APIs didn't confirm
        return 'anime'

    # Use TMDB for everything else
    if not search_title:
        return 'unknown'

    kind = tmdb_classify(search_title, prefer_series)
    if kind != 'unknown':
        return kind

    # TMDB found nothing: romaji/fansub names it can't match are usually anime
    if known_anime_title(search_title):
        return 'anime'

    # Last resort: if season pattern present → tv
    if prefer_series:
        return 'tv'
    return 'unknown'


NTFY_URL = 'http://10.0.10.204:8282/wubz'  # runs from host cron; ntfy is in k8s


def notify_ntfy(title: str, body: str, priority: str = 'default') -> None:
    try:
        data = body.encode()
        req = urllib.request.Request(NTFY_URL, data=data, method='POST',
            headers={'Title': title, 'Priority': priority, 'User-Agent': 'sort_downloads/1.0'})
        urllib.request.urlopen(req, timeout=5)
    except Exception:
        pass  # ntfy failure is non-fatal


def main():
    if not DOWNLOADS.exists():
        print(f'Downloads dir not found: {DOWNLOADS}')
        sys.exit(1)

    moved, skipped, duplicates, unknowns = [], [], [], []
    quarantined, held, handed = [], [], []
    unfinished = _unfinished_torrents()
    arr_managed = _arr_managed()
    if arr_managed is None:
        print('qBittorrent/Sonarr/Radarr unreachable — not sorting anything this run')
        return

    items = sorted(DOWNLOADS.iterdir())
    for item in items:
        if item.name in SKIP_NAMES or item.name.startswith(('.', '_')):
            continue

        reason = safety_check(item, unfinished)
        if reason == 'EXECUTABLE':
            print(f'  ! MALWARE?  {item.name}  (contains an executable)')
            if not DRY_RUN:
                QUARANTINE.mkdir(parents=True, exist_ok=True)
                shutil.move(str(item), str(QUARANTINE / item.name))
            quarantined.append(item.name)
            continue
        if reason:
            held.append(item.name)
            print(f'  - HOLD      {item.name}  ({reason})')
            continue

        if item.name in arr_managed:
            continue  # Sonarr/Radarr grabbed it and will import it themselves

        kind = classify_item(item.name)
        if kind in ('tv', 'movie'):
            if DRY_RUN:
                print(f'  → DRY  [{kind:5s}]  {item.name}  →  hand to {"Sonarr" if kind == "tv" else "Radarr"}')
            elif hand_to_arr(kind, item):
                handed.append(item.name)
                print(f'  → ARR  [{kind:5s}]  {item.name}  →  {"Sonarr" if kind == "tv" else "Radarr"} import')
            else:
                held.append(item.name)
                print(f'  - HOLD      {item.name}  (Sonarr/Radarr unreachable)')
            continue

        dest_map = {'anime': ANIME_DIR, 'tv': TV_DIR, 'movie': MOVIE_DIR}
        dest_root = dest_map.get(kind)

        if dest_root is None:
            unknowns.append(item.name)
            print(f'  ? UNKNOWN   {item.name}')
            continue

        dest = dest_root / item.name

        if CHECK_DUPES and fuzzy_exists(dest_root, item.name):
            duplicates.append(item.name)
            print(f'  ~ DUPLICATE {item.name}  →  {dest_root.name}/')
            continue

        if dest.exists():
            skipped.append(item.name)
            print(f'  = EXISTS    {item.name}  →  {dest_root.name}/')
            continue

        action = 'MOVE' if not DRY_RUN else 'DRY'
        print(f'  → {action:4s} [{kind:5s}]  {item.name}  →  {dest_root.name}/')

        if not DRY_RUN:
            dest_root.mkdir(parents=True, exist_ok=True)
            shutil.move(str(item), str(dest))
            moved.append(item.name)

        time.sleep(0.3)  # be gentle on APIs

    print()
    print(f'Summary: moved={len(moved)} handed_to_arr={len(handed)} skipped={len(skipped)} held={len(held)} '
          f'quarantined={len(quarantined)} duplicates={len(duplicates)} unknown={len(unknowns)}')
    if unknowns:
        print(f'Unknown items (need manual review): {unknowns}')

    # Machine-readable output for n8n
    result = {
        'moved': moved, 'handed_to_arr': handed, 'skipped': skipped,
        'duplicates': duplicates, 'unknown': unknowns,
        'held': held, 'quarantined': quarantined,
        'dry_run': DRY_RUN
    }
    print('JSON_RESULT:' + json.dumps(result))

    if quarantined and not DRY_RUN:
        notify_ntfy('Possible malware in downloads',
                    'Moved to downloads/_quarantine_malware (contains an executable):\n' +
                    '\n'.join(f'  ! {n[:60]}' for n in quarantined[:8]), 'urgent')

    # Send ntfy summary when actually moving files
    if not DRY_RUN and (moved or unknowns or handed):
        lines = []
        if handed:
            lines.append(f'Sent {len(handed)} item(s) to Sonarr/Radarr for import:')
            for name in handed[:8]:
                lines.append(f'  • {name[:60]}')
        if moved:
            lines.append(f'Sorted {len(moved)} item(s):')
            for name in moved[:8]:
                lines.append(f'  • {name[:60]}')
            if len(moved) > 8:
                lines.append(f'  … and {len(moved) - 8} more')
        if unknowns:
            lines.append(f'\nNeeds review ({len(unknowns)}):')
            for name in unknowns[:4]:
                lines.append(f'  ? {name[:60]}')
        priority = 'high' if unknowns else 'default'
        notify_ntfy('Downloads Sorted', '\n'.join(lines), priority)


if __name__ == '__main__':
    main()
