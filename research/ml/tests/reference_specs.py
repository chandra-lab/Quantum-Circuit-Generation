"""The app's four reference circuits, copied from backend/app/quantum/examples.py.

``test_backend_parity.py`` checks that the copies still match when the backend is importable.
"""

BELL_SPEC = {
    "circuit_name": "Bell State",
    "num_qubits": 2,
    "num_clbits": 2,
    "gates": [{"gate": "h", "qubits": [0]}, {"gate": "cx", "qubits": [0, 1]}],
    "measurements": [{"qubit": 0, "clbit": 0}, {"qubit": 1, "clbit": 1}],
    "description": "Creates an entangled Bell state.",
}

SUPERPOSITION_SPEC = {
    "circuit_name": "Superposition",
    "num_qubits": 1,
    "num_clbits": 1,
    "gates": [{"gate": "h", "qubits": [0]}],
    "measurements": [{"qubit": 0, "clbit": 0}],
    "description": "Applies a Hadamard gate to create an equal superposition, then measures.",
}

GHZ_SPEC = {
    "circuit_name": "GHZ State",
    "num_qubits": 3,
    "num_clbits": 3,
    "gates": [
        {"gate": "h", "qubits": [0]},
        {"gate": "cx", "qubits": [0, 1]},
        {"gate": "cx", "qubits": [0, 2]},
    ],
    "measurements": [{"qubit": 0, "clbit": 0}, {"qubit": 1, "clbit": 1}, {"qubit": 2, "clbit": 2}],
    "description": "Prepares a three-qubit GHZ state and measures all qubits.",
}

BIT_FLIP_SPEC = {
    "circuit_name": "Bit Flip",
    "num_qubits": 1,
    "num_clbits": 1,
    "gates": [{"gate": "x", "qubits": [0]}],
    "measurements": [{"qubit": 0, "clbit": 0}],
    "description": "Flips |0> to |1> with an X gate and measures.",
}

REFERENCE_SPECS = {
    "BELL_SPEC": BELL_SPEC,
    "SUPERPOSITION_SPEC": SUPERPOSITION_SPEC,
    "GHZ_SPEC": GHZ_SPEC,
    "BIT_FLIP_SPEC": BIT_FLIP_SPEC,
}
