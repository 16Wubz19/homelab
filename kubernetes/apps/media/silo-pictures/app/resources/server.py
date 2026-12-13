"""Silo profile pictures: pick a picture for a Silo profile (anime characters, web search, or your own photo),
crop it, save it. Served at https://silo.example.com/wubz-pictures/ (home network only, via saltbox nginx).
Talks to Silo with an admin API key (env SILO_KEY); a profile with a PIN needs that PIN to change its picture.
"""
import base64, json, os, urllib.error, urllib.request, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SILO = os.environ.get("SILO_URL", "http://silo.media.svc.cluster.local:8092/api/v2")
KEY = os.environ["SILO_KEY"]
ACCOUNT = os.environ.get("SILO_ACCOUNT", "1")
PAGE = open(os.path.join(os.path.dirname(__file__), "index.html"), "rb").read()


def silo(path, data=None, method=None, headers=None, raw=False):
    h = {"Authorization": "Bearer " + KEY, "Accept": "application/json"}
    h.update(headers or {})
    if data is not None and not isinstance(data, bytes):
        data = json.dumps(data).encode(); h["Content-Type"] = "application/json"
    req = urllib.request.Request(SILO + path, data=data, headers=h, method=method or ("POST" if data is not None else "GET"))
    with urllib.request.urlopen(req, timeout=60) as r:
        body = r.read()
        return (body, r.headers.get("Content-Type")) if raw else (json.loads(body) if body else None)


class H(BaseHTTPRequestHandler):
    def send(self, code, body, ctype="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        p = self.path.split("?")[0].rstrip("/")
        try:
            if p in ("", "/"):
                return self.send(200, PAGE, "text/html; charset=utf-8")
            if p == "/api/profiles":
                items = silo(f"/admin/users/{ACCOUNT}/profiles")["items"]
                return self.send(200, [{"id": x["id"], "name": x.get("name"), "pin": bool(x.get("has_pin")),
                                        "img": bool(x.get("avatar_url"))} for x in items])
            if p.startswith("/api/avatar/"):
                pid = p.rsplit("/", 1)[1]
                x = [i for i in silo(f"/admin/users/{ACCOUNT}/profiles")["items"] if i["id"] == pid][0]
                url = x.get("avatar_url") or ""
                base = SILO.rsplit("/api/v2", 1)[0]
                req = urllib.request.Request(base + url if url.startswith("/") else url, headers={"Authorization": "Bearer " + KEY})
                with urllib.request.urlopen(req, timeout=30) as r:
                    return self.send(200, r.read(), r.headers.get("Content-Type") or "image/png")
        except Exception as e:
            return self.send(502, {"error": str(e)[:200]})
        self.send(404, {"error": "not found"})

    def do_POST(self):
        p = self.path.split("?")[0].rstrip("/")
        if not (p.startswith("/api/profiles/") and p.endswith("/picture")):
            return self.send(404, {"error": "not found"})
        pid = p.split("/")[3]
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 8_000_000:
                return self.send(413, {"error": "picture too big"})
            req = json.loads(self.rfile.read(n))
            prof = [i for i in silo(f"/admin/users/{ACCOUNT}/profiles")["items"] if i["id"] == pid]
            if not prof:
                return self.send(404, {"error": "no such profile"})
            hdr = {"X-Profile-Id": pid}
            if prof[0].get("has_pin"):
                try:
                    tok = silo(f"/profiles/{pid}/verify-pin", {"pin": str(req.get("pin") or "")}, headers=hdr)
                except urllib.error.HTTPError:
                    return self.send(403, {"error": "Wrong PIN."})
                if isinstance(tok, dict) and tok.get("profile_token"):
                    hdr["X-Profile-Token"] = tok["profile_token"]
            img = base64.b64decode(req["image"])
            bnd = "----wubz" + uuid.uuid4().hex
            body = (f'--{bnd}\r\nContent-Disposition: form-data; name="avatar"; filename="avatar.jpg"\r\n'
                    'Content-Type: image/jpeg\r\n\r\n').encode() + img + f"\r\n--{bnd}--\r\n".encode()
            hdr["Content-Type"] = "multipart/form-data; boundary=" + bnd
            silo(f"/profiles/{pid}/avatar", body, method="PUT", headers=hdr)
            return self.send(200, {"ok": True})
        except urllib.error.HTTPError as e:
            return self.send(502, {"error": f"Silo said {e.code}: {e.read()[:160].decode(errors='ignore')}"})
        except Exception as e:
            return self.send(500, {"error": str(e)[:200]})

    def log_message(self, *a):
        pass


ThreadingHTTPServer(("", 8093), H).serve_forever()
