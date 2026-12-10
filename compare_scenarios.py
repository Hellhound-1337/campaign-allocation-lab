"""Compare fictional M08 allocation scenarios; stdout only, no spending."""
import argparse
import hashlib
import sys
from pathlib import Path

import m08
import scenario

VERSION = "0.1.2-dev"
DEFAULT_OFFSETS = (-2, -1, 0, 1, 2)


def checked_solution(channels, budget, state):
    plan = m08.optimum(channels,budget,state)
    val = m08.objective(channels,plan,state)
    if val != m08.dynamic_oracle(channels,budget,state):
        raise RuntimeError("greedy and exact dynamic programming results disagree")
    if sum(plan)!=budget or any(not c["min_units"]<=n<=c["max_units"] for c,n in zip(channels,plan)):
        raise RuntimeError("allocation is not feasible")
    return plan,val


def active_bounds(channels,budget,state,plan,value):
    findings = []
    for i,(channel,n) in enumerate(zip(channels,plan)):
        for name,endpoint in (("min",0),("max",200)):
            key=name+"_units"
            if n != channel[key]:
                continue
            movable=channel[key]!=endpoint
            row={"channel":channel["id"],"bound":name,"units":n,"one_unit_relaxation_available":movable,
                 "gain_milli":None,"assessment":"at_model_endpoint"}
            if movable:
                delta=-1 if name=="min" else 1
                relaxed=channels.copy()
                relaxed[i]={**channel,key:channel[key]+delta}
                _, changed=checked_solution(relaxed,budget,state)
                gain=changed-value
                if gain < 0:
                    raise RuntimeError("bound relaxation reduced objective")
                row.update(gain_milli=gain,assessment="one_unit_relaxation_improves" if gain else "active_no_one_unit_gain")
            findings.append(row)
    return findings


def compare(config, offsets=DEFAULT_OFFSETS):
    if (not isinstance(offsets,(tuple,list)) or not 1<=len(offsets)<=9
        or any(type(o) is not int or not -20<=o<=20 for o in offsets)
        or len(set(offsets))!=len(offsets)):
        raise ValueError("provide 1–9 unique integer offsets within −20…20")
    unit,budget,channels=m08.validate(config)
    normalized={"unit_dollars":unit,"budget_units":budget,"channels":channels}
    plen=sum(c["min_units"] for c in channels)
    ceiling=min(200,sum(c["max_units"] for c in channels))
    ids=[c["id"] for c in channels]
    solutions={state:checked_solution(channels,budget,state) for state in m08.SCENARIOS}
    matrix={}
    for optimized_for,(plan, _) in solutions.items():
        matrix[optimized_for]={
            "units":dict(zip(ids,plan)),
            "response_milli_by_state":{state:m08.objective(channels,plan,state) for state in m08.SCENARIOS}
        }
    details={}
    for state,(plan,val) in solutions.items():
        base_value=matrix["base"]["response_milli_by_state"][state]
        details[state]={
            "reoptimized_response_milli":val,"fixed_base_response_milli":base_value,
            "fixed_base_regret_milli":val-base_value,
            "constraints_at_the_chosen_optimum":active_bounds(channels,budget,state,plan,val),
        }
    sweep=[]
    for offset in sorted(offsets):
        b=budget+offset
        row={"offset":offset,"budget_units":b,"feasible":max(1,plen)<=b<=ceiling}
        if not row["feasible"]:
            row["reason"]=("outside model budget range (1–200)" if not 1<=b<=200
                           else "outside aggregate channel minima/maxima")
        else:
            row["budget_dollars_fictional"]=b*unit
            row["by_state"]={}
            for state in m08.SCENARIOS:
                x,val=solutions[state] if b==budget else checked_solution(channels,b,state)
                row["by_state"][state]={"response_milli":val,
                                       "delta_from_reference_milli":val-solutions[state][1],
                                       "units":dict(zip(ids,x))}
        sweep.append(row)
    return {
        "schema":"m08-allocation-comparison/v1","version":VERSION,
        "scope":"Synthetic scenarios only; no live spending, ROI, forecasts or recommendations.",
        "scenario_sha256":hashlib.sha256(scenario.canonical(normalized)).hexdigest(),
        "budget_units":budget,"unit_dollars_fictional":unit,"feasible_budget_units":[max(1,plen),ceiling],
        "policy_by_assumption":matrix,"scenario_results":details,"budget_sensitivity":sweep,
        "exact_dp_parity_for_all_optimization_calls":True,
        "semantics":{
            "matrix":"Each row reallocates at reference budget for one state, then scores that same policy under all three states.",
            "constraint":"Active means allocation equals a bound. Economic pressure is the exact gain from relaxing only that bound by one unit, with budget fixed and reoptimization. Local discrete check, not continuous shadow price, proof of uniqueness, or combined relaxation.",
            "sensitivity":"Every feasible budget point is reoptimized separately for each state. Exact spend is a model equality. Regret and differences use milli-response, not dollars or ROI.",
            "tie_break":"Use the original solver's stable ID order; another allocation can be equally optimal.",
        },
    }


def render(result):
    response=lambda v:f"{v/1000:,.3f}"
    lines=[result["scope"], f'Reference: {result["budget_units"]} units at fictional ${result["unit_dollars_fictional"]:,} each.',
           "", "SCENARIO COMPARISON | response units (1,000 milli-response per unit)"]
    for state,row in result["scenario_results"].items():
        p=result["policy_by_assumption"][state]
        allocation=", ".join(f"{k}={v}" for k,v in p["units"].items())
        lines.append(f'{state}: {allocation} | optimal {response(row["reoptimized_response_milli"])}; '
                     f'fixed-base {response(row["fixed_base_response_milli"])}; regret {response(row["fixed_base_regret_milli"])}')
        for bound in row["constraints_at_the_chosen_optimum"]:
            gain=bound["gain_milli"]
            detail="at model endpoint; not tested" if gain is None else f"{response(gain)} gain from one-unit relaxation"
            lines.append(f'  {bound["channel"]} at {bound["bound"]} {bound["units"]}: {detail}')
    lines+=["","BUDGET SENSITIVITY | reoptimized low / base / high"]
    for row in result["budget_sensitivity"]:
        n=row["budget_units"]
        if not row["feasible"]:
            lines.append(f'{n} units: infeasible ({row["reason"]})')
        else:
            values=" / ".join(response(row["by_state"][state]["response_milli"]) for state in m08.SCENARIOS)
            lines.append(f'{n} units: {values}')
    return "\n".join(lines+["",result["semantics"]["constraint"]])+"\n"


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario",type=Path,help="local fictional scenario JSON")
    parser.add_argument("--offsets",type=int,nargs="+",default=DEFAULT_OFFSETS,
                        help="1–9 unique budget offsets, each -20...20 (default -2 -1 0 1 2)")
    parser.add_argument("--format",choices=("text","json"),default="text")
    args=parser.parse_args(argv)
    try:
        report=compare(scenario.load(args.scenario),args.offsets)
        result=scenario.canonical(report) if args.format=="json" else render(report).encode("utf-8")
    except (ValueError,OSError,RecursionError) as exc:
        parser.exit(2,f"M08 comparison refused: {exc}\n")
    except RuntimeError as exc:
        parser.exit(3,f"M08 verification failed; no output: {exc}\n")
    sys.stdout.buffer.write(result)
    return 0


if __name__=="__main__":
    raise SystemExit(main())
