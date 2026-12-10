"""Offline anonymized brand-day replay; no runtime download, asks or allocation."""
import argparse
from collections import defaultdict
import csv
from datetime import date,timedelta
from decimal import Decimal,InvalidOperation
from fractions import Fraction
from hashlib import sha256
import io
import json
from pathlib import Path
import statistics

import response_calibration as cal

CSV_BYTES=36_690_121
CSV_SHA='a5d117718d224e8d3b55fbd0a92c58ce9d68c3286574f73ccb892fa426bd2378'
DOI='https://doi.org/10.6084/m9.figshare.25314841.v3'
LICENSE='https://creativecommons.org/licenses/by/4.0/'
SCHEMA='m08-conjura-vintage-validation-1'
ATTR='Anderson, Anthony (2024). Multi-Region Marketing Mix Modelling (MMM) Dataset for Several eCommerce Brands. figshare. Dataset.'
METHODS=('three-weekday-median','previous-weekday')
LEVELS=(80,90)
FIRST=224
CAL=84
VAL=84
TOTAL=FIRST+CAL+VAL
HEADER='MMM_TIMESERIES_ID ORGANISATION_ID ORGANISATION_VERTICAL ORGANISATION_SUBVERTICAL ORGANISATION_MARKETING_SOURCES ORGANISATION_PRIMARY_TERRITORY_NAME TERRITORY_NAME DATE_DAY CURRENCY_CODE FIRST_PURCHASES FIRST_PURCHASES_UNITS FIRST_PURCHASES_ORIGINAL_PRICE FIRST_PURCHASES_GROSS_DISCOUNT ALL_PURCHASES ALL_PURCHASES_UNITS ALL_PURCHASES_ORIGINAL_PRICE ALL_PURCHASES_GROSS_DISCOUNT GOOGLE_PAID_SEARCH_SPEND GOOGLE_SHOPPING_SPEND GOOGLE_PMAX_SPEND GOOGLE_DISPLAY_SPEND GOOGLE_VIDEO_SPEND META_FACEBOOK_SPEND META_INSTAGRAM_SPEND META_OTHER_SPEND TIKTOK_SPEND GOOGLE_PAID_SEARCH_CLICKS GOOGLE_SHOPPING_CLICKS GOOGLE_PMAX_CLICKS GOOGLE_DISPLAY_CLICKS GOOGLE_VIDEO_CLICKS META_FACEBOOK_CLICKS META_INSTAGRAM_CLICKS META_OTHER_CLICKS TIKTOK_CLICKS GOOGLE_PAID_SEARCH_IMPRESSIONS GOOGLE_SHOPPING_IMPRESSIONS GOOGLE_PMAX_IMPRESSIONS GOOGLE_DISPLAY_IMPRESSIONS GOOGLE_VIDEO_IMPRESSIONS META_FACEBOOK_IMPRESSIONS META_INSTAGRAM_IMPRESSIONS META_OTHER_IMPRESSIONS TIKTOK_IMPRESSIONS DIRECT_CLICKS BRANDED_SEARCH_CLICKS ORGANIC_SEARCH_CLICKS EMAIL_CLICKS REFERRAL_CLICKS ALL_OTHER_CLICKS'.split()


def selected(reader):
    grouped=defaultdict(dict)
    organizations=defaultdict(set)
    invalid=set(); n=0
    for r in reader:
        n+=1
        if n>250000 or None in r or any(v is None for v in r.values()):raise ValueError('Unexpected archive row shape.')
        if r['TERRITORY_NAME'].strip().casefold()!='all territories' or r['CURRENCY_CODE'].strip()!='USD':continue
        sid=r['MMM_TIMESERIES_ID']
        organizations[sid].add(r['ORGANISATION_ID'])
        try:
            d=date.fromisoformat(r['DATE_DAY'])
            purchases=Decimal(r['ALL_PURCHASES'])
            if not purchases.is_finite() or not 0<=purchases<=200000 or purchases!=purchases.to_integral_value() or d in grouped[sid]:
                raise ValueError('missing, duplicate, or invalid outcome')
            grouped[sid][d]=int(purchases)
        except (ValueError,InvalidOperation):invalid.add(sid)
    chosen=[]; used=set(); too_short=0; duplicate=0
    for sid in sorted(grouped,key=lambda x:sha256(x.encode()).digest()):
        days=sorted(grouped[sid].items())
        if sid in invalid or len(organizations[sid])!=1:continue
        if len(days)<TOTAL or (days[TOTAL-1][0]-days[0][0]).days!=TOTAL-1:
            too_short+=1;continue
        org=next(iter(organizations[sid]))
        if org in used:duplicate+=1;continue
        if len(chosen)<5:
            chosen.append(days[:TOTAL]); used.add(org)
    return chosen,dict(archive_rows=n,filtered_series=len(organizations),invalid_series=len(invalid),
                       insufficient_or_gapped_series=too_short,duplicate_org_series=duplicate,chosen_series=len(chosen))


def predefined_forecast(values,i,method):
    if i<21 or method not in METHODS:raise ValueError('Unsupported forecast or insufficient past dates.')
    return values[i-7] if method==METHODS[1] else int(statistics.median([values[i-7],values[i-14],values[i-21]]))


def evaluate(days,method,p):
    y=[v for _,v in days]
    if len(y)!=TOTAL or p not in LEVELS:raise ValueError('Unexpected benchmark window.')
    # Existing operator calibration receives exact same opaque input in private memory.
    # No forecast case, source ID or daily count crosses the response boundary.
    scored=[(i,predefined_forecast(y,i,method),y[i]) for i in range(FIRST,TOTAL)]
    errors=[abs(f-v) for _,f,v in scored]
    rank=((CAL+1)*p+99)//100
    radius=sorted(errors[:CAL])[rank-1]
    b=io.StringIO()
    w=csv.writer(b,lineterminator='\n')
    w.writerow(cal.HEADER)
    for i,f,v in scored:w.writerow(('calibration' if i<FIRST+CAL else 'validation',f'case-{i}','brand',f*1000,v*1000))
    check=cal.check(b.getvalue().encode(),'brand','0',p,'operator-authorized',True)
    actual=errors[CAL:]
    half=VAL//2
    hits=sum(v<=radius for v in actual)
    assert check['validation_holdout']['covered']==hits
    assert check['guard_state']=='withheld' or check['radius_milli']==radius*1000
    return {'model':method,'coverage_nominal':p,'calibration_radius_orders':radius,'absolute_residual_rank':rank,
            'calibration_count':CAL,'validation_count':VAL,'validation_covered':hits,
            'validation_first_half_covered':sum(e<=radius for e in actual[:half]),
            'validation_second_half_covered':sum(e<=radius for e in actual[half:]),
            'validation_mae_exact':str(Fraction(sum(actual),VAL)),
            'validation_mean_interval_width_exact':str(Fraction(sum(f+radius-max(0,f-radius) for _,f,_ in scored[CAL:]),VAL)),
            'operator_guard':check['guard_state'],'withheld_reasons':check['withheld_reasons']}


def build(file):
    if not file.is_file() or file.is_symlink() or file.stat().st_size!=CSV_BYTES:raise ValueError('Use the pinned authorized local aggregate archive.')
    m=sha256()
    with file.open('rb') as stream:
        for block in iter(lambda:stream.read(512*1024),b''):m.update(block)
    if m.hexdigest()!=CSV_SHA:raise ValueError('Source archive fingerprint mismatch.')
    with file.open(encoding='utf-8-sig',newline='') as fp:
        reader=csv.DictReader(fp)
        if reader.fieldnames!=HEADER:raise ValueError('Archive fields changed; no unknown columns admitted.')
        chosen,stats=selected(reader)
    if not chosen:raise ValueError('No eligible anonymous cohort; refuse.')
    series=[]
    for n,days in enumerate(chosen,1):
        series.append(dict(alias='Cohort '+str(n),initial_dates=[days[0][0].isoformat(),days[FIRST-1][0].isoformat()],
                           calibration_dates=[days[FIRST][0].isoformat(),days[FIRST+CAL-1][0].isoformat()],
                           validation_dates=[days[FIRST+CAL][0].isoformat(),days[-1][0].isoformat()],
                           results=[evaluate(days,method,p) for method in METHODS for p in LEVELS]))
    return dict(schema=SCHEMA,source_sha256=CSV_SHA,citation=ATTR,doi=DOI,license=LICENSE,selection=stats,series=series,
        scope='Real dated web purchase counts; forecasts are retrospective, computed from earlier observation dates only, not published then or source-vintage authenticated. No ad spend, marketing response, budget decision, or causal estimate. Serial dependence and shift limit coverage interpretation.')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('private_source',type=Path)
    p.add_argument('new_aggregate',type=Path)
    x=p.parse_args()
    try:
        result=build(x.private_source)
        with x.new_aggregate.open('x') as out: json.dump(result,out,indent=2);out.write('\n')
    except (OSError,ValueError,csv.Error) as e:p.error(str(e))

if __name__=='__main__':main()
