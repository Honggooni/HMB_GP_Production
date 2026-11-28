"""In-process boundary for an exact Prompt and Agent Shot subscription."""

import hashlib
from types import SimpleNamespace


def attach_prompt_shot(node, source=None, *, enabled=True):
    route = {
        "schema": "hmb-shot-channel-subscription",
        "version": 1,
        "participant_kind": "agent",
        "enabled": enabled,
        "channel_uuid": "11111111-1111-4111-8111-111111111111",
        "shot_uuid": "22222222-2222-4222-8222-222222222222",
        "shot_number": 1,
        "shot_name": "Fixture Shot 1",
    }
    status = {"ok": True, "code": "ready"}
    node._hmb_shot_route_status = dict(status)
    node._hmb_shot_channel_subscription = lambda: dict(route)
    node._refresh_agent_shot_route = lambda **_kwargs: dict(status)
    if source is None:
        source = SimpleNamespace()
    source._hmb_shot_route_status = dict(status)
    source._hmb_shot_channel_subscription = lambda: dict(route, participant_kind="prompt")

    def shot_context(visible):
        visible = str(getattr(visible, "value", visible) or "")
        digest = hashlib.sha256(visible.encode()).hexdigest()
        empty_media_digest = hashlib.sha256(b"[]").hexdigest()
        return {
            "schema": "hmb-agent-shot-context",
            "version": 1,
            **{key: route[key] for key in ("channel_uuid", "shot_uuid", "shot_number", "shot_name")},
            "prompt_generation": 1,
            "visible_prompt_sha256": digest,
            "image_media_sha256": empty_media_digest,
            "video_media_sha256": empty_media_digest,
        }

    source._hmb_agent_shot_context = shot_context

    def verify_topology():
        node._hmb_verified_prompt_source_node = source if enabled else None
        return enabled

    node._has_canonical_hmb_prompt_connection = verify_topology
    return source


def publish_prompt_shot_snapshot(node):
    """Supply the validated state that normally arrives from ImageAsset."""
    assert node.parameter_output_values["PROMPT_OUT"] == ""
    node._hmb_has_verified_execution_shot = lambda _state: True
    node._sync_prompt_output_from_state()
