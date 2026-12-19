"""The display topology is an estimate. Only offer a real transition."""

GPU_NAMES = {"discrete": "Discrete GPU only", "mshybrid": "MSHybrid"}


def switch_target(current, pending):
    """A pending choice lasts for this session. Unknown topology blocks writes."""
    if pending is not None:
        return None
    return {"mshybrid": "discrete", "discrete": "mshybrid"}.get(current)
