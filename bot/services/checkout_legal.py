"""Frozen public legal metadata; historical payloads never consult today's policy."""
from copy import deepcopy
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re

from bot.services.checkout_contract import CheckoutContractError


class CheckoutLegalDocumentsError(CheckoutContractError):
    def __init__(self):
        super().__init__("CHECKOUT_LEGAL_DOCUMENTS_UNAVAILABLE")


def _object(value, keys):
    if type(value) is not dict or set(value) != set(keys):
        raise CheckoutLegalDocumentsError()
    return value


def _hash(value):
    if not isinstance(value, str) or re.fullmatch(r"[a-f0-9]{64}", value) is None:
        raise CheckoutLegalDocumentsError()
    return value


def legal_consent(value):
    """Shape only: old revisions must remain readable after a release."""
    v = _object(value, ("version", "documentSetHash", "accepted"))
    if type(v["version"]) is not int or v["version"] != 1 or v["accepted"] is not True:
        raise CheckoutLegalDocumentsError()
    return {"version": 1, "documentSetHash": _hash(v["documentSetHash"]), "accepted": True}


def _manifest(value):
    v = _object(value, ("version", "documents", "documentSetHash", "actionText"))
    d = _object(v["documents"], ("version", "rendererVersion", "agreement", "privacy", "actionTextSha256"))
    a = _object(d["agreement"], ("path", "sha256"))
    p = _object(d["privacy"], ("path", "sha256"))
    if (any(type(x) is not int or x != 1 for x in (v["version"], d["version"], d["rendererVersion"]))
            or a["path"] != "/legal/user-agreement" or p["path"] != "/legal/privacy-policy"
            or not isinstance(v["actionText"], str) or not v["actionText"] or len(v["actionText"]) > 1000):
        raise CheckoutLegalDocumentsError()
    # Same fixed field order/UTF-8 JSON bytes as canonicalLegalDocuments in SaaS.
    documents = {"version": 1, "rendererVersion": 1,
        "agreement": {"path": a["path"], "sha256": _hash(a["sha256"])},
        "privacy": {"path": p["path"], "sha256": _hash(p["sha256"])},
        "actionTextSha256": _hash(d["actionTextSha256"])}
    encoded = json.dumps(documents, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if (hashlib.sha256(encoded).hexdigest() != _hash(v["documentSetHash"])
            or hashlib.sha256(v["actionText"].encode("utf-8")).hexdigest() != documents["actionTextSha256"]):
        raise CheckoutLegalDocumentsError()
    return {"version": 1, "documents": documents, "documentSetHash": v["documentSetHash"], "actionText": v["actionText"]}


@lru_cache(maxsize=1)
def _bundled():
    try:
        return _manifest(json.loads(Path(__file__).with_name("checkout-legal-manifest.json").read_text(encoding="utf-8")))
    except (OSError, ValueError, UnicodeError) as error:
        raise CheckoutLegalDocumentsError() from error


def bundled_manifest():
    return deepcopy(_bundled())


def matching_legal_manifest(value):
    candidate = _manifest(value)
    if candidate != _bundled():
        raise CheckoutLegalDocumentsError()
    return candidate


def new_legal_consent(metadata):
    current = matching_legal_manifest(metadata)
    return {"version": 1, "documentSetHash": current["documentSetHash"], "accepted": True}


def current_legal_action(selection):
    original = legal_consent(selection)
    current = _bundled()
    if original["documentSetHash"] != current["documentSetHash"]:
        raise CheckoutLegalDocumentsError()
    return current["actionText"]
