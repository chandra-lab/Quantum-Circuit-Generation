"""Circuit spec checks and circuit depth, with no backend, pydantic or Qiskit dependency.

Specs use the app's JSON shape (``num_qubits``, ``num_clbits``, ``gates``,
``measurements``) and the same gate allowlist as ``backend/app/quantum/gates.py``.
``tests/test_backend_parity.py`` checks this module against the backend's
``normalize_spec`` and ``build_circuit(spec).depth()`` whenever the backend's
dependencies are importable.
"""

from __future__ import annotations

import math
from typing import Any

SINGLE_QUBIT_GATES = frozenset({"i", "x", "y", "z", "h", "s", "t"})
PARAMETRIC_GATES = frozenset({"rx", "ry", "rz"})
TWO_QUBIT_GATES = frozenset({"cx", "cz", "swap"})
SUPPORTED_GATES = frozenset(SINGLE_QUBIT_GATES | PARAMETRIC_GATES | TWO_QUBIT_GATES)
PAULI_GATES: tuple[str, ...] = ("x", "y", "z")


class SpecError(ValueError):
    pass


def validate_spec(spec: dict[str, Any], *, max_qubits: int, max_gates: int) -> dict[str, Any]:
    """Raise ``SpecError`` unless ``spec`` is a well-formed spec within the limits. Returns ``spec``."""
    num_qubits, num_clbits = spec.get("num_qubits"), spec.get("num_clbits")
    if not isinstance(num_qubits, int) or not 1 <= num_qubits <= max_qubits:
        raise SpecError(f"num_qubits must be an integer in [1, {max_qubits}]")
    if not isinstance(num_clbits, int) or not 0 <= num_clbits <= max_qubits:
        raise SpecError(f"num_clbits must be an integer in [0, {max_qubits}]")
    gates = spec.get("gates", [])
    if len(gates) > max_gates:
        raise SpecError(f"{len(gates)} gates exceeds the limit of {max_gates}")
    for index, gate in enumerate(gates):
        name, qubits = gate.get("gate"), gate.get("qubits", [])
        if name not in SUPPORTED_GATES:
            raise SpecError(f"gates[{index}]: unsupported gate {name!r}")
        arity = 2 if name in TWO_QUBIT_GATES else 1
        if len(qubits) != arity or len(set(qubits)) != arity:
            raise SpecError(f"gates[{index}]: {name} needs {arity} distinct qubit(s)")
        if any(not isinstance(q, int) or not 0 <= q < num_qubits for q in qubits):
            raise SpecError(f"gates[{index}]: qubit index out of range")
        parameter = gate.get("parameter")
        if name in PARAMETRIC_GATES:
            if isinstance(parameter, bool) or not isinstance(parameter, (int, float)) or not math.isfinite(parameter):
                raise SpecError(f"gates[{index}]: {name} needs a finite parameter")
        elif parameter is not None:
            raise SpecError(f"gates[{index}]: {name} takes no parameter")
    clbits_seen: set[int] = set()
    for index, measurement in enumerate(spec.get("measurements", [])):
        qubit, clbit = measurement.get("qubit"), measurement.get("clbit")
        if not isinstance(qubit, int) or not 0 <= qubit < num_qubits:
            raise SpecError(f"measurements[{index}]: qubit out of range")
        if not isinstance(clbit, int) or not 0 <= clbit < num_clbits or clbit in clbits_seen:
            raise SpecError(f"measurements[{index}]: clbit out of range or reused")
        clbits_seen.add(clbit)
    return spec


def circuit_depth(spec: dict[str, Any]) -> int:
    """Number of layers when every operation is scheduled as early as possible.

    Each qubit and each classical bit is a wire with a current level, starting at 0.
    Walking the gates and then the measurements in list order, an operation's level is
    1 + the highest level among the wires it touches, and every wire it touches moves to
    that level. A gate touches its qubits; a measurement touches its qubit and its clbit.
    Identity gates count like any other gate. The depth is the highest final level
    (0 for an empty circuit). This is what Qiskit's ``QuantumCircuit.depth()`` returns
    for the circuit the app builds from the same spec, measurements included.
    """
    qubit_level = [0] * spec["num_qubits"]
    clbit_level = [0] * spec["num_clbits"]
    for gate in spec.get("gates", []):
        level = 1 + max(qubit_level[q] for q in gate["qubits"])
        for q in gate["qubits"]:
            qubit_level[q] = level
    for measurement in spec.get("measurements", []):
        q, c = measurement["qubit"], measurement["clbit"]
        level = 1 + max(qubit_level[q], clbit_level[c])
        qubit_level[q] = clbit_level[c] = level
    return max(qubit_level + clbit_level, default=0)
