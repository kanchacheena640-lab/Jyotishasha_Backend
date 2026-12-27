"""Inner Sky: the free check, the 90-day chain and the members' month. The login is required; birth details come from the app's
own profile in the request and are not stored."""
import logging
from datetime import date, datetime, timedelta

from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from modules.inner_sky.chain import chain_view
from modules.inner_sky.check import MIN_AGE, InnerSkyError, run_check
from modules.inner_sky.member import grant_questions
from modules.inner_sky.month import PATH_HOUSE, month_view

routes_inner_sky = Blueprint("routes_inner_sky", __name__)
logger = logging.getLogger("inner_sky")


def _today() -> date:
    return (datetime.utcnow() + timedelta(hours=5, minutes=30)).date()


def _chart():
    """(kundali, date of birth), or a ValueError the caller may show as a bad request."""
    from full_kundali_api import calculate_full_kundali

    data = request.get_json(silent=True)
    birth = data.get("birth") if isinstance(data, dict) else None
    if not isinstance(birth, dict):
        raise ValueError("birth")
    dob, tob = str(birth.get("dob") or "")[:10], str(birth.get("tob") or "")[:5]
    datetime.strptime(f"{dob} {tob}", "%Y-%m-%d %H:%M")
    lat, lng = float(birth["lat"]), float(birth["lng"])
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise ValueError("place")
    return calculate_full_kundali(name="", dob=dob, tob=tob, lat=lat, lon=lng, language="en"), date.fromisoformat(dob)


def _bad():
    return jsonify({"error": "invalid_birth"}), 400


@routes_inner_sky.route("/api/inner-sky/check", methods=["POST"])
@jwt_required()
def inner_sky_check():
    try:
        kundali, born = _chart()
    except (KeyError, TypeError, ValueError):
        return _bad()
    today = _today()
    if (today - born).days / 365.25 < MIN_AGE:
        return jsonify({"error": "under_age"}), 403
    try:
        return jsonify(run_check(kundali, born, today))
    except InnerSkyError:
        logger.exception("inner_sky: check failed")
        return jsonify({"error": "unavailable"}), 503


def _member_profile(user_id: int):
    """The profile id of a member, else None. Every running plan and the free trial open all six sections or, for
    old Silver buyers, one."""
    from modules.entitlement import EntitlementService
    from modules.subscription.dual_write_adapter import resolve_profile_id_from_account_user_id

    profile_id = resolve_profile_id_from_account_user_id(user_id)
    snapshot = profile_id and EntitlementService().get_current_entitlement(profile_id)
    return profile_id if snapshot and (snapshot.trial.is_active or snapshot.subscription.is_active) else None


@routes_inner_sky.route("/api/inner-sky/chain", methods=["POST"])
@jwt_required()
def inner_sky_chain():
    """The next 90 days on one path: for everyone the dates and names of the turns, for members all of it."""
    try:
        kundali, born = _chart()
    except (KeyError, TypeError, ValueError):
        return _bad()
    path = request.get_json(silent=True).get("path")
    if path not in PATH_HOUSE:
        return jsonify({"error": "invalid_path"}), 400
    today = _today()
    if (today - born).days / 365.25 < MIN_AGE:
        return jsonify({"error": "under_age"}), 403
    try:
        return jsonify(chain_view(kundali, born, today, path, _member_profile(int(get_jwt_identity())) is not None))
    except InnerSkyError:
        logger.exception("inner_sky: chain failed")
        return jsonify({"error": "unavailable"}), 503


@routes_inner_sky.route("/api/inner-sky/member", methods=["POST"])
@jwt_required()
def inner_sky_member():
    from modules.services.chat_pack_service import get_pack_status

    user_id = int(get_jwt_identity())
    profile_id = _member_profile(user_id)
    if not profile_id:
        return jsonify({"member": False}), 403
    try:
        kundali, born = _chart()
    except (KeyError, TypeError, ValueError):
        return _bad()
    try:
        grant_questions(user_id, profile_id)
    except Exception:  # the month is still worth showing; the next opening tries again
        from extensions import db
        db.session.rollback()
        logger.exception("inner_sky: questions not granted")
    view = month_view(kundali, born, _today())
    return jsonify({"member": True, **view, "questions": get_pack_status(user_id)["remaining"]})
