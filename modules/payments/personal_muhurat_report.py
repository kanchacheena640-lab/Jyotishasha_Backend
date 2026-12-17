"""Order -> PDF -> email for the personal purchase muhurat reports (Rs99 vehicle, more activities later).

The order holds the BUYER's name, birth date, time and place. Generation is deterministic
(personal_muhurat_evidence + personal_muhurat_pdf), so there is no AI call and no prompt.
"""
from __future__ import annotations

import os
from datetime import datetime

from email_utils import send_email
from extensions import db
from models import Order
from modules.payments.personal_muhurat_evidence import PRODUCT_ACTIVITIES, build_personal_muhurat_evidence
from modules.payments.personal_muhurat_pdf import render_personal_muhurat_pdf
from modules.payments.report_delivery_service import deliver_generated_report

REPORTS_DIR = "/home/Jyotishasha/reports"


class PersonalMuhuratReportError(Exception):
    pass


def route_personal_muhurat_report_generation(order_id: int, reports_dir: str | None = None) -> str:
    order = Order.query.get(order_id)
    if order is None:
        raise PersonalMuhuratReportError(f"Order {order_id} not found.")
    activity = PRODUCT_ACTIVITIES.get(order.product)
    if activity is None:
        raise PersonalMuhuratReportError(f"Order {order_id}: product {order.product!r} is not a personal muhurat report.")

    order.report_stage = "Processing"
    order.processing_started_at = datetime.utcnow()
    db.session.commit()
    try:
        language = "hi" if (order.language or "en") == "hi" else "en"
        lat, lon = float(order.latitude), float(order.longitude)
        ev = build_personal_muhurat_evidence(activity, order.dob, order.tob, lat, lon)
        person = {"name": order.name, "dob": order.dob, "tob": order.tob, "pob": order.pob or ""}
        base = reports_dir or REPORTS_DIR
        os.makedirs(base, exist_ok=True)
        path = render_personal_muhurat_pdf(ev, person, language, os.path.join(base, f"{order.product}_{order_id}.pdf"))
        order.pdf_url = path
        order.report_stage = "Ready"
        db.session.commit()
        try:
            deliver_generated_report(order_id, path, send_email_fn=send_email)
        except Exception as email_exc:  # report is Ready; a delivery failure is recorded by the service
            print("[PERSONAL MUHURAT REPORT EMAIL ERROR]", email_exc)
        return path
    except Exception:
        failed = Order.query.get(order_id)
        if failed is not None and failed.report_stage != "Ready":
            failed.report_stage = "Failed"
            db.session.commit()
        raise
