from copy import deepcopy
from itertools import product
from random import Random
import unittest

from allocation_workbench import scenario_result


def oracle(cfg):
    channels=sorted(cfg["channels"],key=lambda c:c["id"])
    scores={}
    for alloc in product(*(range(c["min_units"],c["max_units"]+1) for c in channels)):
        if sum(alloc)!=cfg["budget_units"]:continue
        scores[alloc]=tuple(sum(sum(max(0,c["starts"][state]-c["decrement"]*i) for i in range(n))
                                for c,n in zip(channels,alloc)) for state in ("low","base","high"))
    opt=[max(v[j] for v in scores.values()) for j in range(3)]
    ranks=sorted((max(a-b for a,b in zip(opt,row)),alloc) for alloc,row in scores.items())
    return ranks[0],sum(x[0]==ranks[0][0] for x in ranks)


def flat(name):
    return dict(id=name,min_units=1,max_units=5,starts={"low":500,"base":700,"high":900},decrement=0)


class RobustTiePolicy(unittest.TestCase):
    def test_full_grid_tie_is_lexicographic_and_order_invariant(self):
        a=dict(unit_dollars=75,budget_units=6,channels=[flat("zulu"),flat("amber")])
        b=deepcopy(a);b["channels"].reverse()
        expected,count=oracle(a)
        self.assertEqual((expected,count),((0,(1,5)),5))
        for config in (a,b):
            hit=scenario_result(config)["robust_verification"]
            self.assertEqual((hit["worst_regret_milli"],tuple(hit["plan"])),expected)
            self.assertTrue(hit["tie_break_proven"])

    def test_random_small_exact_grid_against_full_independent_enumeration(self):
        rng=Random(25755)
        for i in range(24):
            channels=[]
            for name in ("zulu","amber","mango"):
                start=[rng.randint(1,15)*10 for _ in range(3)]
                low,base,high=sorted(start)
                channels.append(dict(id=name,min_units=0,max_units=4,starts=dict(low=low,base=base,high=high),decrement=rng.randrange(4)*10))
            cfg=dict(unit_dollars=30,budget_units=(i%9)+2,channels=channels)
            key,_=oracle(cfg)
            actual=scenario_result(cfg)["robust_verification"]
            self.assertTrue(actual["tie_break_proven"])
            self.assertEqual((actual["worst_regret_milli"],tuple(actual["plan"])),key)
        reduced=scenario_result(dict(unit_dollars=75,budget_units=6,channels=[flat("zulu"),flat("amber")]),node_limit=0)["robust_verification"]
        self.assertFalse(reduced["tie_break_proven"])
