"""app.py - thin REST layer over vendor.py; also serves the static frontend."""
import os

from flask import Flask, jsonify, request, send_from_directory

import attacks
import ot
from catalog import public_catalog
from vendor import Vendor, VendorError

FRONTEND = os.path.join(os.path.dirname(__file__), "..", "frontend")
app = Flask(__name__, static_folder=FRONTEND, static_url_path="")
vendor = Vendor()


def err(msg, code=400):
    return jsonify({"error": msg}), code


@app.get("/")
def index():
    return send_from_directory(FRONTEND, "index.html")


@app.get("/api/catalog")
def catalog():
    return jsonify(public_catalog())


@app.get("/api/params")
def params():
    try:
        g = ot.get_group(request.args.get("bits", 2048, type=int))
    except ValueError as e:
        return err(str(e))
    return jsonify({"bits": g.bits, "p": format(g.p, "x"), "g": g.g})


@app.post("/api/ot/start")
def ot_start():
    data = request.get_json(silent=True) or {}
    try:
        sid, A = vendor.start(data.get("offer_id"), int(data.get("bits", 2048)))
    except (VendorError, ValueError, TypeError) as e:
        return err(str(e))
    return jsonify({"session_id": sid, "A": format(A, "x")})


@app.post("/api/ot/choose")
def ot_choose():
    data = request.get_json(silent=True) or {}
    try:
        B = int(data.get("B", ""), 16)
        boxes = vendor.choose(data.get("session_id", ""), B)
    except (VendorError, ValueError, TypeError) as e:
        return err(str(e))
    return jsonify({"boxes": boxes})


@app.get("/api/vendor-log")
def vendor_log():
    return jsonify(vendor.vendor_log())


@app.get("/api/attacks")
def run_attacks():
    trials = min(request.args.get("trials", 30, type=int), 60)
    return jsonify(attacks.run_all(trials=trials))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
