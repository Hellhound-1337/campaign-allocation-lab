import copy
from itertools import product
import json
import subprocess
import sys
import unittest
import urllib.request

from allocation_workbench import (DEFAULT, STATES, assumption_csv, compare, export_rows, portable,
                                  scenario_result, strict_json)


def exhaustive(cfg):
    b=cfg['budget_units']; cs=sorted(cfg['channels'],key=lambda c:c['id'])
    plans=[p for p in product(*(range(c['min_units'],c['max_units']+1) for c in cs)) if sum(p)==b]
    scores=[]
    for p in plans:
        scores.append([sum(sum(max(0,c['starts'][s]-i*c['decrement']) for i in range(n)) for c,n in zip(cs,p))
                       for s in STATES])
    upper=[max(v[i] for v in scores) for i in range(3)]
    return min(max(x-y for x,y in zip(upper,v)) for v in scores)


class Workbench(unittest.TestCase):
    def setUp(self):
        self.cfg=strict_json(DEFAULT.read_bytes())

    def test_exact_robust_independent_enumeration(self):
        for budget in (10,15,24,26,37):
            c={**self.cfg,'budget_units':budget}
            result=scenario_result(c)
            b=result['robust_verification']
            self.assertTrue(b['exact'])
            self.assertEqual(b['worst_regret_milli'],exhaustive(c))
            p=result['policies']['minimax_regret']
            self.assertEqual(sum(p['allocation_units'].values()),budget)
            self.assertTrue(p['constraints_satisfied'])
        self.assertEqual(scenario_result(self.cfg)['robust_verification']['worst_regret_milli'],299)

    def test_cap_is_honest(self):
        a=scenario_result(self.cfg,node_limit=0)
        r=a['robust_verification']
        self.assertFalse(r['exact'])
        self.assertEqual(r['global_lower_bound_milli'],0)
        self.assertGreaterEqual(r['worst_regret_milli'],exhaustive(self.cfg))
        self.assertTrue(a['policies']['minimax_regret']['budget_equal'])

    def test_infeasibility_and_incomparable(self):
        b={**self.cfg,'budget_units':2}
        k=compare(self.cfg,b)
        self.assertEqual(k['B']['allowed_budget_units'],[9,39])
        self.assertIsNone(k['comparison']['B_minus_A_base_milli'])
        b=copy.deepcopy(self.cfg);b['channels'][0]['starts']['base']+=1
        k=compare(self.cfg,b)
        self.assertFalse(k['comparison']['matching_assumptions_and_grid'])
        self.assertIsNone(k['comparison']['B_minus_A_base_milli'])
        self.assertEqual(compare(self.cfg,self.cfg)['comparison']['B_minus_A_base_milli'],0)

    def test_local_assumption_csv_and_formula_guard(self):
        b=b'channel,min_units,max_units,low,base,high,decrement\nemail,0,4,4,8,10,1\npaid,0,4,5,6,99,1\n'
        c=assumption_csv(b,100,6);r=compare(c,c)
        self.assertEqual(r['A']['budget_dollars'],600)
        self.assertIn('allocated_units',export_rows(r))
        c=assumption_csv(b.replace(b'email',b'=evil'),100,6)
        self.assertEqual(compare(c,c)['A']['state'],'infeasible_or_invalid')
        self.assertNotIn('=evil',export_rows(compare(c,c)))
        with self.assertRaisesRegex(ValueError,'Duplicate JSON'):
            strict_json(b'{"A":1,"A":2}')
        self.assertEqual(portable(c,c)['schema'],'m08.forge.assumptions.v1')

    def test_loopback_launch(self):
        with subprocess.Popen([sys.executable,'-B','m08.py','serve-workbench','--port','0'],
                              stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as p:
            try:
                banner=p.stdout.readline()
                self.assertIn('http://127.0.0.1:',banner)
                url=banner.split()[-1]
                with urllib.request.urlopen(url,timeout=3) as f:
                    self.assertIn('Analyze scenarios',f.read().decode())
            finally:
                p.terminate()

    def test_integrated_primary_entry(self):
        j=subprocess.run([sys.executable,'-B','m08.py','workbench','--second-budget','27'],check=True,
                         capture_output=True,text=True).stdout
        x=json.loads(j)
        self.assertEqual(x['B']['budget_units'],27)
        self.assertTrue(x['A']['oracle_parity_separable'])


if __name__=='__main__':unittest.main()
