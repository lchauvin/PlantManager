"""Flask dashboard for the plant monitoring system.

Usage:
    python -m backend.dashboard
"""

import json
import logging
import os
from dataclasses import asdict
from pathlib import Path
from time import sleep

_SENSOR_STALE_HOURS = int(os.getenv("SENSOR_STALE_HOURS", "48"))

from flask import Flask, Response, jsonify, render_template, request

from .analyzer import check_thresholds
from .config import load_settings
from .database import Database
from .plant_profiles import PlantProfileManager

logger = logging.getLogger(__name__)


def create_app() -> Flask:
    cfg = load_settings()
    db = Database(cfg.db_path)
    profiles = PlantProfileManager(cfg.plant_profiles_path)

    app = Flask(
        __name__,
        template_folder=str(Path(__file__).parent / "templates"),
    )

    def _effective_profile_key(location: str, plant_name: str) -> str:
        assigned = db.get_profile_assignment(location, plant_name)
        all_p = profiles.all_profiles()
        if assigned and assigned in all_p:
            return assigned
        key = plant_name.lower().replace("-", "_").replace(" ", "_")
        if key in all_p:
            return key
        return "default"

    def _profile_dict(key: str) -> dict:
        p = profiles.all_profiles()[key]
        d = asdict(p)
        d["key"] = key
        return d

    # ------------------------------------------------------------------
    # Pages
    # ------------------------------------------------------------------

    @app.route("/")
    def index():
        return render_template("dashboard.html")

    # ------------------------------------------------------------------
    # API
    # ------------------------------------------------------------------

    @app.route("/api/plants")
    def api_plants():
        result = []
        for loc, name in db.get_all_plants(since_hours=_SENSOR_STALE_HOURS):
            latest = db.get_latest_reading(loc, name)
            pkey = _effective_profile_key(loc, name)
            profile = profiles.all_profiles()[pkey]
            status, flags, details = "ok", [], {}
            if latest:
                thr = check_thresholds(latest, profile, loc, name)
                status, flags, details = thr.severity, thr.flags, thr.details
            device_info = db.get_device_info(loc, name)
            result.append({
                "location": loc,
                "plant_name": name,
                "profile_key": pkey,
                "profile_display_name": profile.display_name,
                "status": status,
                "flags": flags,
                "details": details,
                "latest": latest,
                "ip_address": device_info["ip_address"] if device_info else None,
            })
        return jsonify(result)

    @app.route("/api/plants/<location>/<plant_name>/readings")
    def api_readings(location: str, plant_name: str):
        hours = request.args.get("hours", 24, type=int)
        return jsonify(db.get_recent_readings(location, plant_name, hours=hours))

    @app.route("/api/plants/<location>/<plant_name>/status")
    def api_status(location: str, plant_name: str):
        latest = db.get_latest_reading(location, plant_name)
        pkey = _effective_profile_key(location, plant_name)
        profile = profiles.all_profiles()[pkey]
        if not latest:
            return jsonify({
                "status": "unknown", "flags": [], "details": {},
                "latest": None, "profile": _profile_dict(pkey),
            })
        thr = check_thresholds(latest, profile, location, plant_name)
        return jsonify({
            "status": thr.severity,
            "flags": thr.flags,
            "details": thr.details,
            "latest": latest,
            "profile": _profile_dict(pkey),
        })

    @app.route("/api/profiles")
    def api_profiles():
        return jsonify({
            k: asdict(v) for k, v in profiles.all_profiles().items()
        })

    @app.route("/api/plants/<location>/<plant_name>/profile", methods=["POST"])
    def api_set_profile(location: str, plant_name: str):
        data = request.get_json(silent=True) or {}
        pkey = data.get("profile_key", "").strip()
        if pkey not in profiles.all_profiles():
            return jsonify({"error": f"Unknown profile: {pkey}"}), 400
        db.set_profile_assignment(location, plant_name, pkey)
        return jsonify({"ok": True, "profile_key": pkey})

    @app.route("/api/plants/<location>/<plant_name>/alerts")
    def api_plant_alerts(location: str, plant_name: str):
        hours = request.args.get("hours", 72, type=int)
        return jsonify(db.get_recent_alerts_for_plant(location, plant_name, hours=hours))

    @app.route("/api/plants/<location>/<plant_name>/data", methods=["DELETE"])
    def api_clear_data(location: str, plant_name: str):
        db.clear_plant_data(location, plant_name)
        return jsonify({"ok": True})

    @app.route("/api/events")
    def api_events():
        def stream():
            last_ts = db.get_global_latest_timestamp()
            while True:
                sleep(3)
                ts = db.get_global_latest_timestamp()
                if ts != last_ts:
                    last_ts = ts
                    yield f"data: {json.dumps({'type': 'new_reading'})}\n\n"
                else:
                    yield ": ping\n\n"

        return Response(
            stream(),
            mimetype="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    return app


def main() -> None:
    cfg = load_settings()
    logging.basicConfig(
        level=getattr(logging, cfg.log_level, logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    port = int(os.getenv("DASHBOARD_PORT", "5000"))
    host = os.getenv("DASHBOARD_HOST", "0.0.0.0")
    app = create_app()
    logger.info("Dashboard starting on http://%s:%d", host, port)
    app.run(host=host, port=port, debug=os.getenv("FLASK_DEBUG", "0") == "1")


if __name__ == "__main__":
    main()
