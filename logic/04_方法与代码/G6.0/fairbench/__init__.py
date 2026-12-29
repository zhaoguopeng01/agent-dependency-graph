"""Local v5 reference audit and synthetic-only matched scoring."""
from .common import strict_loads
from .protocol import METHODS, evaluate, input_digest, make_plan, receipt, seal


def audit_v5():
    from .audit import audit_v5 as audit
    return audit()


__all__ = ["METHODS", "audit_v5", "evaluate", "input_digest", "make_plan",
           "receipt", "seal", "strict_loads"]
