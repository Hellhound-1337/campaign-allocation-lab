import copy,itertools,json,random,subprocess,sys,unittest
from pathlib import Path
import m08
ROOT=Path(__file__).resolve().parent
CONFIG=json.loads((ROOT/'fixtures'/'campaign.json').read_text())
def small(r):
    cs=[]
    for k in 'abc':
        l=r.randrange(3);u=l+r.randrange(5);st=r.randrange(9)
        cs.append({'id':k,'min_units':l,'max_units':u,'starts':dict.fromkeys(m08.SCENARIOS,st),'decrement':r.randrange(5)})
    return cs
class Optimize(unittest.TestCase):
    def test_demo_exact_alloc_and_reference(self):
        z=m08.allocate(CONFIG)
        self.assertTrue(z['exact_oracle_parity'])
        self.assertEqual(z['budget_dollars'],6000)
        self.assertEqual(z['solutions']['optimized_base']['units'],{'display':5,'email':8,'referral':3,'search':8})
        self.assertEqual(z['solutions']['optimized_base']['response_milli']['base'],16892)
    def test_greedy_and_dp_against_brute_grid(self):
        rng=random.Random(850)
        for _ in range(50):
            cs=small(rng)
            l=sum(c['min_units'] for c in cs);u=sum(c['max_units'] for c in cs)
            b=rng.randint(l,u)
            choices=itertools.product(*(range(c['min_units'],c['max_units']+1) for c in cs))
            brute=max(sum(sum(max(0,c['starts']['base']-c['decrement']*j) for j in range(n))
                          for c,n in zip(cs,x)) for x in choices if sum(x)==b)
            self.assertEqual(m08.dynamic_oracle(cs,b,'base'),brute)
            self.assertEqual(m08.objective(cs,m08.optimum(cs,b,'base'),'base'),brute)
    def test_closed_form_zero_floor_and_zero_decay(self):
        for start,decay,n in [(0,2,10),(6,2,10),(6,0,10),(7,2,9),(6,6,2)]:
            c={'starts':{'base':start},'decrement':decay}
            self.assertEqual(m08.value(c,n,'base'),m08.oracle_value(c,n,'base'))
    def test_preserves_budget_and_bounds_all_policies(self):
        x=m08.allocate(CONFIG); cs=x['channels'];b=x['budget_units']
        policies=[v['units'] for v in x['solutions'].values()]+[v['reoptimized_units'] for v in x['scenario_checks'].values()]
        for p in policies:
            self.assertEqual(sum(p.values()),b)
            for c in cs:self.assertTrue(c['min_units']<=p[c['id']]<=c['max_units'])
    def test_baseline_comparison_and_uncertainty_nonflip_constraint(self):
        z=m08.allocate(CONFIG);x=z['solutions']
        self.assertGreater(x['optimized_base']['response_milli']['base'],x['even_total_units']['response_milli']['base'])
        self.assertGreater(x['even_total_units']['response_milli']['high'],x['optimized_base']['response_milli']['high'])
        self.assertEqual(z['scenario_checks']['low']['fixed_base_regret_milli'],392)
        self.assertEqual(z['scenario_checks']['high']['fixed_base_regret_milli'],358)
    def test_budget_sensitivity_diminishing(self):
        s=m08.allocate(CONFIG)['base_budget_sensitivity']
        self.assertEqual([x['budget_units'] for x in s],[22,24,26])
        f=[x['response_milli'] for x in s]
        self.assertGreater(f[1]-f[0],f[2]-f[1])
    def test_input_order_has_no_effect(self):
        c=copy.deepcopy(CONFIG);c['channels'].reverse()
        self.assertEqual(m08.allocate(c),m08.allocate(CONFIG))
    def test_invalid_inputs_and_budget(self):
        for b in [True,8,40,3.5]:
            with self.assertRaises(ValueError):m08.allocate(CONFIG,b)
        bad=copy.deepcopy(CONFIG);bad['channels'][0]['starts']['low']=999999
        with self.assertRaises(ValueError):m08.allocate(bad)
        bad=copy.deepcopy(CONFIG);bad['channels'][0]['id']='search<script>'
        with self.assertRaises(ValueError):m08.allocate(bad)
    def test_min_max_edges(self):
        mins=sum(c['min_units'] for c in CONFIG['channels']);maxs=sum(c['max_units'] for c in CONFIG['channels'])
        for b,k in [(mins,'min_units'),(maxs,'max_units')]:
            x=m08.allocate(CONFIG,b)['solutions']['optimized_base']['units']
            self.assertEqual(x,{c['id']:c[k] for c in CONFIG['channels']})
    def test_cli_reports_byte_exact(self):
        for mode in ['json','html']:
            b=subprocess.check_output([sys.executable,str(ROOT/'m08.py'),'--format',mode])
            self.assertEqual(b,(ROOT/'demo'/f'report.{mode}').read_bytes())
    def test_cli_override_and_fail(self):
        r=subprocess.check_output([sys.executable,str(ROOT/'m08.py'),'--budget-units','22'])
        self.assertEqual(json.loads(r)['budget_dollars'],5500)
        self.assertEqual(subprocess.run([sys.executable,str(ROOT/'m08.py'),'--budget-units','8'],capture_output=True).returncode,2)
if __name__=='__main__':unittest.main()
