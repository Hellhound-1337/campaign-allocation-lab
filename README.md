# Campaign Allocation Lab

Which budget would you choose if your strongest sales assumption turned out to be wrong? Compare a plan optimized for the base case with one that limits the largest missed opportunity across three scenarios. The response curves are fictional.

**Spreadsheet check.** The policy export repeats a plan total across rows. Read the total once per policy. Summing repeated totals in a $6,000 example produces $72,000 on paper. No extra money was allocated.

## Run locally

From the repository root with Python 3.12, run the focused test, then start the browser demo.

```sh
python3.12 -B -m unittest discover -s . -p 'test_allocation_workbench.py' -v
python3.12 -B m08.py serve-workbench --port 0
```

Compare fictional allocation policies, enter a total below the combined floor, then open the separate archived calibration aggregate. Stop with Ctrl+C. The historical aggregate is attributed to the [Figshare source, version 3](https://doi.org/10.6084/m9.figshare.25314841.v3). No live data, bidding or spend is required.

## Comparing budgets and checking forecasts

**Optimization path.** Parse the total in integer budget units alongside per-channel floors, ceilings and hypothetical response curves → reject impossible totals → evaluate feasible allocations under low, base and high response assumptions. Compare the same allocation across all assumptions before comparing it with the separately reoptimized best allocation in each state. Regret equals that state's best modeled outcome minus the fixed plan's outcome. A minimax-regret policy limits the worst such gap, while a base-optimal policy asks a narrower question. The discrete optimizer’s comparison checks an exact dynamic-programming baseline; being at a channel bound by itself does not prove it has economic value.

**Independent interval check.** The historical panel forecasts from earlier matching weekdays, calibrates a radius from earlier absolute residuals, then measures the fraction covered on a later chronological holdout. At 90% nominal, the five anonymous groups covered 78, 58, 70, 78 and 41 of 84 dates. Groups two and five were withheld; these counts are not pooled as a blanket coverage promise. A held-out forecast can miss its interval without telling us anything about a spender's causal return. New deployment work would first test calibration after a time or channel shift rather than infer response curves from those coverage counts.

[Case study and screenshots · private access](https://app.notion.com/p/43298b9d180981c19124f1440dade737)

## Sources and redistribution

Private review snapshot; no public distribution license is granted here.

Included references: [DATA_SOURCES.md](DATA_SOURCES.md).
