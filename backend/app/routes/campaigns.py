from flask import Blueprint, g, jsonify, request

from app.controllers import campaign_controller as cc
from app.models import Recipient
from app.routes import json_body, pagination
from app.services.export_service import export_response
from app.utils.auth import admin_required

bp = Blueprint("campaigns", __name__)


def _campaign(cid: int):
    return cc.get_campaign(g.user.id, cid)


@bp.get("/campaigns")
@admin_required
def list_():
    page, per_page = pagination(20, 100)
    return jsonify(cc.list_campaigns(g.user.id, request.args.get("status"), request.args.get("search"), page, per_page))


@bp.post("/campaigns")
@admin_required
def create():
    campaign = cc.create_campaign(g.user.id, json_body())
    return jsonify(cc.serialize(campaign, full=True)), 201


@bp.get("/campaigns/<int:cid>")
@admin_required
def detail(cid):
    return jsonify(cc.serialize(_campaign(cid), full=True))


@bp.put("/campaigns/<int:cid>")
@admin_required
def update(cid):
    return jsonify(cc.serialize(cc.update_campaign(_campaign(cid), json_body()), full=True))


@bp.delete("/campaigns/<int:cid>")
@admin_required
def delete(cid):
    cc.delete_campaign(_campaign(cid))
    return jsonify({"ok": True})


@bp.post("/campaigns/<int:cid>/start")
@admin_required
def start(cid):
    return jsonify(cc.serialize(cc.start_campaign(_campaign(cid), json_body()), full=True))


@bp.post("/campaigns/<int:cid>/pause")
@admin_required
def pause(cid):
    return jsonify(cc.serialize(cc.pause_campaign(_campaign(cid)), full=True))


@bp.post("/campaigns/<int:cid>/resume")
@admin_required
def resume(cid):
    return jsonify(cc.serialize(cc.resume_campaign(_campaign(cid)), full=True))


@bp.post("/campaigns/<int:cid>/stop")
@admin_required
def stop(cid):
    return jsonify(cc.serialize(cc.stop_campaign(_campaign(cid)), full=True))


@bp.post("/campaigns/<int:cid>/duplicate")
@admin_required
def duplicate(cid):
    return jsonify(cc.serialize(cc.duplicate_campaign(_campaign(cid)), full=True)), 201


@bp.post("/campaigns/<int:cid>/retry-failed")
@admin_required
def retry_failed(cid):
    campaign = _campaign(cid)
    n = cc.retry_failed(campaign)
    return jsonify({"requeued": n, "campaign": cc.serialize(campaign, full=True)})


@bp.get("/campaigns/<int:cid>/recipients")
@admin_required
def recipients(cid):
    page, per_page = pagination(50, 500)
    return jsonify(cc.list_recipients(_campaign(cid), request.args.get("status"), request.args.get("search"), page, per_page))


@bp.post("/campaigns/<int:cid>/recipients")
@admin_required
def add_recipients(cid):
    return jsonify(cc.add_recipients(_campaign(cid), json_body().get("recipients"))), 201


@bp.delete("/campaigns/<int:cid>/recipients")
@admin_required
def clear_recipients(cid):
    return jsonify({"removed": cc.clear_pending(_campaign(cid))})


@bp.delete("/campaigns/<int:cid>/recipients/<int:rid>")
@admin_required
def remove_recipient(cid, rid):
    cc.remove_recipient(_campaign(cid), rid)
    return jsonify({"ok": True})


@bp.get("/campaigns/<int:cid>/recipients/export")
@admin_required
def export_recipients(cid):
    campaign = _campaign(cid)
    fmt = "xlsx" if request.args.get("format") == "xlsx" else "csv"
    rows = ([r.email, r.name, r.status, r.attempts, r.sent_at.isoformat(sep=" ", timespec="seconds") if r.sent_at else "",
             r.last_error or ""]
            for r in campaign.recipients.order_by(Recipient.id).yield_per(1000))
    return export_response(["Email", "Name", "Status", "Attempts", "Sent At (UTC)", "Last Error"], rows,
                           f"campaign-{campaign.id}-recipients", fmt)
