# Campaign Allocation Lab

The useful question is not simply which channel gets the next dollar, but what happens if the assumptions change. Compare hypothetical allocations under explicit constraints, uncertainty and response curves.

## Feasibility, regret and a separate calibration clock

**Optimization path.** Parse the total in integer budget units alongside per-channel floors, ceilings and hypothetical response curves → reject impossible totals → evaluate feasible allocations under low, base and high response assumptions. Compare the same allocation across all assumptions before comparing it with the separately reoptimized best allocation in each state. Regret equals that state's best modeled outcome minus the fixed plan's outcome. A minimax-regret policy limits the worst such gap, while a base-optimal policy asks a narrower question. The discrete optimizer’s comparison checks an exact dynamic-programming baseline; being at a channel bound by itself does not prove it has economic value.

**Independent interval check.** The historical panel forecasts from earlier matching weekdays, calibrates a radius from earlier absolute residuals, then measures the fraction covered on a later chronological holdout. At 90% nominal, the five anonymous groups covered 78, 58, 70, 78 and 41 of 84 dates. Groups two and five were withheld; these counts are not pooled as a blanket coverage promise. A held-out forecast can miss its interval without telling us anything about a spender's causal return. New deployment work would first test calibration after a time or channel shift rather than infer response curves from those coverage counts.

**Reproduce.** With Python 3.12 and a browser, run `python3.12 -B m08.py serve-workbench --port 0` from the repo root. Compare fictional allocation policies, enter a total below the combined floor, then open the separate archived calibration aggregate. Stop with Ctrl+C. The historical aggregate is attributed to the [Figshare source, version 3](https://doi.org/10.6084/m9.figshare.25314841.v3). No live data, bidding or spend is required.

## Case study

[Portfolio case index](https://opposite-pudding-f4d.notion.site/Will-Patel-Projects-Life-Selected-Cases-43d98b9d1809817ba545c5c5d28013b0)

## Sources and redistribution

Portfolio demonstration. Copyright remains with the author; no public reuse license has been granted. See source notices for third-party data.

Included references: [DATA_SOURCES.md](DATA_SOURCES.md).
