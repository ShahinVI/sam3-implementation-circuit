"""
Section-index → configured output lookup.

Each Circuit carries an `outputs` list of length `num_sections`. Given the
section a ball landed in, return the corresponding output value. If the
outputs list is empty or shorter than expected, the section index itself is
returned as a fallback.
"""

from __future__ import annotations

from typing import Any

from .circuits import Circuit


def lookup_output(circuit: Circuit, section: int) -> Any:
    outputs = circuit.outputs
    if not outputs:
        return section  # fall back to the raw index
    if 0 <= section < len(outputs):
        return outputs[section]
    return section


def ensure_output_length(circuit: Circuit, fill: Any = None) -> None:
    """
    Pad / truncate `circuit.outputs` to exactly `num_sections` entries.
    Useful after calibration when the user has not yet filled in output values.
    """
    n = circuit.num_sections
    outs = list(circuit.outputs)
    if len(outs) < n:
        outs.extend([fill if fill is not None else f"{circuit.name}_sec_{i}"
                     for i in range(len(outs), n)])
    elif len(outs) > n:
        outs = outs[:n]
    circuit.outputs = outs
