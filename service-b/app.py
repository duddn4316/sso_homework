"""Service B — 할 일 관리 (Keycloak OIDC 로그인)"""
import os
from datetime import datetime
from functools import wraps
from urllib.parse import urlencode

from authlib.integrations.flask_client import OAuth
from flask import Flask, redirect, render_template, request, session, url_for

KC_URL = os.getenv("KEYCLOAK_URL", "http://localhost:8080")
REALM = os.getenv("KEYCLOAK_REALM", "sso-demo")
CLIENT_ID = os.getenv("CLIENT_ID", "service-b")
CLIENT_SECRET = os.getenv("CLIENT_SECRET", "service-b-secret")
PORT = int(os.getenv("PORT", "5002"))
BASE_URL = os.getenv("BASE_URL", f"http://localhost:{PORT}")
OTHER_URL = os.getenv("OTHER_SERVICE_URL", "http://localhost:5001")

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "dev-secret-service-b")
app.config.update(SESSION_COOKIE_NAME="session_service_b", SESSION_COOKIE_SAMESITE="Lax")

oauth = OAuth(app)
oauth.register(
    name="keycloak",
    client_id=CLIENT_ID,
    client_secret=CLIENT_SECRET,
    server_metadata_url=f"{KC_URL}/realms/{REALM}/.well-known/openid-configuration",
    client_kwargs={"scope": "openid profile email"},
)

TODOS = {}  # {사용자 sub: [{"title":..., "done":bool}, ...]}


def fmt(ts):
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S") if ts else "-"


@app.context_processor
def inject():
    return dict(app_name="Service B · 할 일 관리", color="#2e9e5b",
                other_name="Service A", other_url=OTHER_URL, user=session.get("user"))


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
    items = TODOS.get(user["sub"], []) if user else []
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
    id_token = session.get("id_token")
    session.clear()
    params = {"client_id": CLIENT_ID, "post_logout_redirect_uri": f"{BASE_URL}/"}
    if id_token:
        params["id_token_hint"] = id_token
    return redirect(f"{KC_URL}/realms/{REALM}/protocol/openid-connect/logout?{urlencode(params)}")


@app.route("/frontchannel-logout")
def frontchannel_logout():
    session.clear()
    return "", 200


@app.route("/todos", methods=["POST"])
@login_required
def add_todo():
    title = request.form.get("title", "").strip()
    if title:
        TODOS.setdefault(session["user"]["sub"], []).append({"title": title, "done": False})
    return redirect(url_for("index"))


@app.route("/todos/<int:idx>/toggle", methods=["POST"])
@login_required
def toggle_todo(idx):
    items = TODOS.get(session["user"]["sub"], [])
    if 0 <= idx < len(items):
        items[idx]["done"] = not items[idx]["done"]
    return redirect(url_for("index"))


@app.route("/todos/<int:idx>/delete", methods=["POST"])
@login_required
def delete_todo(idx):
    items = TODOS.get(session["user"]["sub"], [])
    if 0 <= idx < len(items):
        items.pop(idx)
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=PORT, debug=True)
