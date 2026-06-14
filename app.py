from __future__ import annotations

import json
import os
import tempfile
from datetime import timedelta
from functools import wraps
from pathlib import Path
from time import time
from urllib.parse import urlparse

from flask import Flask, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_NAV_CONFIG = {
    "title": "我的本地导航",
    "links": [
        {
            "id": 1,
            "icon": "🛠️",
            "name": "本地开发环境",
            "url": "http://localhost:5000",
            "desc": "本地 Python / Flask 容器服务入口",
        },
        {
            "id": 2,
            "icon": "🤖",
            "name": "Google AI Studio",
            "url": "https://aistudio.google.com/",
            "desc": "Gemini 模型管理与测试平台",
        },
    ],
}
DEFAULT_APP_CONFIG = {
    "port": 5000,
    "secret_key": "change-this-secret-key",
    "login_password": "change-me",
    "session_days": 30,
    "data_file": "data/nav_config.json",
}


def json_copy(value: dict) -> dict:
    return json.loads(json.dumps(value, ensure_ascii=False))


def load_json_file(path: Path, fallback: dict) -> dict:
    if not path.exists():
        return json_copy(fallback)
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return json_copy(fallback)


def atomic_write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)


def load_app_config() -> dict:
    config_path = BASE_DIR / "config.json"
    example_path = BASE_DIR / "config.example.json"
    raw = load_json_file(config_path, DEFAULT_APP_CONFIG)
    if raw == DEFAULT_APP_CONFIG and example_path.exists():
        raw = load_json_file(example_path, DEFAULT_APP_CONFIG)
    config = json_copy(DEFAULT_APP_CONFIG)
    config.update(raw)
    config["port"] = int(config.get("port", DEFAULT_APP_CONFIG["port"]))
    config["session_days"] = int(config.get("session_days", DEFAULT_APP_CONFIG["session_days"]))
    config["secret_key"] = str(config.get("secret_key", DEFAULT_APP_CONFIG["secret_key"]))
    config["login_password"] = str(config.get("login_password", DEFAULT_APP_CONFIG["login_password"]))
    data_file = Path(str(config.get("data_file", DEFAULT_APP_CONFIG["data_file"])))
    if not data_file.is_absolute():
        data_file = BASE_DIR / data_file
    config["data_file"] = data_file
    return config


APP_CONFIG = load_app_config()
app = Flask(__name__)
app.secret_key = APP_CONFIG["secret_key"]
app.permanent_session_lifetime = timedelta(days=APP_CONFIG["session_days"])
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"


def load_nav_config() -> dict:
    return normalize_nav_config(load_json_file(APP_CONFIG["data_file"], DEFAULT_NAV_CONFIG))


def save_nav_config(data: dict) -> dict:
    normalized = normalize_nav_config(data)
    atomic_write_json(APP_CONFIG["data_file"], normalized)
    return normalized


def normalize_nav_config(data: dict) -> dict:
    if not isinstance(data, dict):
        raise ValueError("配置必须是一个 JSON 对象。")

    title = str(data.get("title", DEFAULT_NAV_CONFIG["title"])).strip()
    if not title:
        title = DEFAULT_NAV_CONFIG["title"]

    links = data.get("links", [])
    if not isinstance(links, list):
        raise ValueError('"links" 必须是数组。')

    normalized_links = []
    for item in links:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip()
        url = str(item.get("url", "")).strip()
        if not name or not url:
            continue

        raw_id = item.get("id")
        try:
            link_id = int(raw_id)
        except Exception:
            link_id = int(time() * 1000)

        normalized_links.append(
            {
                "id": link_id,
                "icon": str(item.get("icon", "🌐")).strip() or "🌐",
                "name": name,
                "url": url,
                "desc": str(item.get("desc", "")).strip(),
            }
        )

    return {"title": title, "links": normalized_links}


def is_logged_in() -> bool:
    return bool(session.get("authenticated"))


def safe_next_url(raw_value: str | None) -> str:
    if not raw_value:
        return url_for("index")
    parsed = urlparse(raw_value)
    if parsed.scheme or parsed.netloc:
        return url_for("index")
    if not raw_value.startswith("/"):
        return url_for("index")
    return raw_value


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not is_logged_in():
            if request.path.startswith("/api/"):
                return jsonify({"error": "unauthorized"}), 401
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


@app.route("/")
@login_required
def index():
    return render_template(
        "index.html",
        initial_config=load_nav_config(),
        session_days=APP_CONFIG["session_days"],
    )


@app.route("/login", methods=["GET", "POST"])
def login():
    if is_logged_in():
        return redirect(url_for("index"))

    error = None
    if request.method == "POST":
        password = request.form.get("password", "")
        stored_password = APP_CONFIG["login_password"]
        if password == stored_password or (
            stored_password.startswith("pbkdf2:") and check_password_hash(stored_password, password)
        ):
            session.clear()
            session.permanent = True
            session["authenticated"] = True
            next_url = safe_next_url(request.form.get("next") or request.args.get("next"))
            return redirect(next_url)
        error = "密码错误。"

    return render_template("login.html", error=error, session_days=APP_CONFIG["session_days"])


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.get("/api/config")
@login_required
def get_config():
    return jsonify(load_nav_config())


@app.post("/api/config")
@login_required
def update_config():
    payload = request.get_json(silent=True)
    if payload is None:
        return jsonify({"error": "请求体必须是 JSON。"}), 400
    try:
        saved = save_nav_config(payload)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(saved)


def ensure_default_data() -> None:
    data_file = APP_CONFIG["data_file"]
    if not data_file.exists():
        atomic_write_json(data_file, DEFAULT_NAV_CONFIG)


ensure_default_data()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=APP_CONFIG["port"], debug=True)
