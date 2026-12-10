"""Offline split conformal response checks, independent of the budget solver."""
import csv
from fractions import Fraction
import io
import re
from hashlib import sha256

HEADER = ('cohort','case_alias','slice','forecast_milli','observed_milli')
MAX_CSV = 9000
SLUG=re.compile(r'[a-z][a-z0-9-]{0,29}\Z')
LEVELS=(80,90,95)
MIN_VALIDATION=12
MAX_RESPONSE=200_000_000
SOURCES=('fictional','operator-authorized')


def _quantity(value):
    if not re.fullmatch(r'[0-9]{1,9}',value) or int(value)>MAX_RESPONSE:
        raise ValueError('Forecast and observed response: enter an integer 0–200,000,000 in milli-response')
    return int(value)


def check(raw,target,forecast,coverage,source,comparable):
    if not 0<len(raw)<=MAX_CSV:raise ValueError('Paste a response CSV of at most 9,000 UTF-8 bytes')
    if not SLUG.fullmatch(target):raise ValueError('Use a simple target-slice alias; no names or identifiers')
    forecast=_quantity(forecast)
    if coverage not in LEVELS or source not in SOURCES or type(comparable)!=bool:raise ValueError('Select a supported coverage, source and comparison declaration')
    rows=csv.DictReader(io.StringIO(raw.decode('utf-8-sig'),newline=''),strict=True)
    if tuple(rows.fieldnames or ())!=HEADER:raise ValueError('Response CSV headers do not match the documented format')
    group={'calibration':[],'validation':[]}; other=0; aliases=set()
    for row in rows:
        if None in row or any(v is None for v in row.values()) or not SLUG.fullmatch(row['case_alias']) or not SLUG.fullmatch(row['slice']):
            raise ValueError('Use complete aggregate rows and simple aliases; no people or customer records')
        alias=row['case_alias']
        if alias in aliases:raise ValueError('Repeated case alias across input; calibration and validation cases must be distinct')
        aliases.add(alias)
        if len(aliases)>200 or row['cohort'] not in group:raise ValueError('At most 200 labelled calibration or validation cases')
        miss=abs(_quantity(row['forecast_milli'])-_quantity(row['observed_milli']))
        if row['slice']==target:group[row['cohort']].append(miss)
        else:other+=1
    scores=sorted(group['calibration'])
    validation=group['validation']
    n=len(scores)
    k=((n+1)*coverage+99)//100
    withheld=[];warning=[];audit=None
    if not comparable:withheld.append('Comparable measurement, forecast before outcome, and same policy/time horizon are not attested.')
    if n<12 or k>n:withheld.append('Too few matching calibration cases for the chosen level; no extrapolation.')
    q=None
    if n>=12 and k<=n:
        q=scores[k-1]
        if len(validation)<MIN_VALIDATION:
            withheld.append('At least 12 separate matching validation cases are required for this operator guard.')
        else:
            hits=sum(x<=q for x in validation)
            audit={'covered':hits,'total':len(validation),'rate':hits/len(validation),
                   'required_operator_guard_rate':(coverage-10)/100}
            if Fraction(hits,len(validation))<Fraction(coverage-10,100):
                withheld.append('Holdout undercoverage triggered the predeclared 10-point degradation guard.')
    if other:warning.append('Other slices were excluded; widen only after defining a comparable cohort.')
    if source=='fictional':warning.append('Fictional rehearsal only; synthetic coverage is not operational evidence.')
    if comparable:warning.append('The file cannot validate chronological order, independence, or the declared comparable population.')
    return {'schema':'m08.response-calibration.v1','source_class':source,'target_slice':target,
            'source_sha256':sha256(raw).hexdigest(),'input_cases_total':len(aliases),
            'matching_calibration_cases':n,'matching_validation_cases':len(validation),'excluded_other_slice_cases':other,
            'coverage_target_percent':coverage,'absolute_residual_rank':k,'validation_holdout':audit,
            'forecast_milli':forecast,'guard_state':'withheld' if withheld else 'conditional',
            'radius_milli':q if not withheld else None,
            'interval_milli':[max(0,forecast-q),forecast+q] if not withheld else None,
            'withheld_reasons':withheld,'warnings':warning,
            'note':'Calibration uses only pre-outcome forecast errors in matching calibration rows. Validation never selects or adjusts the radius. Exchangeable future error is an assumption; this is not a probability for this campaign or a causal, ROI, or spending estimate.'}
