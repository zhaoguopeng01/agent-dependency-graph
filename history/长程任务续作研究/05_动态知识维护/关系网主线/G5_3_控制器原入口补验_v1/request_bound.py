"""A source-level adapter for the old fee.run call site. No default token values."""
from transport._meter import check, wire_limit, context_gate
from transport._legacy import hashb

def meter_input(buf,report):
    # The context report must come from the controller, never from request JSON.
    check(type(buf) is bytes, 'wire_type')
    wire_limit(len(buf))
    context_gate(report,hashb(buf))
    check(report.input_tokens<=len(buf)+32768,'context_over_reservation')

