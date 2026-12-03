"""Author a scoped Generator shot code for tests that start a new job."""

def set_test_shot_code(node, generator_module, code="e001_s001"):
    identity = node._shot_identity()
    if not identity.get("shot_uuid"):
        node.parameter_values[generator_module.SHOT_AUTOCLAIM_ENABLED_PARAMETER] = False
    metadata = dict(getattr(node, "metadata", None) or {})
    key = generator_module.PRODUCTION_SHOT_CODES_METADATA
    scope = generator_module._production_shot_scope(identity)
    metadata[key] = {**metadata.get(key, {}), scope: code}
    node.metadata = metadata
