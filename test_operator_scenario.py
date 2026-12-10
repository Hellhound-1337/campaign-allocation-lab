import copy
import unittest
from allocation_workbench import compare,scenario_result
from test_allocation_workbench import exhaustive
import operator_scenario as ops

A={"unit_dollars":125,"budget_units":5,"channels":[
    {"id":"partner","min_units":1,"max_units":5,"starts":{"low":300,"base":540,"high":910},"decrement":92},
    {"id":"events","min_units":0,"max_units":4,"starts":{"low":275,"base":750,"high":780},"decrement":118},
    {"id":"newsletter","min_units":1,"max_units":4,"starts":{"low":340,"base":510,"high":650},"decrement":48}]}
B={**A,"budget_units":6}
P={"basis":"fictional","reference":"three-channel-independent","regret_cap_milli":100}

class Operators(unittest.TestCase):
    def test_digest_binds_context_and_curves(self):
        e=ops.envelope(A,B,P)
        self.assertEqual(ops.reopen(e),e)
        for edited in ("label","budget","curve","cap"):
            x=copy.deepcopy(e)
            if edited=="label": x["assumptions"]["reference"]="changed"
            if edited=="budget": x["A"]["budget_units"]+=1
            if edited=="curve": x["B"]["channels"][1]["decrement"]+=1
            if edited=="cap": x["assumptions"]["regret_cap_milli"]+=1
            with self.assertRaisesRegex(ValueError,"checksum"):
                ops.reopen(x)

    def test_fresh_budget_oracles_and_guard(self):
        for n in (2,5,6,9,11):
            cfg={**A,"budget_units":n}
            expected=exhaustive(cfg)
            r=scenario_result(cfg)
            self.assertEqual(r["robust_verification"]["worst_regret_milli"],expected)
            self.assertEqual(ops.guard(r,expected)["status"],"within_cap_feasible_candidate")
            if expected:
                self.assertEqual(ops.guard(r,expected-1)["status"],"above_cap_proven")
                capped=scenario_result(cfg,node_limit=0)
                self.assertEqual(ops.guard(capped,expected-1)["status"],"undetermined")
        r=compare(A,{**B,"budget_units":1},{"assumptions":P})
        self.assertEqual(r["B"]["uncertainty_guard"]["status"],"not_evaluated")
