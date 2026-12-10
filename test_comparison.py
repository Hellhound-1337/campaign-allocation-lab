import copy
import itertools
import json
from pathlib import Path
import random
import subprocess
import sys
import unittest

import compare_scenarios as comp
import scenario


ROOT=Path(__file__).resolve().parent
STATES=("low","base","high")


def pure_objective(channels,vector,state):
    return sum(max(0,c["starts"][state]-k*c["decrement"])
               for c,n in zip(channels,vector) for k in range(n))


def exhaustive(channels,budget,state):
    vectors=itertools.product(*(range(c["min_units"],c["max_units"]+1) for c in channels))
    return max(pure_objective(channels,v,state) for v in vectors if sum(v)==budget)


def cli(*args):
    return subprocess.run([sys.executable,"-B",str(ROOT/"compare_scenarios.py"),*map(str,args)],
                          cwd=ROOT,capture_output=True)


class Comparison(unittest.TestCase):
    def check_report(self, config, offsets):
        report=comp.compare(config,offsets)
        channels=sorted(config["channels"],key=lambda c:c["id"])
        budget=config["budget_units"]
        for origin,p in report["policy_by_assumption"].items():
            vector=[p["units"][c["id"]] for c in channels]
            self.assertEqual(sum(vector),budget)
            self.assertTrue(all(c["min_units"]<=n<=c["max_units"] for c,n in zip(channels,vector)))
            self.assertEqual(exhaustive(channels,budget,origin),pure_objective(channels,vector,origin))
            for state in STATES:
                self.assertEqual(p["response_milli_by_state"][state],pure_objective(channels,vector,state))
        for state,v in report["scenario_results"].items():
            best=exhaustive(channels,budget,state)
            self.assertEqual(v["reoptimized_response_milli"],best)
            self.assertEqual(v["fixed_base_regret_milli"],best-report["policy_by_assumption"]["base"]["response_milli_by_state"][state])
            x=report["policy_by_assumption"][state]["units"]
            self.assertEqual({(c["id"],k) for c in channels for k in ("min","max") if x[c["id"]]==c[k+"_units"]},
                             {(r["channel"],r["bound"]) for r in v["constraints_at_the_chosen_optimum"]})
            for row in v["constraints_at_the_chosen_optimum"]:
                if row["one_unit_relaxation_available"]:
                    relaxed=copy.deepcopy(channels)
                    c=next(c for c in relaxed if c["id"]==row["channel"])
                    c[row["bound"]+"_units"]+=1 if row["bound"]=="max" else -1
                    self.assertEqual(row["gain_milli"],exhaustive(relaxed,budget,state)-best)
                else:
                    self.assertIsNone(row["gain_milli"])
        for row in report["budget_sensitivity"]:
            b=row["budget_units"]
            eligible=max(1,sum(c["min_units"] for c in channels))<=b<=min(200,sum(c["max_units"] for c in channels))
            self.assertEqual(eligible,row["feasible"])
            if eligible:
                for state,v in row["by_state"].items():
                    opt=exhaustive(channels,b,state)
                    self.assertEqual(v["response_milli"],opt)
                    self.assertEqual(v["delta_from_reference_milli"],opt-exhaustive(channels,budget,state))
            else:
                self.assertNotIn("by_state",row)

    def test_exhaustive_alternative_and_40_deterministic_small_scenarios(self):
        self.check_report(scenario.load(ROOT/"fixtures/comparison-example.json"),[-4,-1,0,1,5])
        rng=random.Random(237)
        for i in range(40):
            channels=[]
            for k in range(rng.randint(2,4)):
                lower=rng.randint(0,2)
                upper=lower+rng.randint(0,4)
                starts=dict(zip(STATES,sorted(rng.randint(0,1000) for _ in STATES)))
                channels.append({"id":f"channel-{k}","min_units":lower,"max_units":upper,
                                 "starts":starts,"decrement":rng.randint(0,300)})
            if not sum(c["max_units"] for c in channels):
                channels[0]["max_units"]=1
            b=rng.randint(max(1,sum(c["min_units"] for c in channels)),sum(c["max_units"] for c in channels))
            with self.subTest(seed_case=i):
                self.check_report({"unit_dollars":100,"budget_units":b,"channels":channels},[-2,-1,0,1,2])

    def test_real_cli_repeatability_activity_and_infeasible_points(self):
        args=("fixtures/comparison-example.json","--format","json","--offsets","-4","-1","0","1","5")
        a,b=cli(*args),cli(*args)
        self.assertEqual(a.returncode,0,a.stderr)
        self.assertEqual(a.stdout,b.stdout)
        self.assertFalse(a.stderr)
        report=json.loads(a.stdout)
        self.assertEqual([r["feasible"] for r in report["budget_sensitivity"]],[False,True,True,True,False])
        self.assertEqual(report["scenario_results"]["high"]["fixed_base_regret_milli"],100)
        low=report["scenario_results"]["low"]["constraints_at_the_chosen_optimum"]
        self.assertEqual({(r["channel"],r["bound"]):r["gain_milli"] for r in low},
                         {("community","max"):190,("retention","min"):0})

    def test_refusal_is_stderr_only_and_no_named_output(self):
        path="fixtures/comparison-example.json"
        for args in ((path,"--offsets","-21"),(path,"--offsets","0","0"),
                     (path,"--output","out.json"),("fixtures/missing-config.json",)):
            p=cli(*args)
            self.assertEqual(p.returncode,2)
            self.assertFalse(p.stdout)
            self.assertTrue(p.stderr)


if __name__=="__main__":
    unittest.main()
