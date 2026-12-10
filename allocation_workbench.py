"""Private scenario comparison with budget equalities and exact robust regret checks."""
from __future__ import annotations
import argparse
import csv
from hashlib import sha256
from functools import lru_cache
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, urlsplit
import archive_panel

import m08
import operator_scenario as ops
import response_calibration as cal

STATES=m08.SCENARIOS
ROOT=Path(__file__).resolve().parent
MAX_BODY=16000
MAX_NODES=60000
CSV_HEADER=('channel','min_units','max_units','low','base','high','decrement')
DEFAULT=ROOT/'fixtures'/'campaign.json'
POLICIES=('even','low','base','high','minimax_regret')


def dumps(x):
    return json.dumps(x,ensure_ascii=False,indent=2,sort_keys=True,allow_nan=False)


def strict_json(raw):
    def unique(pairs):
        out={}
        for k,v in pairs:
            if k in out:
                raise ValueError('Duplicate JSON key')
            out[k]=v
        return out
    def invalid(_): raise ValueError('JSON must contain only finite values')
    return json.loads(raw.decode('utf-8-sig'),object_pairs_hook=unique,parse_constant=invalid)


def datafile(path):
    if not path.is_file() or path.is_symlink():
        raise ValueError('Use a permitted local regular file, not a symlink')
    with path.open('rb') as f:
        data=f.read(MAX_BODY+1)
    if not 0<len(data)<=MAX_BODY:
        raise ValueError('Input file missing or above 16 KB')
    return data


def as_int(s,label):
    if not re.fullmatch(r'[0-9]{1,7}',s):
        raise ValueError(f'{label}: expected a nonnegative integer')
    return int(s)


def assumption_csv(raw,unit,budget):
    rows=csv.DictReader(io.StringIO(raw.decode('utf-8-sig'),newline=''),strict=True)
    if tuple(rows.fieldnames or ())!=CSV_HEADER:
        raise ValueError('Unexpected assumption CSV headers')
    out=[]
    for r in rows:
        if len(out)>=6 or None in r or any(x is None for x in r.values()):
            raise ValueError('CSV must have 2–6 complete rows')
        out.append({'id':r['channel'],'min_units':as_int(r['min_units'],'min'),
                    'max_units':as_int(r['max_units'],'max'),'decrement':as_int(r['decrement'],'decrement'),
                    'starts':{k:as_int(r[k],k) for k in STATES}})
    return {'unit_dollars':unit,'budget_units':budget,'channels':out}


def robust(channels,budget,points,node_limit=MAX_NODES):
    """Exact unless a documented search cap interrupts enumeration."""
    n=len(channels)
    opts=tuple(points[s]['optimum_milli'] for s in STATES)
    val=[]
    for c in channels:
        val.append({j:tuple(m08.oracle_value(c,j,s) for s in STATES)
                    for j in range(c['min_units'],min(c['max_units'],budget)+1)})
    dp=[{} for _ in range(n+1)]
    dp[n][0]=(0,0,0)
    for i in range(n-1,-1,-1):
        for x,v in val[i].items():
            for b,w in dp[i+1].items():
                if b+x>budget:
                    continue
                z=tuple(a+c for a,c in zip(v,w)); old=dp[i].get(b+x)
                dp[i][b+x]=tuple(max(a,c) for a,c in zip(z,old)) if old is not None else z
    def regret(v):
        return max(o-t for o,t in zip(opts,v))
    def total(plan):
        return tuple(sum(val[i][x][j] for i,x in enumerate(plan)) for j in range(3))
    candidates=[tuple(points[s]['plan']) for s in STATES]
    candidates.append(tuple(m08.baseline(channels,budget,'even_total_units')))
    choice=min(candidates,key=lambda p:(regret(total(p)),p))
    best=regret(total(choice)); nodes=0
    interrupted=False

    @lru_cache(maxsize=None)
    def minimum_suffix(i,b):
        # Membership in the dynamic-programming table proves an exact-budget
        # completion exists. Lowest feasible units in channel-ID order give a
        # lower lexicographic bound for any descendant of this prefix.
        if i==n:return ()
        x=next(x for x in val[i] if b-x in dp[i+1])
        return (x,)+minimum_suffix(i+1,b-x)

    def walk(i,b,sofar,path):
        nonlocal choice,best,nodes,interrupted
        if nodes>=node_limit:
            interrupted=True
            return
        nodes+=1
        upper=dp[i].get(b)
        if upper is None:
            return
        lower=regret(tuple(a+c for a,c in zip(sofar,upper)))
        if lower>best or (lower==best and path+minimum_suffix(i,b)>=choice):
            return
        if i==n:
            candidate=(regret(sofar),path)
            if candidate<(best,choice):best,choice=candidate
            return
        prefer=choice[i]
        xs=val[i] if lower==best else sorted(val[i],key=lambda z:(abs(z-prefer),z))
        for x in xs:
            if b-x not in dp[i+1]:
                continue
            v=val[i][x]
            walk(i+1,b-x,tuple(a+c for a,c in zip(sofar,v)),path+(x,))
            if interrupted:
                return
    walk(0,budget,(0,0,0),())
    return {'plan':list(choice),'worst_regret_milli':best,'nodes':nodes,
            'global_lower_bound_milli':0 if interrupted else best,
            'exact':not interrupted,'node_limit':node_limit,
            'tie_break':'Lexicographically smallest allocation tuple in sorted channel-ID order among equal minimax-regret optima',
            'tie_break_proven':not interrupted,
            'status':'Exact on this integer grid' if not interrupted else 'Search cap reached; feasible candidate only'}


def feasible(ob,channels,budget):
    return sum(ob)==budget and all(c['min_units']<=v<=c['max_units'] for c,v in zip(channels,ob))


def scenario_result(config,node_limit=MAX_NODES):
    try:
        unit,budget,channels=m08.validate(config)
    except ValueError as e:
        low=high=None
        try:
            low=max(1,sum(c['min_units'] for c in config['channels']))
            high=min(200,sum(c['max_units'] for c in config['channels']))
            if not all(0<=c['min_units']<=c['max_units']<=200 for c in config['channels']):
                low=high=None
        except (KeyError,TypeError):
            pass
        return {'state':'infeasible_or_invalid','reason':str(e),
                'allowed_budget_units':[low,high] if low is not None and low<=high else None}
    baseline=m08.allocate(config)
    ordered=[c['id'] for c in channels]
    optimals={s:{'plan':[baseline['scenario_checks'][s]['reoptimized_units'][k] for k in ordered],
                 'optimum_milli':baseline['scenario_checks'][s]['oracle_optimum_milli']} for s in STATES}
    r=robust(channels,budget,optimals,node_limit)
    plans={'even':m08.baseline(channels,budget,'even_total_units'),
           **{s:optimals[s]['plan'] for s in STATES},'minimax_regret':r['plan']}
    comp={}
    for label,plan in plans.items():
        if not feasible(plan,channels,budget):
            raise RuntimeError('Allocation violates budget equality or channel constraints')
        responses={s:m08.objective(channels,plan,s) for s in STATES}
        regrets={s:optimals[s]['optimum_milli']-responses[s] for s in STATES}
        if min(regrets.values())<0:
            raise RuntimeError('Candidate exceeds separately verified exact state optimum')
        comp[label]={'allocation_units':dict(zip(ordered,plan)),'responses_milli':responses,
                     'regret_milli':regrets,'max_regret_milli':max(regrets.values()),
                     'spend_dollars':unit*sum(plan),'budget_equal':sum(plan)==budget,
                     'constraints_satisfied':True}
    lo=max(1,sum(c['min_units'] for c in channels))
    hi=min(200,sum(c['max_units'] for c in channels))
    sweep=[]
    for b in sorted({budget-4,budget-2,budget,budget+2,budget+4}):
        if not lo<=b<=hi:
            sweep.append({'units':b,'feasible':False});continue
        row={}
        for s in STATES:
            x=m08.optimum(channels,b,s)
            v=m08.objective(channels,x,s)
            if not feasible(x,channels,b) or v!=m08.dynamic_oracle(channels,b,s):
                raise RuntimeError('Budget sweep failed exact verification')
            row[s]=v
        sweep.append({'units':b,'feasible':True,'optimized_response_milli':row})
    return {'state':'feasible','channels':channels,'budget_units':budget,'unit_dollars':unit,
            'budget_dollars':budget*unit,'allowed_budget_units':[lo,hi],
            'policies':comp,'robust_verification':r,'sensitivity':sweep,
            'oracle_parity_separable':baseline['exact_oracle_parity']}


def compare(config_a,config_b,provenance=None):
    a,b=[scenario_result(x) for x in (config_a,config_b)]
    comparison={'matching_assumptions_and_grid':None,'same_selected_plan':None,'B_minus_A_base_milli':None}
    if a['state']==b['state']=='feasible':
        comparable=a['channels']==b['channels'] and a['unit_dollars']==b['unit_dollars']
        comparison['matching_assumptions_and_grid']=comparable
        if comparable:
            comparison['B_minus_A_base_milli']=b['policies']['base']['responses_milli']['base']-a['policies']['base']['responses_milli']['base']
        comparison['same_selected_plan']=a['policies']['minimax_regret']['allocation_units']==b['policies']['minimax_regret']['allocation_units']
    if provenance and "assumptions" in provenance:
        threshold=provenance["assumptions"]["regret_cap_milli"]
        for result in (a,b):
            result["uncertainty_guard"]=ops.guard(result,threshold)
    return {'schema':'m08.forge.compare.v1','A':a,'B':b,'comparison':comparison,'provenance':provenance or {},
            'scope':'Hypothetical offline assumptions only. No causal inference, live data, profit, ROI, recommendations or execution.',
            'semantics':'Integer equal-spend constraints. Low/base/high are not probabilities or confidence bounds. Minimax regret minimizes the greatest loss versus state-specific optimum; correlated or out-of-grid realities are not modeled.'}

CSS="""body{margin:0 auto;padding:1rem;max-width:72rem;background:#eff4ef;color:#183029;font:16px/1.55 system-ui}
h1{font-size:clamp(1.8rem,6vw,2.9rem);line-height:1.1;margin:.3rem 0}h2,h3{line-height:1.18}
section,form{border:1px solid #bfcfc6;border-radius:.85rem;background:#fff;padding:1rem;margin:1rem 0}
.budgets,.actions{display:flex;gap:.65rem;flex-wrap:wrap}.cards{display:grid;gap:1rem;grid-template-columns:repeat(auto-fit,minmax(min(100%,25rem),1fr))}
fieldset{min-width:0;border:1px solid #adc4ba;border-radius:.6rem;margin:1rem 0;padding:.75rem}legend{font-weight:bold}.budgets label{display:flex;flex-direction:column}
.scroll{overflow:auto}table{border-collapse:collapse;width:100%;margin:.65rem 0}th,td{padding:.4rem .45rem;text-align:left;border-bottom:1px solid #d2ddd7}
caption{font-weight:bold;text-align:left}input,button{font:inherit;padding:.35rem;max-width:100%;border:1px solid #40756a;border-radius:.3rem}
input[type=number]{width:5.1rem}input[type=text]{width:7rem}button{background:#185748;color:#fff}.alt{background:#e2efe9;color:#174c3b}
a{color:#125849}.pill{border-radius:2rem;background:#d7ecdf;padding:.18rem .55rem}.warning{border-left:.3rem solid #a55f22;padding-inline-start:.7rem}
code{overflow-wrap:anywhere}.cards>section{min-width:0}textarea{max-width:100%;box-sizing:border-box}.cal-editor label{display:grid;margin:.4rem 0}.cal-editor textarea{width:100%;min-height:7rem}.cal-editor input{width:12rem}.cal-editor input[type=checkbox]{width:auto}
svg{width:100%;height:auto;display:block}:focus-visible{outline:3px solid #176f9e;outline-offset:2px}
"""


def table(cap,headers,rows):
    heads=''.join(f'<th scope="col">{escape(str(h))}</th>' for h in headers)
    body=''.join('<tr>'+''.join(f'<td>{escape(str(v))}</td>' for v in r)+'</tr>' for r in rows)
    return (f'<div class="scroll" tabindex="0"><table><caption>{escape(cap)}</caption>'
            f'<thead><tr>{heads}</tr></thead><tbody>{body}</tbody></table></div>')


def sweep_plot(rows):
    p=[r for r in rows if r['feasible']]
    if not p:return '<p>No feasible sweep point.</p>'
    lo,hi=p[0]['units'],p[-1]['units']
    ymax=max(1,max(r['optimized_response_milli']['high'] for r in p))
    svg=[]
    for s,color in zip(STATES,('#956032','#14645c','#6154a2')):
        coords=[]
        for row in p:
            x=45+470*(row['units']-lo)/max(hi-lo,1)
            y=120-100*row['optimized_response_milli'][s]/ymax
            coords.append(f'{x:.2f},{y:.2f}')
            svg.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="2.5" fill="{color}"/>')
        svg.append(f'<polyline points="{" ".join(coords)}" fill="none" stroke="{color}" stroke-width="2"/>')
    return ('<svg viewBox="0 0 545 145" role="img" aria-label="Hypothetical response curves by exact budget; numeric values follow">'
            f'<path d="M45 20 V120 H515" fill="none" stroke="#85958d"/>{"".join(svg)}'
            f'<text x="4" y="20" font-size="10">{ymax/1000:.1f}</text>'
            f'<text x="41" y="140" font-size="10">{lo} units</text>'
            f'<text x="478" y="140" font-size="10">{hi} units</text></svg>')


def editor(tag,cfg):
    def field(key,label,value,kind='number',lim=1000000):
        attr=f'min="0" max="{lim}"' if kind=='number' else 'maxlength="24"'
        return f'<input aria-label="{escape(label)}" name="{tag}.{key}" type="{kind}" {attr} value="{escape(str(value),quote=True)}">'
    rows=''
    chan=cfg.get('channels',[])
    chan=chan[:6] if isinstance(chan,list) else []
    for i in range(6):
        c=chan[i] if i<len(chan) and isinstance(chan[i],dict) else {}
        cs=c.get('starts',{})
        cs=cs if isinstance(cs,dict) else {}
        fs=[field(f'{i}.id',f'{tag} row {i+1} channel',c.get('id',''),'text')]
        fs += [field(f'{i}.{k}',f'{tag} row {i+1} {k}',(cs if k in STATES else c).get(k,''),
                     lim=200 if k.endswith('units') else 1000000)
               for k in ('min_units','max_units',*STATES,'decrement')]
        rows+='<tr>'+''.join(f'<td>{x}</td>' for x in fs)+'</tr>'
    heads=''.join(f'<th scope="col">{x}</th>' for x in ('Channel ID','Minimum','Maximum','Low start','Base start','High start','Decrement'))
    return (f'<fieldset><legend>Scenario {tag} · editable assumptions</legend><div class="budgets"><label>Budget (units)'
            +field('budget',f'{tag} budget units',cfg.get('budget_units',''),lim=200)+'</label><label>Cost per unit (USD)'
            +field('unit',f'{tag} cost per unit',cfg.get('unit_dollars',''),lim=10000)+'</label></div>'
            f'<div class="scroll" tabindex="0"><table><caption>One row per channel; blank rows optional</caption><thead><tr>{heads}</tr>'
            f'</thead><tbody>{rows}</tbody></table></div></fieldset>')


def channel_curves(channels):
    blocks=[]
    for c in channels:
        lo,hi=c['min_units'],c['max_units']
        pts=[dict(units=n,feasible=True,optimized_response_milli={k:m08.oracle_value(c,n,k) for k in STATES})
             for n in range(lo,hi+1)]
        bins=sorted({lo,hi,(lo+hi)//2})
        sample=[[q,*[f'{m08.oracle_value(c,q,k)/1000:,.3f}' for k in STATES]] for q in bins]
        blocks.append(f'<details><summary>{escape(c["id"])} · response assumptions</summary>'
                      +sweep_plot(pts)+table('Cumulative hypothetical response samples',('Allocation','Low','Base','High'),sample)
                      +'</details>')
    return '<h3>Channel response curves</h3>'+''.join(blocks)


def report_panel(name,result):
    e=lambda a:escape(str(a))
    if result['state']!='feasible':
        hint= f' Current legal budget interval: {e(result["allowed_budget_units"])}.' if result['allowed_budget_units'] else ''
        return f'<section><h2>Scenario {name}</h2><p class="warning"><strong>Not solved.</strong> {e(result["reason"])}.{hint}</p></section>'
    show=lambda v:f'{v/1000:,.3f}'
    policies=result['policies'];r=result['robust_verification']
    g=result.get("uncertainty_guard")
    names={"within_cap_feasible_candidate":"Feasible policy meets the cap",
           "above_cap_proven":"No policy meets this cap on the stated grid",
           "undetermined":"Undetermined within the search bound"}
    guard=(f'<p class="warning">Uncertainty guard: {names[g["status"]]} · user cap {show(g["cap_milli"])}.</p>' if g else "")
    ids=[c['id'] for c in result['channels']]
    rows=[]
    for p in POLICIES:
        x=policies[p]
        rows.append([p.replace('_',' '),*[x['allocation_units'][i] for i in ids],
                     *[show(x['responses_milli'][s]) for s in STATES],show(x['max_regret_milli'])])
    srows=[[x['units'],*[show(x['optimized_response_milli'][s]) if x['feasible'] else 'Infeasible' for s in STATES]] for x in result['sensitivity']]
    return (f'<section><h2>Scenario {name} · {result["budget_units"]} units</h2>'
            f'<p><span class="pill">Feasible · model budget balances</span> USD {result["budget_dollars"]:,} hypothetical, not actual spend. '
            f'Allowed interval {result["allowed_budget_units"][0]}–{result["allowed_budget_units"][1]} units.</p>'
            f'<p>Scenario-specific optimization agrees with independent DP. Robust policy: {e(r["status"])} '
            f'({r["nodes"]:,} nodes). Worst regret {show(r["worst_regret_milli"])}; lower bound {show(r["global_lower_bound_milli"])}.</p>'
            f'<p>{e(r["tie_break"])}. {"The tie rule was verified, not uniqueness or superiority over tied allocations." if r["tie_break_proven"] else "Search cap reached: the tie rule is not certified for this candidate."}</p>'
            +guard+table('Allocation units and hypothetical response',('Policy',*ids,'Low','Base','High','Worst regret'),rows)
            +'<h3>At alternate budgets</h3>'+sweep_plot(result['sensitivity'])
            +table('Exact reoptimization by state',('Budget units','Low','Base','High'),srows)
            +channel_curves(result['channels'])+'</section>')


CAL_FORM="""<section id="response-check"><h2>Check out-of-sample response uncertainty</h2>
<p>Optional, separate from allocations. Use only aggregate forecasts made before outcomes, with comparable outcomes and distinct calibration and validation cases. No files are retained. Low/base/high curves are not a probabilistic interval.</p>
<p><a href="/fictional-response.csv">Download fictional calibration fixture</a> · Sample settings: target slice <code>fictional-media</code>, forecast 12000 milli-response.</p>
<form action="/response-check" method="post" class="cal-editor">
<label>Response case CSV<textarea name="cases" maxlength="9000" required placeholder="cohort,case_alias,slice,forecast_milli,observed_milli"></textarea></label>
<label>Target slice alias <input name="target" maxlength="30" required></label>
<label>Candidate forecast in milli-response <input name="forecast" type="number" min="0" max="200000000" required></label>
<label>Coverage level <select name="coverage"><option>80</option><option selected>90</option><option>95</option></select></label>
<label>Data origin <select name="source"><option value="fictional">Fictional rehearsal</option><option value="operator-authorized">Operator-authorized aggregates</option></select></label>
<p><label><span><input name="comparable" type="checkbox" value="yes"> Forecasts predate outcomes and use the same policy, slice, units and measurement window.</span></label></p>
<div class="actions"><button name="output" value="view">Check response uncertainty</button><button name="output" value="json" class="alt">Download response check JSON</button></div>
</form></section>"""


def response_page(result=None,error=None):
    out=(f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
         f'<title>M08 · Response uncertainty</title><style>{CSS}</style></head><body><main>'
         '<p><a href="/">Back to allocation workbench</a></p><h1>Response uncertainty check</h1>')
    if error:
        return out+'<section role="alert" tabindex="-1" autofocus><h2>No interval calculated</h2><p>'+escape(error)+'</p></section>'+CAL_FORM+'</main></body></html>'
    e=escape
    a=result["validation_holdout"]
    span=result["interval_milli"]
    interval=f'{span[0]:,} to {span[1]:,} milli-response' if span else 'Withheld'
    note=f'{a["covered"]}/{a["total"]} covered on the separate validation cohort' if a else 'No comparable holdout audit'
    return (out+f'<section><h2>{e(interval)}</h2><p>Input class: <strong>{e(result["source_class"])}</strong>. '
            f'{e(note)}. Target nominal level {result["coverage_target_percent"]}%.</p>'
            +'<ul>'+''.join(f'<li>{e(x)}</li>' for x in result["withheld_reasons"]+result["warnings"])+'</ul>'
            +f'<p>{e(result["note"])}</p><p>Source SHA-256 <code>{result["source_sha256"]}</code></p></section>'
            +CAL_FORM+'</main></body></html>')



def page(config_a,config_b,result,error=None,controls=False,form_meta=None):
    top=(f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
         f'<title>M08 | Campaign Allocation Workbench</title><style>{CSS}</style></head><body><main><p>M08 · Marketing operations research</p>'
         '<h1>Campaign Allocation Workbench</h1><p>Compare hypothetical budgets under hard constraints and uncertain assumptions. This tool cannot spend money or predict sales.</p>')
    if error:
        top+=f'<p class="warning" tabindex="-1" autofocus role="alert"><strong>Input not accepted:</strong> {escape(str(error))}. No allocation is displayed or exported for this request.</p>'
    if controls:
        top+='<p><a href="#response-check">Response uncertainty and holdout checks</a> · <a href="/archived-calibration">Review actual archive calibration</a></p>'
        meta=form_meta if form_meta is not None else result["provenance"].get("assumptions",{"basis":"fictional","reference":"legacy-local","regret_cap_milli":300})
        options="".join('<option value="'+k+'"'+(' selected' if k==meta["basis"] else '')+'>'+k+'</option>' for k in ops.KINDS)
        top+=('<form action="/" method="post"><h2>Reopen saved assumptions</h2>'
              '<p>Paste the contents of a saved M08 v2 JSON file. Reopening verifies its checksum and re-solves locally.</p>'
              '<label for="scenario-upload">Saved scenario JSON</label><textarea id="scenario-upload" name="saved" rows="3" maxlength="12000"></textarea> '
              '<button name="action" value="reopen">Reopen scenario</button></form>')
        if result is not None:top+='<nav aria-label="Page navigation"><a href="#comparison">Jump to comparison</a></nav>'
        top+=('<form action="/" method="post"><h2>Edit budget and response curves</h2><p>Starts and decrement are milli-response. '
              'A curve begins at its stated marginal and declines until zero. Add or remove rows as needed.</p>'
              +'<fieldset><legend>Shared source declaration and uncertainty guard</legend>'
              '<p>Use a fictional or approved aggregate alias, not a client, account or URL. Binding identifies the exact declared inputs, not source validity.</p>'
              '<label>Basis <select name="basis">'+options+'</select></label> '
              '<label>Source alias <input name="reference" maxlength="40" value="'+escape(meta["reference"],quote=True)+'"></label> '
              '<label>Maximum acceptable regret (milli-response) <input name="regret_cap" type="number" min="0" max="200000000" value="'+str(meta["regret_cap_milli"])+'"></label></fieldset>'
              +editor('A',config_a)+editor('B',config_b)
              +'<div class="actions"><button name="action" value="run">Analyze scenarios</button>'
              '<button name="action" value="assumptions" class="alt">Save assumptions JSON</button>'
              '<button name="action" value="report" class="alt">Download evidence JSON</button>'
              '<button name="action" value="csv" class="alt">Download policy CSV</button></div></form>')
    if error:return top+"</main></body></html>"
    if result is None:
        return (top+'<section class="panel"><h2>No allocation calculated</h2>'
                '<p>The editor is prefilled with input assumptions only. Choose <strong>Analyze scenarios</strong> or explicitly reopen a saved scenario to calculate a hypothetical comparison. Nothing is spent.</p></section>'+ (CAL_FORM if controls else '') +'</main></body></html>')
    a=result['A'];b=result['B'];c=result['comparison'];k=c['B_minus_A_base_milli']
    p=result["provenance"]
    label=(f'<p>Source declaration: {escape(p["assumptions"]["basis"])} / {escape(p["assumptions"]["reference"])}. '
           f'Assumptions digest: <code>{p["content_sha256"]}</code>. Not authenticated or calibrated.</p>' if "content_sha256" in p else "")
    note=f'B minus A: {k/1000:,.3f} base-response units under identical grid size and curves.' if k is not None else 'Raw differences are withheld when curves or grid differ, or if an input is infeasible.'
    return (top+f'<section id="comparison"><h2>Comparison</h2>{label}<p>{escape(note)}</p><p>{escape(result["semantics"])}</p></section>'
            f'<div class="cards">{report_panel("A",a)}{report_panel("B",b)}</div>' + (CAL_FORM if controls else '') + '</main></body></html>')


def parse_form(params,tag):
    def get(k):
        entries=params.get(tag+'.'+k,[''])
        if len(entries)!=1:raise ValueError('Repeated form parameter')
        return entries[0]
    out=[]
    for i in range(6):
        fields={k:get(f'{i}.{k}') for k in ('id','min_units','max_units',*STATES,'decrement')}
        if not any(fields.values()):continue
        c={k:as_int(fields[k],k) for k in ('min_units','max_units','decrement')}
        c['id']=fields['id'];c['starts']={s:as_int(fields[s],s) for s in STATES}
        out.append(c)
    return {'unit_dollars':as_int(get('unit'),'dollar grid unit'),'budget_units':as_int(get('budget'),'budget units'),'channels':out}



def recover_form(values,defaults):
    """Recover only bounded editor cells, never echo arbitrary uploaded JSON."""
    def safe(name,pattern):
        got=values.get(name,[])
        return got[0] if len(got)==1 and re.fullmatch(pattern,got[0],re.ASCII) else ""
    numeric=r"[0-9]{1,9}"
    identifier=r"[a-z0-9][a-z0-9-]{0,23}"
    recovered=[]
    for tag in ("A","B"):
        cfg={"unit_dollars":safe(tag+".unit",numeric),"budget_units":safe(tag+".budget",numeric),"channels":[]}
        for i in range(6):
            stem=f"{tag}.{i}."
            cfg["channels"].append({"id":safe(stem+"id",identifier),
                **{k:safe(stem+k,numeric) for k in ("min_units","max_units","decrement")},
                "starts":{k:safe(stem+k,numeric) for k in STATES}})
        recovered.append(cfg)
    basis=safe("basis",r"[a-z-]{1,35}")
    return (*recovered,{"basis":basis if basis in ops.KINDS else defaults["basis"],
             "reference":safe("reference",r"[a-z0-9][a-z0-9-]{0,39}"),"regret_cap_milli":safe("regret_cap",numeric)})

def portable(a,b):
    return {'schema':'m08.forge.assumptions.v1','A':a,'B':b}


def export_rows(result):
    out=io.StringIO(newline=''); w=csv.writer(out)
    w.writerow(['scenario','policy','channel','allocated_units','total_policy_spend_usd','state','assumed_response_milli','regret_milli'])
    for side in ('A','B'):
        for p,v in result[side].get('policies',{}).items():
            for k,n in v['allocation_units'].items():
                for s in STATES:
                    w.writerow((side,p,k,n,v['spend_dollars'],s,v['responses_milli'][s],v['regret_milli'][s]))
    return out.getvalue()


def serve(configs,port,provenance):
    defaults=provenance.get("assumptions",{"basis":"fictional","reference":"legacy-local","regret_cap_milli":300})
    class Handler(BaseHTTPRequestHandler):
        def allowed(self):
            if self.headers.get_all('Host',[])!=[f'127.0.0.1:{self.server.server_port}']:
                self.send_error(403);return False
            if len(self.path)>2048:
                self.send_error(413);return False
            route=urlsplit(self.path)
            if route.path not in ('/','/response-check','/fictional-response.csv','/archived-calibration','/archived-calibration/view','/archived-calibration.json'):
                self.send_error(404);return False
            return True

        def write_payload(self,body,code=200,mime='text/html',name=None):
            raw=body.encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type',mime+'; charset=utf-8')
            self.send_header('Content-Length',str(len(raw)))
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
            if name:self.send_header('Content-Disposition',f'attachment; filename="{name}"')
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if not self.allowed():return
            route=urlsplit(self.path)
            if route.path in ('/archived-calibration','/archived-calibration/view','/archived-calibration.json'):
                if self.headers.get_all('Origin',[]) not in ([],[f'http://127.0.0.1:{self.server.server_port}']) or self.headers.get('Sec-Fetch-Site')=='cross-site':
                    self.send_error(403);return
                try:
                    if route.path=='/archived-calibration' and not route.query:
                        self.write_payload(archive_panel.page(CSS,table));return
                    q=parse_qs(route.query,strict_parsing=True,max_num_fields=2)
                    if set(q)!=archive_panel.FIELDS or any(len(x)!=1 for x in q.values()):
                        raise ValueError('Select a supplied level and cohort.')
                    values={k:v[0] for k,v in q.items()}
                    result=archive_panel.report(values)
                except (OSError,ValueError,TypeError,KeyError) as exc:
                    self.write_payload(archive_panel.page(CSS,table,error=str(exc)),422);return
                if route.path.endswith('.json'):
                    self.write_payload(dumps(result)+'\n',mime='application/json',name='m08-archive-calibration.json')
                else:self.write_payload(archive_panel.page(CSS,table,result,values))
                return
            if self.path=='/fictional-response.csv':
                self.write_payload((ROOT/'fixtures'/'fictional-response.csv').read_text(),mime='text/csv',name='m08-fictional-response.csv')
            elif self.path=='/':self.write_payload(page(*configs,None,controls=True,form_meta=defaults))
            else:self.send_error(404)

        def do_POST(self):
            if not self.allowed():return
            if self.headers.get_all('Origin',[])!=[f'http://127.0.0.1:{self.server.server_port}']:
                self.send_error(403);return
            if self.headers.get_content_type()!='application/x-www-form-urlencoded' or self.headers.get('Transfer-Encoding'):
                self.send_error(415);return
            if self.path not in ('/','/response-check'):self.send_error(405);return
            vals={}
            action=[]
            try:
                n=as_int(self.headers.get('Content-Length',''),'request body length')
                if not 0<n<=MAX_BODY or len(self.headers.get_all('Content-Length',[]))!=1:
                    self.send_error(413);return
                payload=self.rfile.read(n)
                if len(payload)!=n:raise ValueError("Incomplete form request.")
                vals=parse_qs(payload.decode('utf-8',errors='strict'),keep_blank_values=True,max_num_fields=100,
                               encoding="utf-8",errors="strict")
                if any(len(v)!=1 for v in vals.values()):
                    raise ValueError("Duplicate form field.")
                if self.path=='/response-check':
                    required={'cases','target','forecast','coverage','source','output'}
                    if not required<=set(vals)<=required|{'comparable'}:
                        raise ValueError('Fill the required response-check fields')
                    f={k:v[0] for k,v in vals.items()}
                    if f.get('comparable') not in (None,'yes') or f['output'] not in ('view','json'):
                        raise ValueError('Invalid response-check controls')
                    result=cal.check(f['cases'].encode(),f['target'],f['forecast'],int(f['coverage']),f['source'],f.get('comparable')=='yes')
                    if f['output']=='json':self.write_payload(dumps(result)+'\n',mime='application/json',name='m08-response-check.json')
                    else:self.write_payload(response_page(result))
                    return
                action=vals.get('action',[])
                if action not in (['reopen'],['assumptions'],['report'],['csv'],['run']):
                    raise ValueError('Choose an explicit local analysis, export or reopen action')
                if action==["reopen"]:
                    if set(vals)!={"saved","action"}:
                        raise ValueError("Only a saved scenario may be reopened.")
                    blob=vals["saved"][0].encode()
                    if not 0<len(blob)<=12000:
                        raise ValueError("Paste a scenario of at most 12 KB.")
                    pack=ops.reopen(strict_json(blob))
                    a,b=pack["A"],pack["B"]
                    answer=compare(a,b,{k:pack[k] for k in ("assumptions","content_sha256")})
                    self.write_payload(page(a,b,answer,controls=True));return
                a,b=[parse_form(vals,t) for t in ('A','B')]
                default=defaults
                cap_text=vals.get("regret_cap",[str(default["regret_cap_milli"])])[0]
                if not re.fullmatch(r"[0-9]{1,9}",cap_text):
                    raise ValueError("Enter a nonnegative integer regret cap.")
                meta=ops.settings({"basis":vals.get("basis",[default["basis"]])[0],
                      "reference":vals.get("reference",[default["reference"]])[0],
                      "regret_cap_milli":int(cap_text)})
                pack=ops.envelope(a,b,meta)
                if action==['assumptions']:
                    self.write_payload(dumps(pack),mime='application/json',name='m08-assumptions.json');return
                answer=compare(a,b,{k:pack[k] for k in ('assumptions','content_sha256')})
                if action==['report']:
                    self.write_payload(dumps(answer)+'\n',mime='application/json',name='m08-evidence.json');return
                if action==['csv']:
                    self.write_payload(export_rows(answer),mime='text/csv',name='m08-policy.csv');return
                self.write_payload(page(a,b,answer,controls=True))
            except (ValueError,TypeError,OverflowError,TimeoutError,RecursionError,csv.Error) as exc:
                if self.path=='/response-check':
                    self.write_payload(response_page(error=str(exc)),400);return
                recovery=(recover_form(vals,defaults) if vals and action!=["reopen"] and "saved" not in vals
                          else (*configs,defaults))
                a,b,meta=recovery
                self.write_payload(page(a,b,None,error=exc,controls=True,form_meta=meta),400)
            except RuntimeError:
                a,b,meta=recover_form(vals,defaults)
                self.write_payload(page(a,b,None,error='Independent solver disagreement; result refused',controls=True,form_meta=meta),500)
        def log_message(self,*_):pass

    class Server(HTTPServer):
        def get_request(self):
            conn,addr=super().get_request();conn.settimeout(4);return conn,addr
    with Server(('127.0.0.1',port),Handler) as server:
        print(f'M08 listening on http://127.0.0.1:{server.server_port}',flush=True)
        try:server.serve_forever()
        except KeyboardInterrupt:return


def main(argv):
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='command',required=True)
    for cmd in ('workbench','serve-workbench'):
        s=sub.add_parser(cmd)
        g=s.add_mutually_exclusive_group()
        g.add_argument('--config',type=Path);g.add_argument('--comparison',type=Path);g.add_argument('--assumptions-csv',type=Path)
        s.add_argument('--budget-units',type=int,default=24);s.add_argument('--unit-dollars',type=int,default=250)
        s.add_argument('--second-budget',type=int);s.add_argument('--format',choices=('json','html','csv'),default='json')
        s.add_argument('--port',type=int,default=8772)
    args=p.parse_args(argv)
    try:
        pack=None
        if args.comparison:
            raw=datafile(args.comparison);o=strict_json(raw)
            if isinstance(o,dict) and o.get('schema')==ops.SCHEMA:
                pack=ops.reopen(o)
            elif type(o) is not dict or set(o)!={'schema','A','B'} or o['schema']!='m08.forge.assumptions.v1':
                raise ValueError('Expected saved M08 assumptions JSON')
            a,b=o['A'],o['B']
            if type(a) is not dict or type(b) is not dict:raise ValueError('Expected two scenario objects')
        else:
            raw=datafile(args.config or args.assumptions_csv or DEFAULT)
            a=assumption_csv(raw,args.unit_dollars,args.budget_units) if args.assumptions_csv else strict_json(raw)
            if type(a) is not dict:raise ValueError('Expected a scenario object')
            second=args.second_budget if args.second_budget is not None else min(200,as_int(str(a.get('budget_units',24)),'budget')+2)
            b={**a,'budget_units':second}
        provenance={'source':'Local operator assumption file; no measured sales or attribution assumed' if
                    args.config or args.comparison or args.assumptions_csv else 'Fictional bundled assumptions',
                    'sha256':sha256(raw).hexdigest()}
        if pack is None:
            try:
                pack=ops.envelope(a,b,{"basis":"fictional" if not(args.config or args.comparison or args.assumptions_csv) else "unverified-local",
                                       "reference":"bundled-fictional" if not(args.config or args.comparison or args.assumptions_csv) else "local-unverified",
                                       "regret_cap_milli":300})
            except ValueError:
                pass  # The original CLI continues to show infeasible/invalid diagnostics.
        if pack:
            package_provenance={k:pack[k] for k in ("assumptions","content_sha256")}
            # A verified v2 package contains all source declarations that affect
            # its report; incidental JSON file serialization is not an assumption.
            if args.comparison and o.get("schema")==ops.SCHEMA:
                provenance=package_provenance
            else:
                provenance.update(package_provenance)
        if args.command=='serve-workbench':serve((a,b),args.port,provenance);return
        result=compare(a,b,provenance)
        print(dumps(result) if args.format=='json' else page(a,b,result) if args.format=='html' else export_rows(result))
    except (ValueError,TypeError,OSError,RecursionError,csv.Error) as e:
        p.error(str(e))
