"""Scope and input provenance for semantic comparison reports."""

INDEPENDENT = "independent_scheduling"
CONTROLLED = "controlled_external_inputs"
REPLAYED = "replayed_original_decisions"
INPUTS = (INDEPENDENT, CONTROLLED, REPLAYED)


def describe(level, inputs=(), *, exact_scope=False, equal=False):
    inputs = tuple(dict.fromkeys(inputs))
    if not 1 <= level <= 6 or set(inputs) - set(INPUTS):
        raise ValueError("Invalid verification level or input provenance")
    return {
        "level": level,
        "inputs": list(inputs),
        "independent_equivalence": bool(
            equal and exact_scope and level <= 3 and inputs and REPLAYED not in inputs
        ),
    }
