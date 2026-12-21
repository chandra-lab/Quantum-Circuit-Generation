# Data

`python -m qcg_ml generate-dataset` writes the synthetic dataset here: `circuits.jsonl` (one `{"id", "category", "spec"}` object per line) and `circuits.meta.json` (class counts, generator config, SHA-256 of the records). `train` writes the file itself if it is missing or was built from a different dataset config.

The dataset is regenerated deterministically from the config's seed, so it is not committed. Everything in this folder except this file is git-ignored. The `research` Compose service bind-mounts this folder at `/app/data`.

The default dataset is small (100 specs per category, 700 in total) and illustrative only. Its labels come from the rules that generated each spec. Meaningful generalisation needs a larger, representative dataset.
