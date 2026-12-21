"""Offline PyTorch experiment: circuit-category classification on synthetic circuit specs.

Nothing in the web app imports this package, and it does not generate circuits.
Only ``qcg_ml.model``, ``qcg_ml.train`` and ``qcg_ml.evaluate`` import torch.
"""

GENERALISATION_CAVEAT = (
    "Illustrative only: this is a small, synthetic, rule-labelled dataset. Results on it say "
    "nothing about real-world performance; meaningful generalisation needs a larger, "
    "representative dataset."
)
