# M08 source and dependency notes

- The bundled campaign curves are fictional authored assumptions, not client
  data, API data, observed outcomes, statistics or attribution. Operator
  CSV/JSON import is an offline assumptions interface, not actual measured
  acquisition. No source licenses for input assumptions are implied.
- The preserved solver uses original deterministic separable marginals and
  an independent exact integer dynamic-programming check. The new robust
  comparison is original additive branch-and-bound with independently
  checked base/sensitivity objectives. No third-party code or packages are
  fetched, installed or vendored; Python standard library only.
- [Google OR-Tools CP-SAT guide](https://developers.google.com/optimization/cp/cp_solver)
  and the upstream Apache-2.0 license were reviewed in the precursor as an
  option for coupled optimization. Not adopted for this small integer
  grid; no exact claim for arbitrary nonseparable curves.
- Project source publication license pending owner choice; keep this private.

The response-check fixture is original, deliberately fictional and separate
from allocation assumptions. The method is split conformal on absolute
residuals, conditional on independently comparable/exchangeable error data
and paired measurement. The separate 10-percentage-point holdout degradation
rule is a deliberate conservative refusal control, not a safety certification,
shift detector for all cases, or additional model fit. No marketing case data
are included by relabeling the authored fixture.

## Actual dated aggregate archive
Anderson, Anthony (2024). *Multi-Region Marketing Mix Modelling (MMM) Dataset
for Several eCommerce Brands*. figshare. Dataset.
[Version 3](https://doi.org/10.6084/m9.figshare.25314841.v3) ·
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Version-specific DataCite metadata records CC BY 4.0. Official Figshare MD5
and exact sizes matched the 19,099-byte dictionary and 36,690,121-byte CSV.
The dictionary defines anonymous brand/territory/day aggregate web case
counts, not people. The exact source SHA-256 is
`a5d117718d224e8d3b55fbd0a92c58ce9d68c3286574f73ccb892fa426bd2378`.
Raw data and dictionary stay off-package. The bundled derivative contains
only anonymous aggregate evaluation, with no affiliate endorsement.
