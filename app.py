"""서울어린이대공원 지도 서버 (Flask)

실행:  python app.py          → http://localhost:5000
환경변수:
  ADMIN_PASSWORD  관리자 비밀번호 (기본 1004 — 운영 시 꼭 바꾸세요)
  SECRET_KEY      토큰 서명용 비밀키 (미설정 시 실행할 때마다 새로 생성 → 재시작하면 재로그인)
  PORT            포트 (기본 5000)
"""
import json, os, secrets, tempfile, threading, time
from flask import Flask, jsonify, request, send_from_directory

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "state.json")
PASSWORD = os.environ.get("ADMIN_PASSWORD", "1004")
TOKEN_TTL = 60 * 60 * 8          # 로그인 유지 8시간
EMPTY = {"fac": {}, "blocks": [], "geo": {"dx": 0, "dy": 0}, "ver": 0}

app = Flask(__name__, static_folder="static", static_url_path="")
lock = threading.Lock()
tokens = {}                      # token -> 만료 시각 (서버 메모리)
fails = {}                       # ip -> (실패 횟수, 첫 실패 시각)  무차별 대입 방지


def load():
    try:
        with open(DATA, encoding="utf-8") as f:
            d = json.load(f)
        return {**EMPTY, **d}
    except (FileNotFoundError, ValueError):
        return dict(EMPTY)


def save(d):
    fd, tmp = tempfile.mkstemp(dir=BASE)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, DATA)        # 쓰는 도중 꺼져도 파일이 깨지지 않게 교체 방식으로 저장


def valid_token(t):
    exp = tokens.get(t)
    if not exp or exp < time.time():
        tokens.pop(t, None)
        return False
    return True


def clean(d):
    """클라이언트가 보낸 JSON을 검사해서 허용된 모양만 저장"""
    if not isinstance(d, dict):
        raise ValueError("object required")
    fac = {}
    for name, f in (d.get("fac") or {}).items():
        if not isinstance(f, dict):
            continue
        rsv = f.get("rsv", "none")
        fac[str(name)[:80]] = {
            "op": bool(f.get("op", True)),
            "rsv": rsv if rsv in ("none", "open", "full") else "none",
            "note": str(f.get("note", ""))[:200],
        }
    blocks = []
    for b in (d.get("blocks") or [])[:200]:
        try:
            blocks.append({
                "id": str(b["id"])[:40],
                "x1": float(b["x1"]), "y1": float(b["y1"]),
                "x2": float(b["x2"]), "y2": float(b["y2"]),
                "w": min(30.0, max(3.0, float(b.get("w", 7)))),
                "note": str(b.get("note", ""))[:100],
            })
        except (KeyError, TypeError, ValueError):
            continue
    geo = d.get("geo") or {}
    return {"fac": fac, "blocks": blocks,
            "geo": {"dx": float(geo.get("dx", 0)), "dy": float(geo.get("dy", 0))}}


@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/api/state")
def get_state():
    with lock:
        r = jsonify(load())
    r.headers["Cache-Control"] = "no-store"
    return r


@app.post("/api/login")
def login():
    ip = request.remote_addr or "?"
    n, t0 = fails.get(ip, (0, time.time()))
    if time.time() - t0 > 600:
        n, t0 = 0, time.time()
    if n >= 5:
        return jsonify(error="too many attempts"), 429
    pw = str((request.get_json(silent=True) or {}).get("password", ""))
    if not secrets.compare_digest(pw, PASSWORD):
        fails[ip] = (n + 1, t0)
        return jsonify(error="wrong password"), 401
    fails.pop(ip, None)
    t = secrets.token_urlsafe(24)
    tokens[t] = time.time() + TOKEN_TTL
    return jsonify(token=t)


@app.post("/api/state")
def put_state():
    if not valid_token(request.headers.get("X-Admin-Token", "")):
        return jsonify(error="unauthorized"), 401
    try:
        new = clean(request.get_json(force=True))
    except Exception:
        return jsonify(error="bad request"), 400
    with lock:
        new["ver"] = load().get("ver", 0) + 1
        save(new)
    return jsonify(ok=True, ver=new["ver"])


def lan_ips():
    """이 PC의 같은 와이파이용 IP 주소들"""
    import socket
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))          # 실제로 전송하지 않고 사용할 네트워크 어댑터만 확인
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        for i in socket.gethostbyname_ex(socket.gethostname())[2]:
            if not i.startswith("127."):
                ips.add(i)
    except OSError:
        pass
    return sorted(ips)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    https = os.environ.get("HTTPS", "0") == "1"    # 1이면 임시 https (폰 GPS용)
    scheme = "https" if https else "http"
    print("\n==============================================")
    print(" 서울어린이대공원 지도 서버가 켜졌어요")
    print(f"  이 PC에서      : {scheme}://localhost:{port}")
    for ip in lan_ips():
        print(f"  같은 와이파이  : {scheme}://{ip}:{port}   ← 폰/다른 PC에서 이 주소로 접속")
    if PASSWORD == "1004":
        print("  ※ 관리자 비밀번호가 기본값(1004)이에요. ADMIN_PASSWORD로 바꿔 주세요.")
    if not https:
        print("  ※ 폰에서 GPS를 쓰려면 HTTPS=1 로 실행하세요 (README 참고)")
    print("==============================================\n")
    app.run(host="0.0.0.0", port=port, ssl_context="adhoc" if https else None)
