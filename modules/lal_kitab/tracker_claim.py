"""Free-tracker claim block for paid report PDFs (hooked into report delivery).

deliver_generated_report() calls attach_tracker_claim(order, pdf_path) right before
emailing. It is best-effort and can never break or block a report:
  * no LK_TOKEN_SECRET / not a paid report order  -> nothing happens;
  * otherwise the order's tracker entitlement is created (idempotent);
  * only when LK_CLAIM_IN_PDF is on, one bilingual page with the claim code and the
    Play link is appended to the PDF (once; re-delivery of the same file is a no-op).
Any failure is logged by exception class only and the PDF is left untouched.
"""
from __future__ import annotations

import html
import io
import logging
import os
import tempfile
from pathlib import Path

from modules.lal_kitab import tracker_tokens as tokens

_log = logging.getLogger("lal_kitab_tracker")
REPO_ROOT = Path(__file__).resolve().parents[2]
MARKER_KEY = "/LKTrackerClaim"


def claim_page_enabled() -> bool:
    return os.getenv("LK_CLAIM_IN_PDF", "0").strip().lower() in ("1", "true", "yes", "on")


_PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>
@font-face {{ font-family: 'NotoSansDevanagari'; src: url('fonts/NotoSansDevanagari-Regular.ttf') format('truetype'); }}
@page {{ size: A4; margin: 22mm 18mm; }}
body {{ font-family: 'NotoSansDevanagari', Helvetica, Arial, sans-serif; color: #3a1d1d; }}
.card {{ border: 2px solid #c9a227; border-radius: 14px; background: #fbf5e9; padding: 22px 26px; margin-top: 30mm; }}
h1 {{ color: #6b1420; font-size: 20pt; margin: 0 0 4px 0; }}
h2 {{ color: #6b1420; font-size: 14pt; margin: 0 0 14px 0; font-weight: normal; }}
p {{ font-size: 11.5pt; line-height: 1.55; margin: 6px 0; }}
.code {{ font-family: 'Courier New', monospace; font-size: 26pt; letter-spacing: 4px; color: #6b1420;
         background: #fff; border: 1.5px dashed #c9a227; border-radius: 10px; padding: 10px 0; text-align: center; margin: 16px 0; }}
.btn {{ display: block; text-align: center; background: #6b1420; color: #fff; text-decoration: none;
        border-radius: 10px; padding: 11px 0; font-size: 13pt; margin: 12px 0 8px 0; }}
.link {{ font-size: 8.5pt; color: #7a5a3a; word-break: break-all; }}
.small {{ font-size: 10pt; color: #5a4030; }}
</style></head><body><div class="card">
<h1>मुफ़्त 50-दिन उपाय ट्रैकर</h1>
<h2>Free 50-day Lal Kitab Upay Tracker</h2>
<p>इस रिपोर्ट के साथ आपको Lal Kitab Upay ऐप में एक मुफ़्त उपाय ट्रैकर मिला है।<br>
This report includes one free upay tracker in the Lal Kitab Upay app.</p>
<div class="code">{display}</div>
<a class="btn" href="{url}">ऐप खोलें / Get the app</a>
<p class="small">लिंक खोलकर ऐप इंस्टॉल करें, कोड अपने आप लग जाएगा। न लगे तो ऐप में यह कोड डालें।<br>
Open the link to install the app; the code applies itself. If not, enter this code in the app.</p>
<p class="small">ट्रैकर उसी दिन से 50 दिन चलेगा जिस दिन आप इसे ऐप में शुरू करेंगे।<br>
The tracker runs for 50 days from the day you start it in the app.</p>
<p class="link">{url_text}</p>
</div></body></html>"""


def render_claim_page(code: str) -> bytes:
    from weasyprint import HTML
    url = tokens.claim_url(code)
    page = _PAGE.format(display=html.escape(tokens.display_code(code)), url=html.escape(url, quote=True),
                        url_text=html.escape(url))
    return HTML(string=page, base_url=str(REPO_ROOT)).write_pdf()


def append_claim_page(pdf_path: str, code: str) -> bool:
    """Appends the claim page once. False if the PDF already has it."""
    from pypdf import PdfReader, PdfWriter
    reader = PdfReader(pdf_path)
    meta = dict(reader.metadata or {})
    if meta.get(MARKER_KEY):
        return False
    writer = PdfWriter()
    writer.append(reader)
    writer.append(PdfReader(io.BytesIO(render_claim_page(code))))
    writer.add_metadata({**{k: v for k, v in meta.items() if isinstance(v, str)}, MARKER_KEY: "1"})
    directory = os.path.dirname(os.path.abspath(pdf_path))
    descriptor, temporary = tempfile.mkstemp(prefix=".lkclaim_", suffix=".pdf", dir=directory)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            writer.write(handle)
        os.replace(temporary, pdf_path)
    finally:
        if os.path.exists(temporary):
            os.remove(temporary)
    return True


def attach_tracker_claim(order, pdf_path: str) -> bool:
    """Never raises. True only when a claim page was appended."""
    try:
        if not tokens.configured():
            return False
        from modules.lal_kitab import tracker_service
        if not tracker_service.is_report_order(order):
            return False
        _, code = tracker_service.ensure_order_entitlement(order)
        if not claim_page_enabled():
            return False
        return append_claim_page(pdf_path, code)
    except Exception as exc:  # a report must always go out, with or without the claim page
        try:
            from extensions import db
            db.session.rollback()
        except Exception:
            pass
        _log.warning("tracker_claim_skipped: %s", type(exc).__name__)
        return False
