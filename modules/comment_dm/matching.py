"""Which rule a comment asks for, and the message it gets. No database, no network."""
from __future__ import annotations

import re
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

ALLOWED_HOSTS = {"jyotishasha.com", "www.jyotishasha.com"}
MAX_MESSAGE_BYTES = 1000  # Instagram's limit for one text message
DEFAULT_MESSAGE = "नमस्ते 🙏\nआपने जो पेज मांगा था, उसका लिंक यह रहा:\n{link}\n\n- ज्योतिष आशा"


def words(text: str) -> list[str]:
    """Lower-case words. Letters, marks (Hindi matras) and digits stay; emoji and punctuation split."""
    folded = unicodedata.normalize("NFKC", text or "").casefold()
    folded = folded.replace("\u200c", "").replace("\u200d", "")
    return "".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in folded).split()


def split_keywords(raw: str) -> list[str]:
    """Clean, unique spellings in the order typed."""
    found = []
    for part in re.split(r"[,\n]", raw or ""):
        key = " ".join(words(part))
        if key and key not in found:
            found.append(key)
    return found


def find_rule(text: str, rules):
    """(rule, keyword) for the longest keyword present as whole words, or None."""
    haystack = f" {' '.join(words(text))} "
    best = None
    for rule in rules:
        for key in split_keywords(rule.keywords):
            if f" {key} " in haystack and (best is None or len(key) > len(best[1])):
                best = (rule, key)
    return best


def is_allowed_link(link: str) -> bool:
    try:
        parts = urlsplit(link)
        return parts.scheme == "https" and parts.netloc.lower() in ALLOWED_HOSTS and not re.search(r"\s", link)
    except ValueError:
        return False


def tracked_link(link: str, platform: str, campaign: str) -> str:
    """The link with UTM tags; tags already typed in the link are kept."""
    parts = urlsplit(link)
    query = parse_qsl(parts.query, keep_blank_values=True)
    present = {k for k, _ in query}
    tags = {"utm_source": platform, "utm_medium": "comment_dm", "utm_campaign": campaign.replace(" ", "_")}
    query += [(k, v) for k, v in tags.items() if k not in present]
    return urlunsplit(parts._replace(query=urlencode(query)))


def build_message(rule, platform: str) -> str:
    # The first spelling names the campaign, so SHAADI and शादी are counted together.
    link = tracked_link(rule.link, platform, split_keywords(rule.keywords)[0])
    return (rule.message or DEFAULT_MESSAGE).replace("{link}", link)
