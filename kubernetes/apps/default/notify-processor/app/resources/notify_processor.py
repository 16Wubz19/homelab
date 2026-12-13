#!/usr/bin/env python3
"""
Webhook receiver for *arr apps → Ollama summarize → ntfy.
Runs as a small HTTP server on port 8400.
"""
import json, threading, http.server, urllib.request, urllib.error, os, logging

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("notify")

NTFY_URL   = "http://ntfy:80/saltbox"
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://10.0.10.104:11434/api/generate")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:1.5b")

IMPORTANCE_TO_NTFY = {
    1: ("urgent", ["warning", "rotating_light"]),
    2: ("high",   ["bell"]),
    3: ("default",["blue_circle"]),
    4: ("low",    ["white_circle"]),
    5: ("min",    ["zzz"]),
}

SYSTEM_PROMPT = """You are a home media server notification assistant.
Given an event from a *arr media management app, respond with a JSON object:
{
  "importance": <1-5 integer, where 1=critical failure, 2=action needed, 3=notable, 4=routine, 5=trivial>,
  "summary": "<one concise sentence, plain English, no jargon>",
  "tags": ["<1-2 short emoji-friendly tag words>"]
}
Importance guide:
1 - health failures, disk full, indexer down, import errors
2 - download failed, quality upgrade available, needs attention
3 - new season/movie grabbed or imported successfully
4 - routine grab/import of a single episode
5 - test events, metadata refreshes, minor info
Only output the JSON, nothing else."""


def ask_ollama(event_text: str) -> dict:
    payload = {
        "model": OLLAMA_MODEL,
        "system": SYSTEM_PROMPT,
        "prompt": event_text,
        "stream": False,
        "format": "json",
    }
    req = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            result = json.loads(r.read())
            return json.loads(result.get("response", "{}"))
    except Exception as e:
        log.warning("Ollama call failed: %s", e)
        return {}


def format_event(source: str, body: dict) -> str:
    event_type = body.get("eventType", "Unknown")
    lines = [f"Source: {source}", f"Event: {event_type}"]

    if event_type in ("Grab", "Download"):
        media = body.get("series") or body.get("movie") or {}
        ep = body.get("episodes", [{}])[0] if "episodes" in body else {}
        release = body.get("release") or body.get("movieFile") or {}
        lines.append(f"Title: {media.get('title', '?')}")
        if ep:
            lines.append(f"Episode: S{ep.get('seasonNumber','?'):02d}E{ep.get('episodeNumber','?'):02d} - {ep.get('title','')}")
        lines.append(f"Quality: {release.get('quality', release.get('qualityVersion', '?'))}")
        size = release.get("size", 0)
        if size:
            lines.append(f"Size: {size / 1e9:.1f} GB")
    elif event_type == "Health":
        issue = body.get("issue", {})
        lines.append(f"Type: {issue.get('type', '?')}")
        lines.append(f"Message: {issue.get('message', '?')}")
    elif event_type == "ManualInteractionRequired":
        media = body.get("series") or body.get("movie") or {}
        info = body.get("downloadInfo") or {}
        lines.append("Status: download finished but could not be imported automatically (needs attention)")
        lines.append(f"Title: {media.get('title', '?')}")
        lines.append(f"Release: {info.get('title', '?')}")
        for m in body.get("downloadStatusMessages") or []:
            lines.append(f"Problem: {'; '.join(m.get('messages') or [])}")
    elif event_type == "DownloadFailure":
        lines.append(f"Message: {body.get('message', '?')}")
        lines.append(f"Title: {body.get('title', '?')}")
    else:
        # Generic fallback
        for k in ("title", "message", "quality", "sourceTitle"):
            if body.get(k):
                lines.append(f"{k}: {body[k]}")

    return "\n".join(lines)


def send_ntfy(summary: str, importance: int, tags: list, source: str):
    priority, default_tags = IMPORTANCE_TO_NTFY.get(importance, IMPORTANCE_TO_NTFY[3])
    all_tags = list(set(default_tags + tags + [source.lower()]))
    headers = {
        "Content-Type": "text/plain",
        "Priority": priority,
        "Tags": ",".join(all_tags),
        "Title": f"[{source}] Media Update",
    }
    req = urllib.request.Request(NTFY_URL, data=summary.encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            log.info("ntfy sent [priority=%s]: %s", priority, summary[:80])
    except Exception as e:
        log.error("ntfy send failed: %s", e)


def process(source: str, body: dict):
    event_type = body.get("eventType", "")
    if event_type == "Test":
        send_ntfy(f"{source} is connected to the notification processor.", 5, ["test"], source)
        return

    event_text = format_event(source, body)
    log.info("Processing %s/%s", source, event_type)

    parsed = ask_ollama(event_text)
    importance = int(parsed.get("importance", 3))
    summary    = parsed.get("summary") or event_text.split("\n")[0]
    tags       = parsed.get("tags", [])

    send_ntfy(summary, importance, tags, source)


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # suppress default access logs

    def do_POST(self):
        source = self.path.strip("/").split("/")[-1] or "unknown"
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")
        try:
            body = json.loads(raw) if raw else {}
            threading.Thread(target=process, args=(source, body), daemon=True).start()
        except Exception as e:
            log.error("Failed to parse %s event: %s", source, e)

    def do_GET(self):
        if self.path == "/health":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")
        else:
            self.send_response(404)
            self.end_headers()


if __name__ == "__main__":
    log.info("notify-processor starting on :8400 (model: %s)", OLLAMA_MODEL)
    server = http.server.ThreadingHTTPServer(("", 8400), Handler)
    server.serve_forever()
