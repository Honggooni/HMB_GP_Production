"""Build the scoped HMB Flow entry for the reviewed stock Editor 0.130."""
from __future__ import annotations

from hashlib import sha256

if __package__:
    from .hmb_rodong_editor_0130 import STOCK_SHA256, build as build_scoped_editor
else:
    from hmb_rodong_editor_0130 import STOCK_SHA256, build as build_scoped_editor


def build(stock: bytes, helper: str | None = None) -> bytes:
    if sha256(stock).hexdigest() != STOCK_SHA256:
        raise ValueError("Unsupported stock Editor 0.130 bundle")
    return build_scoped_editor(stock, helper=helper)


def approval_evidence() -> dict:
    return {
        "status": "unvalidated",
        "structural_anchors": "matched",
        "live_renderer_verified": False,
        "deletion_verified": False,
        "source_sha256": STOCK_SHA256,
    }


def patch_editor_source(source: str, helper: str) -> tuple[str, dict]:
    candidate = build(source.encode("utf-8"), helper)
    evidence = approval_evidence()
    evidence.update(candidate_sha256=sha256(candidate).hexdigest(),
                    helper_sha256=sha256(helper.encode("utf-8")).hexdigest())
    return candidate.decode("utf-8"), evidence
