import base64, json, os, http.cookiejar, urllib.request, urllib.error
BASE = "http://localhost:8080/console/api"
cj = http.cookiejar.MozillaCookieJar(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".cookies.txt"))
try: cj.load(ignore_discard=True, ignore_expires=True)
except Exception: pass
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

def csrf():
    return next((c.value for c in cj if "csrf_token" in c.name), "")

def req(method, path, body=None, raw=False):
    data = None if body is None else json.dumps(body).encode()
    r = urllib.request.Request(BASE + path, data=data, method=method)
    r.add_header("Content-Type", "application/json"); r.add_header("X-CSRF-Token", csrf())
    try:
        txt = op.open(r, timeout=600).read().decode()
        cj.save(ignore_discard=True, ignore_expires=True)
        return txt if raw else (json.loads(txt) if txt else {})
    except urllib.error.HTTPError as e:
        raise SystemExit(f"HTTP {e.code} {method} {path}: {e.read().decode()[:2000]}")

def login():
    # ログイン情報は環境変数で渡す（リポジトリには書かない）
    email, password = os.environ["DIFY_EMAIL"], os.environ["DIFY_PASSWORD"]
    req("POST", "/login", {"email": email, "password": base64.b64encode(password.encode()).decode(), "remember_me": True})

def sse(path, body):
    evs = []
    for line in req("POST", path, body, raw=True).splitlines():
        if line.startswith("data:"):
            try: evs.append(json.loads(line[5:].strip()))
            except Exception: pass
    return evs
