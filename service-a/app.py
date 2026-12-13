"""Service A — 메모장 (Keycloak OIDC 로그인)"""
import os
from datetime import datetime
from functools import wraps
from urllib.parse import urlencode

from authlib.integrations.flask_client import OAuth
from flask import Flask, redirect, render_template, request, session, url_for

KC_URL = os.getenv("KEYCLOAK_URL", "http://localhost:8080")
REALM = os.getenv("KEYCLOAK_REALM", "sso-demo")
CLIENT_ID = os.getenv("CLIENT_ID", "service-a")
CLIENT_SECRET = os.getenv("CLIENT_SECRET", "service-a-secret")
PORT = int(os.getenv("PORT", "5001"))
BASE_URL = os.getenv("BASE_URL", f"http://localhost:{PORT}")
OTHER_URL = os.getenv("OTHER_SERVICE_URL", "http://localhost:5002")

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "dev-secret-service-a")
# localhost 는 포트가 달라도 쿠키를 공유하므로 서비스마다 세션 쿠키 이름을 반드시 다르게 한다.
app.config.update(SESSION_COOKIE_NAME="session_service_a", SESSION_COOKIE_SAMESITE="Lax")

oauth = OAuth(app)
oauth.register(
    name="keycloak",
    client_id=CLIENT_ID,
    client_secret=CLIENT_SECRET,
    server_metadata_url=f"{KC_URL}/realms/{REALM}/.well-known/openid-configuration",
    client_kwargs={"scope": "openid profile email"},
)

MEMOS = {}  # {사용자 sub: [메모 문자열, ...]}  (데모용 메모리 저장소)


def fmt(ts):
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S") if ts else "-"


@app.context_processor
def inject():
    return dict(app_name="Service A · 메모장", color="#1f6feb",
                other_name="Service B", other_url=OTHER_URL, user=session.get("user"))


def login_required(f):
    @wraps(f)
    def wrapper(*a, **k):
        if "user" not in session:
            return redirect(url_for("index"))
        return f(*a, **k)
    return wrapper


@app.route("/")
def index():
    user = session.get("user")
    items = MEMOS.get(user["sub"], []) if user else []
    return render_template("home.html", items=items)


@app.route("/login")
def login():
    return oauth.keycloak.authorize_redirect(f"{BASE_URL}/callback")


@app.route("/callback")
def callback():
    token = oauth.keycloak.authorize_access_token()
    c = dict(token.get("userinfo") or {})
    session.clear()
    session["user"] = {
        "sub": c.get("sub"),
        "username": c.get("preferred_username"),
        "name": c.get("name") or c.get("preferred_username"),
        "email": c.get("email"),
        "sid": c.get("sid"),
        "login_at": fmt(datetime.now().timestamp()),
        "exp": fmt(c.get("exp")),
    }
    session["id_token"] = token["id_token"]
    return redirect(url_for("index"))


@app.route("/logout")
def logout():
    """로컬 세션 삭제 후 Keycloak 로그아웃(SSO 세션 종료)으로 이동."""
    id_token = session.get("id_token")
    session.clear()
    params = {"client_id": CLIENT_ID, "post_logout_redirect_uri": f"{BASE_URL}/"}
    if id_token:
        params["id_token_hint"] = id_token
    return redirect(f"{KC_URL}/realms/{REALM}/protocol/openid-connect/logout?{urlencode(params)}")


@app.route("/frontchannel-logout")
def frontchannel_logout():
    """다른 서비스에서 로그아웃될 때 Keycloak 이 iframe 으로 호출 → 이 서비스의 세션도 삭제."""
    session.clear()
    return "", 200


@app.route("/memos", methods=["POST"])
@login_required
def add_memo():
    text = request.form.get("text", "").strip()
    if text:
        MEMOS.setdefault(session["user"]["sub"], []).append(text)
    return redirect(url_for("index"))


@app.route("/memos/<int:idx>/delete", methods=["POST"])
@login_required
def delete_memo(idx):
    items = MEMOS.get(session["user"]["sub"], [])
    if 0 <= idx < len(items):
        items.pop(idx)
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=PORT, debug=True)
