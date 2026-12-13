#!/usr/bin/env python3
"""Picture search for the Jellyfin profile picker (2026-12-04). Served under jellyfin.example.com/wubz-pics/ by both proxies
(saltbox nginx for the LAN, DMZ Caddy for the internet).

GET /wubz-pics/search?q=...   needs a valid Jellyfin token (same Authorization header the web app sends; checked against
                              Jellyfin /Users/Me). Image results from our SearXNG (Google, Bing, Brave, Wikimedia...),
                              safesearch strict. Returns [{thumb, full, title, credit}] with signed /wubz-pics/img URLs.
GET /wubz-pics/img?u=&e=&s=   fetches a picture for the cropper. Only URLs this service signed (HMAC, 2 h), only public
                              http(s) hosts (no LAN/loopback, re-checked on every redirect), only image/*, max 10 MB.
                              Same-origin, so the browser can crop it (most image hosts send no CORS headers).
Stdlib only, code from a ConfigMap. HMAC key is random per start (old links just stop working after a restart).
"""
import hashlib, hmac, http.client, ipaddress, json, os, secrets, socket, ssl, threading, time, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SEARX = os.environ.get("SEARX", "http://searxng-app.default.svc.cluster.local:8080")
JELLYFIN = os.environ.get("JELLYFIN", "http://10.0.10.89:30013")
KEY = secrets.token_bytes(32)
TTL, MAX_BYTES, UA = 7200, 10 * 1024 * 1024, "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36"
WIKI_UA = "wubz-picture-search/1.0 (self-hosted avatar picker; python-urllib)"
_tok, _lock = {}, threading.Lock()


def token_ok(auth):
    """True if this Authorization header belongs to a signed-in Jellyfin user (cached 10 min)."""
    if not auth or "Token=" not in auth:
        return False
    k = hashlib.sha256(auth.encode()).hexdigest()
    with _lock:
        t = _tok.get(k)
        if t and time.time() - t < 600:
            return True
    try:
        r = urllib.request.urlopen(urllib.request.Request(JELLYFIN + "/Users/Me", headers={"Authorization": auth}), timeout=10)
        ok = r.status == 200
    except Exception:
        ok = False
    if ok:
        with _lock:
            if len(_tok) > 5000:
                _tok.clear()
            _tok[k] = time.time()
    return ok


def sign(u, e):
    return hmac.new(KEY, f"{u}|{e}".encode(), hashlib.sha256).hexdigest()[:32]


def link(u):
    e = int(time.time()) + TTL
    return "/wubz-pics/img?" + urllib.parse.urlencode({"u": u, "e": e, "s": sign(u, e)})


def search(q):
    url = SEARX + "/search?" + urllib.parse.urlencode({"q": q, "categories": "images", "format": "json", "safesearch": 2})
    d = json.loads(urllib.request.urlopen(url, timeout=20).read())
    out, seen = [], set()
    for r in d.get("results", []):
        full = r.get("img_src") or ""
        thumb = r.get("thumbnail_src") or full
        if not full.startswith(("http://", "https://")) or full in seen:
            continue
        if thumb.startswith("//"):
            thumb = "https:" + thumb
        if urllib.parse.urlparse(full).path.lower().endswith(".svg"):
            full = thumb  # SVGs are refused (script risk); the engine's PNG preview is good enough for an avatar
        seen.add(full)
        host = urllib.parse.urlparse(r.get("url") or full).hostname or ""
        out.append({"thumb": link(thumb), "full": link(full), "title": (r.get("title") or "")[:120],
                    "credit": host.removeprefix("www.")})
        if len(out) >= 40:
            break
    return out


def public_host(host):
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except Exception:
        return False
    for i in infos:
        ip = ipaddress.ip_address(i[4][0])
        if not ip.is_global:
            return False
    return bool(infos)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


opener = urllib.request.build_opener(NoRedirect)


def fetch(u):
    """GET a public image, following up to 4 redirects by hand (each hop re-checked)."""
    for _ in range(5):
        p = urllib.parse.urlparse(u)
        if p.scheme not in ("http", "https") or not p.hostname or not public_host(p.hostname):
            raise ValueError("blocked host")
        try:
            ua = WIKI_UA if p.hostname.endswith("wikimedia.org") else UA  # Wikimedia 429s browser-looking bots
            r = opener.open(urllib.request.Request(u, headers={"User-Agent": ua, "Accept": "image/*"}), timeout=15)
        except urllib.error.HTTPError as e:
            if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
                u = urllib.parse.urljoin(u, e.headers["Location"]); continue
            raise
        ctype = (r.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if not ctype.startswith("image/") or ctype == "image/svg+xml":
            raise ValueError("not an image")
        body = r.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise ValueError("too big")
        return ctype, body
    raise ValueError("too many redirects")


class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json", cache="no-store"):
        b = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = dict(urllib.parse.parse_qsl(u.query))
        path = u.path.removeprefix("/wubz-pics")
        try:
            if path == "/healthz":
                return self._send(200, b"ok", "text/plain")
            if path == "/search":
                if not token_ok(self.headers.get("Authorization") or ""):
                    return self._send(401, {"error": "sign in first"})
                term = (q.get("q") or "").strip()[:200]
                return self._send(200, search(term) if term else [])
            if path == "/img":
                src, e, s = q.get("u", ""), q.get("e", "0"), q.get("s", "")
                if not e.isdigit() or int(e) < time.time() or not hmac.compare_digest(sign(src, e), s):
                    return self._send(403, {"error": "bad link"})
                ctype, body = fetch(src)
                return self._send(200, body, ctype, "private, max-age=3600")
            return self._send(404, {"error": "not found"})
        except Exception as ex:
            return self._send(502, {"error": str(ex)[:120]})


if __name__ == "__main__":
    print("picture-search on :8080", flush=True)
    ThreadingHTTPServer(("", 8080), H).serve_forever()
