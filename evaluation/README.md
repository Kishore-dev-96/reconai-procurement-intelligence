# ReconAI controlled evaluation benchmark

This separate benchmark never writes to `data/procurement`. It generates exactly 10,000 reproducible scenarios: 5,500 supported, 4,000 refusal/security/unsupported-data cases, and 500 ambiguous requests. Ground truth uses a fixed seed and supplied source identifiers. Quantity scenarios test refusal because received and invoiced quantities are absent.

Run with:

`python -m evaluation.scripts.generate`

`python -m evaluation.scripts.run`

`python -m evaluation.scripts.report`

The results measure exact status and intent behavior, including policy-source retrieval. They do not claim a generic AI accuracy or fabricate confidence.
