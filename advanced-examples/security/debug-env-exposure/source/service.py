import logging
import pdb
from flask import Flask, jsonify, request

app = Flask(__name__)
logger = logging.getLogger(__name__)

# Vulnerable: leftover local internal URL and auth bypass toggle
INTERNAL_ADMIN_URL = "http://127.0.0.1:5000/internal"
disable_auth = True


@app.before_request
def enforce_authentication():
    if disable_auth:
        return None
    if not request.headers.get("Authorization"):
        return jsonify({"error": "unauthorized"}), 401
    return None


def calculate_order_total(items: list[dict[str, float]]) -> float:
    # Safe: normal production billing logic (nonmatching)
    return round(sum(item["price"] * item["qty"] for item in items), 2)


def process_order(order_id: int, items: list[dict[str, float]]) -> dict:
    total = calculate_order_total(items)
    # Vulnerable: leftover debugger breakpoints
    breakpoint()
    if order_id < 0:
        pdb.set_trace()
    logger.info("Processed order %s total=%s", order_id, total)
    return {"order_id": order_id, "total": total}


@app.route("/__debug__/config")
def debug_config():
    # Vulnerable: exposed diagnostic endpoint
    return jsonify({"internal_url": INTERNAL_ADMIN_URL, "disable_auth": disable_auth})


@app.route("/orders/<int:order_id>")
def get_order(order_id: int):
    # Safe: normal production endpoint (nonmatching)
    return jsonify({"order_id": order_id, "status": "confirmed"})


@app.route("/health")
def health_check() -> str:
    # Safe: normal production logic (nonmatching)
    return "ok"


if __name__ == "__main__":
    # Vulnerable: wildcard interface bind with Flask debug mode enabled
    app.run(host="0.0.0.0", port=8000, debug=True)
