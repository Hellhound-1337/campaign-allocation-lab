"""Read-only historical aggregate overlay for the existing M08 operator."""
from hashlib import sha256
from html import escape
import json
from pathlib import Path

from archive_calibration import ATTR, DOI, LICENSE, SCHEMA, METHODS, LEVELS, CSV_SHA
FILE=Path(__file__).resolve().parent/'fixtures'/'conjura-calibration-aggregate.json'
PIN='05c543a4afa446b1516506f18544c1e5a794c80266b2d0676573081c261d5949'
FIELDS={'level','cohort'}
DEFAULT={'level':'90','cohort':'all'}
NAMES={METHODS[0]:'Prior three same weekdays (median)',METHODS[1]:'Previous same weekday'}


def load(path=None):
    with (FILE if path is None else path).open('rb') as f:raw=f.read(32001)
    if len(raw)>32000 or sha256(raw).hexdigest()!=PIN:
        raise ValueError('Historical evidence fingerprint mismatch. No substitute data used.')
    bundle=json.loads(raw)
    if bundle.get('schema')!=SCHEMA or bundle.get('source_sha256')!=CSV_SHA:
        raise ValueError('Unexpected source schema. No substitute data used.')
    return bundle


def report(params,path=None):
    if set(params)!=FIELDS or params['level'] not in [str(x) for x in LEVELS]:
        raise ValueError('Choose an 80% or 90% nominal benchmark level.')
    view=load(path)
    if params['cohort'] not in ['all',*[str(i+1) for i in range(len(view['series']))]]:
        raise ValueError('Choose one supplied anonymous cohort or all cohorts.')
    selection=view['series'] if params['cohort']=='all' else [view['series'][int(params['cohort'])-1]]
    return {**view,'settings':dict(params),'aggregate_sha256':PIN,
            'series':[{**s,'results':[r for r in s['results'] if r['coverage_nominal']==int(params['level'])]} for s in selection]}


def page(css,render_table,result=None,params=None,error=''):
    e=lambda x:escape(str(x),quote=True)
    params=DEFAULT|(params or {})
    levels=''.join(f'<option value="{x}"'+(' selected' if str(x)==params['level'] else '')+f'>{x}% nominal</option>' for x in LEVELS)
    cohorts=''.join(f'<option value="{x}"'+(' selected' if x==params['cohort'] else '')+f'>{y}</option>' for x,y in [('all','All verified cohorts'),*[(str(i),f'Cohort {i}') for i in range(1,6)]])
    warning=f'<p role="alert" class="warning">{e(error)}</p>' if error else ''
    content=''
    if result:
        cohorts_rows=[]
        for s in result['series']:
            for r in s['results']:
                g='Withheld: material undercoverage' if r['operator_guard']=='withheld' else 'Historical guard passed'
                cohorts_rows.append((s['alias'],' – '.join(s['validation_dates']),NAMES[r['model']],
                  f'{r["validation_covered"]}/{r["validation_count"]}',f'{r["validation_first_half_covered"]}/42',
                  f'{r["validation_second_half_covered"]}/42',r['validation_mae_exact'],r['validation_mean_interval_width_exact'],g))
        content=render_table('Untouched validation results by forecast and anonymous cohort',
                             ['Cohort','Validation dates','Prior-only forecast','Covered','First 42','Final 42','MAE (orders, exact)',
                              'Mean width (orders, exact)','Review guard'],cohorts_rows)
        content=('<section id="archive-result" tabindex="-1"><h2>Actual archive results</h2>'+content+
                 f'<p>Source checksum <code>{CSV_SHA}</code>. Aggregate checksum <code>{PIN}</code>.</p><p>{e(result["scope"])}</p></section>')
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>M08 · Actual archive holdout</title>
<style>{css}
*{{box-sizing:border-box}}.skip{{position:absolute;transform:translateY(-150%)}}.skip:focus{{position:static;transform:none}}
section{{min-width:0;overflow-wrap:anywhere}}input,select,button{{max-width:100%}}table{{min-width:26rem}}
</style></head><body><a class="skip" href="#main">Skip to archive controls</a><main id="main" tabindex="-1"><p><a href="/">Back to allocation workbench</a></p>
<h1>Actual archive response uncertainty</h1><p>Compare measured coverage on later dated purchases. This does not fit response curves or change any budget recommendation.</p>
<section><h2>Choose an archived evaluation view</h2>{warning}<form method="get" action="/archived-calibration/view#archive-result">
<label for="level">Nominal coverage</label><select name="level" id="level">{levels}</select>
<label for="cohort">Anonymous cohort</label><select name="cohort" id="cohort">{cohorts}</select>
<button>Review archived calibration</button><button class="alt" formaction="/archived-calibration.json">Download aggregate JSON</button></form></section>
{content}<section><h2>Evidence and limits</h2><p>At each date use earlier observations only; earliest 224 days initialize, next 84 calibrate, next 84 validate. There is no retry against held-out results, no assumption of band reliability under shift, and no inference about actual availability or purchase attribution. First/last half and alternative weekday baseline expose sensitivity; forecasts reconstructed now were not published then.</p>
<p>Source: {ATTR} <a href="{DOI}">Figshare V3</a> · <a href="{LICENSE}">CC BY 4.0</a>. M08 filtered to U.S. dollar total-territory aggregate order counts, reconstructed two forecasts and reports anonymous derived summaries, not publisher data rows. No affiliation or endorsement.</p></section></main></body></html>'''
