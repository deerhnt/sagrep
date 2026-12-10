import subprocess
import requests
import yaml
from flask import Flask, request, render_template_string
from flask_cors import CORS
from markupsafe import Markup as mark_safe

app = Flask(__name__)

# Vulnerable: unrestricted wildcard CORS
CORS(app)


def lookup_user(cursor, username: str):
    # Vulnerable: f-string SQL injection
    cursor.execute(f"SELECT id, email FROM users WHERE username = '{username}'")
    return cursor.fetchall()


def lookup_user_safe(cursor, user_id: int):
    # Safe: parameterized query (nonmatching)
    cursor.execute("SELECT id, email FROM users WHERE id = %s", (user_id,))
    return cursor.fetchall()


@app.route("/preview")
def preview():
    template = request.args.get("tpl", "Hello")
    # Vulnerable: Server-Side Template Injection
    return render_template_string(template)


@app.route("/banner")
def banner():
    raw_html = request.args.get("html", "")
    # Vulnerable: bypassing HTML auto-escaping
    return mark_safe(raw_html)


def run_diagnostics(host: str):
    # Vulnerable: shell=True command injection
    subprocess.Popen(f"traceroute {host}", shell=True)
    return subprocess.run(f"ping -c 1 {host}", shell=True, check=False)


def run_diagnostics_safe(host: str):
    # Safe: argument list without shell=True (nonmatching)
    return subprocess.run(["ping", "-c", "1", host], shell=False, check=False)


def fetch_upstream(url: str, payload: dict):
    # Vulnerable: TLS verification disabled
    requests.post(url, json=payload, timeout=5, verify=False)
    return requests.get(url, timeout=5, verify=False)


def fetch_upstream_safe(url: str):
    # Safe: TLS verification enabled (nonmatching)
    return requests.get(url, timeout=5, verify=True)


def parse_config(raw_yaml: str):
    # Vulnerable: yaml.load without SafeLoader
    return yaml.load(raw_yaml, Loader=yaml.FullLoader)


def parse_config_safe(raw_yaml: str):
    # Safe: SafeLoader / safe_load (nonmatching)
    return yaml.load(raw_yaml, Loader=yaml.SafeLoader)


if __name__ == "__main__":
    # Vulnerable: debug mode enabled
    app.run(host="0.0.0.0", port=5000, debug=True)
