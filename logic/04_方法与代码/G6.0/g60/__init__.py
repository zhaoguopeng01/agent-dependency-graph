"""G6.0 offline engine. No API client, credential or benchmark dependency."""
from .pipeline import Session, run, verify
from .contracts import issue, require

def inspect_inputs(method, history, update):
    """Validate observed versions via the same boundary as Session. Do not answer."""
    require(method in {"g60","edge_cascade","full_context"} and isinstance(history, list)
            and history, "unknown method or no history")
    observed = {}
    for row in [*history, update]:
        event = issue(row, observed)
        observed[event.id] = event.model_dump()
    return list(observed.values())


__all__ = ["Session", "run", "verify", "inspect_inputs"]

