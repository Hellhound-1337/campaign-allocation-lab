"""Finite-grid synthetic campaign allocation lab; no live spending or actions."""
import argparse,heapq,html,json,re
from pathlib import Path
SCENARIOS=('low','base','high')
ID=re.compile(r'[a-z][a-z0-9-]{0,23}\Z',re.ASCII)
ROOT=Path(__file__).resolve().parent

def number(x,low,high,what):
    if type(x) is not int or not low<=x<=high:
        raise ValueError(f'{what} must be an integer between {low} and {high}')
    return x

def validate(obj,override=None):
    if type(obj) is not dict or obj.keys()!={'unit_dollars','budget_units','channels'}:
        raise ValueError('scenario must have exactly unit_dollars, budget_units, channels')
    unit=number(obj['unit_dollars'],1,10000,'unit_dollars')
    number(obj['budget_units'],1,200,'budget_units')
    budget=number(obj['budget_units'] if override is None else override,1,200,'budget_units')
    channels=obj['channels']
    if type(channels) is not list or not 2<=len(channels)<=6:
        raise ValueError('expected two to six channels')
    seen=set()
    for c in channels:
        if type(c) is not dict or c.keys()!={'id','min_units','max_units','starts','decrement'}:
            raise ValueError('channel schema is invalid')
        k=c['id']
        if type(k) is not str or not ID.fullmatch(k) or k in seen:raise ValueError('invalid or duplicate channel ID')
        seen.add(k)
        lower=number(c['min_units'],0,200,'min_units')
        number(c['max_units'],lower,200,'max_units')
        start=c['starts']
        if type(start) is not dict or start.keys()!=set(SCENARIOS):raise ValueError('need low/base/high response scenarios')
        vals=[number(start[s],0,1_000_000,'starting marginal') for s in SCENARIOS]
        if vals!=sorted(vals):raise ValueError('starting marginal must satisfy low <= base <= high')
        number(c['decrement'],0,1_000_000,'marginal decrement')
    if not sum(c['min_units'] for c in channels)<=budget<=sum(c['max_units'] for c in channels):
        raise ValueError('budget infeasible under total minima and maxima')
    return unit,budget,sorted(channels,key=lambda c:c['id'])

def marginal(c,n,s):
    return max(0,c['starts'][s]-c['decrement']*n)
def value(c,n,s):
    return sum(marginal(c,i,s) for i in range(n))
def oracle_value(c,n,s):
    a=c['starts'][s];d=c['decrement']
    k=n if d==0 else min(n,(a+d-1)//d)
    return k*a-d*k*(k-1)//2
def optimum(channels,budget,scenario):
    x=[c['min_units'] for c in channels]
    queue=[(-marginal(c,z,scenario),i) for i,(c,z) in enumerate(zip(channels,x)) if z<c['max_units']]
    heapq.heapify(queue)
    for _ in range(budget-sum(x)):
        _,i=heapq.heappop(queue)
        x[i]+=1
        c=channels[i]
        if x[i]<c['max_units']:heapq.heappush(queue,(-marginal(c,x[i],scenario),i))
    return x
def dynamic_oracle(channels,budget,scenario):
    dp={0:0}
    for c in channels:
        nd={}
        for prev,total in dp.items():
            for x in range(c['min_units'],min(c['max_units'],budget-prev)+1):
                k=prev+x
                val=total+oracle_value(c,x,scenario)
                if k not in nd or val>nd[k]:nd[k]=val
        dp=nd
    return dp[budget]
def baseline(channels,budget,method):
    x=[c['min_units'] for c in channels]
    for _ in range(budget-sum(x)):
        elig=[i for i,c in enumerate(channels) if x[i]<c['max_units']]
        if method=='even_total_units':
            i=min(elig,key=lambda j:(x[j],j))
        elif method=='fixed_order_fill':
            i=elig[0]
        else:raise ValueError('unknown baseline')
        x[i]+=1
    return x
def objective(channels,x,scenario):
    return sum(value(c,y,scenario) for c,y in zip(channels,x))
def allocate(opts,override=None):
    unit,budget,channels=validate(opts,override)
    ids=[c['id'] for c in channels]
    by_s={s:optimum(channels,budget,s) for s in SCENARIOS}
    val={s:objective(channels,x,s) for s,x in by_s.items()}
    checks={s:dynamic_oracle(channels,budget,s) for s in SCENARIOS}
    if val!=checks:raise RuntimeError('exact DP oracle disagrees with greedy outcome')
    base=by_s['base']
    solutions={k:dict(units=dict(zip(ids,x)),response_milli={s:objective(channels,x,s) for s in SCENARIOS}) for k,x in
               [('optimized_base',base),('even_total_units',baseline(channels,budget,'even_total_units')),
                ('fixed_order_fill',baseline(channels,budget,'fixed_order_fill'))]}
    sweep=sorted({max(sum(c['min_units'] for c in channels),budget-2),budget,
                  min(sum(c['max_units'] for c in channels),budget+2,200)})
    sensitivity=[]
    for b in sweep:
        x=optimum(channels,b,'base')
        sensitivity.append({'budget_units':b,'response_milli':objective(channels,x,'base'),'units':dict(zip(ids,x))})
    return {'scope':'Fictional sensitivity exercise; no return, profit, or spend recommendation',
            'unit_dollars':unit,'budget_units':budget,'budget_dollars':budget*unit,
            'channels':channels,'solutions':solutions,
            'scenario_checks':{s:{'oracle_optimum_milli':checks[s],'reoptimized_units':dict(zip(ids,by_s[s])),
                   'fixed_base_regret_milli':val[s]-solutions['optimized_base']['response_milli'][s]} for s in SCENARIOS},
            'base_budget_sensitivity':sensitivity,'exact_oracle_parity':True}

def render(r):
    esc=lambda s:html.escape(str(s),quote=True)
    response=lambda m:f'{m/1000:,.3f}'
    dollars=lambda u:'$'+format(u*r['unit_dollars'],',')
    def table(caption,heads,rows):
        return ('<div class="scroll" tabindex="0" role="region" aria-label="'+esc(caption)+'"><table><caption>'+esc(caption)+'</caption>'
                '<thead><tr>'+''.join('<th scope="col">'+esc(h)+'</th>' for h in heads)+'</tr></thead><tbody>'+
                ''.join('<tr><th scope="row">'+esc(row[0])+'</th>'+''.join('<td>'+esc(x)+'</td>' for x in row[1:])+'</tr>' for row in rows)+
                '</tbody></table></div>')
    ids=[c['id'] for c in r['channels']]
    srows=[(name.replace('_',' '),*(dollars(x['units'][i]) for i in ids),*(response(x['response_milli'][k]) for k in SCENARIOS))
           for name,x in r['solutions'].items()]
    scrows=[(key,*(dollars(sc['reoptimized_units'][i]) for i in ids),response(sc['oracle_optimum_milli']),
             response(sc['fixed_base_regret_milli'])) for key,sc in r['scenario_checks'].items()]
    brows=[(dollars(x['budget_units']),response(x['response_milli'])) for x in r['base_budget_sensitivity']]
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
            '<title>M08 · Campaign Allocation Lab</title><style>body{font:16px/1.6 system-ui;color:#172033;max-width:72rem;margin:2rem auto;padding:0 1rem}'
            'th,td{text-align:left;vertical-align:top;border-bottom:1px solid #64748b;padding:.55rem}'
            'caption{text-align:left;font-weight:bold}.scroll{overflow:auto;margin:1rem 0}.scroll:focus-visible{outline:3px solid #1d4ed8}</style>'
            '</head><body><main><h1>M08 · Campaign Allocation Lab</h1><p><strong>'+esc(r['scope'])+'</strong></p>'
            '<p>Budget: '+dollars(r['budget_units'])+' in units of '+dollars(1)+'. Exact dynamic-programming oracle agreed.</p>'
            +table('Feasible policies under the same budget',('Policy',*ids,'Low response','Base response','High response'),srows)
            +table('Scenario-specific repricing and fixed-policy regret',('Scenario',*ids,'Optimal response','Base policy regret'),scrows)
            +table('Base-response budget sensitivity',('Budget','Best synthetic response'),brows)
            +'<p>Responses are synthetic response units. Low/base/high are design assumptions, not confidence intervals, live sales, or predictions.</p></main></body></html>')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--config',type=Path,default=ROOT/'fixtures'/'campaign.json')
    p.add_argument('--budget-units',type=int)
    p.add_argument('--format',choices=('html','json'),default='json')
    a=p.parse_args()
    try:
        with a.config.open('rb') as f:r=f.read(32001)
        if len(r)>32000:raise ValueError('config exceeds the 32,000-byte limit')
        result=allocate(json.loads(r.decode()),a.budget_units)
    except (ValueError,OSError) as e:p.exit(2,f'Input error: {e}\n')
    print(render(result) if a.format=='html' else json.dumps(result,indent=2,allow_nan=False))
if __name__=='__main__':
    import sys
    if len(sys.argv)>1 and sys.argv[1] in {'workbench','serve-workbench'}:
        from allocation_workbench import main as workbench_main
        workbench_main(sys.argv[1:])
    else:
        main()
