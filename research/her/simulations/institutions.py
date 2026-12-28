"""HER 0.9: conditional distribution, voluntary labor and public-budget leakage.
Synthetic comparative experiment, not evidence of actual behavioral parameters.
Uses two feasible capacity configurations of the v0.6 IO model at full target output.
"""
from pathlib import Path
from itertools import product
import csv, json, math
import numpy as np
from io_model import Params, evaluate
ROOT=Path(__file__).parent
N=1000; ELIGIBLE=600; OWNER_COUNT=50; LABOR_SHARE=.60
# After-tax capital income allocation: employee profit-sharing, equal citizen dividend, legacy owners (residual).
POLICIES={'concentrated':(0.,0.),'employee_sharing':(.60,0.),'citizen_dividend':(0.,.60),'hybrid':(.30,.40)}
# reservation cost median RUB/hour, lognormal sigma, additional income effect (dimensionless).
MOTIVATION={'supportive':(220,.35,.05),'central':(300,.35,.12),'adverse':(400,.45,.25)}
# Independent scenarios, not measured effects of an actual institution: leakage range and audit cash cost as shares of fund.
GOVERNANCE={'low_leakage':(0.,.03,.015),'medium_leakage':(.02,.07,.008),'high_leakage':(.08,.20,.002)}
CONFIGS={'32h':Params(hours=32,auto=1,productivity=1.25,energy_factor=1.7,capacity_factor=1.5,import_factor=1.4),'20h':Params(hours=20,auto=1,productivity=2,energy_factor=1.7,capacity_factor=1.5,import_factor=1.4)}
SEEDS=128

def gini(x):
    arr=np.sort(np.asarray(x,dtype=float));n=len(arr)
    if n==0 or min(arr)<0 or arr.sum()<=0:raise ValueError('invalid income array')
    return float((2*np.arange(1,n+1)-n-1)@arr/(n*arr.sum()))

def fiscal(fund,basic,leak_fraction,audit_fraction):
    if min(fund,basic,leak_fraction,audit_fraction)<0 or leak_fraction+audit_fraction>1:raise ValueError('invalid budget')
    leak=fund*leak_fraction;audit=fund*audit_fraction; delivered=min(basic,max(fund-leak-audit,0));reserve=fund-leak-audit-delivered
    assert abs(fund-leak-audit-delivered-reserve)<1e-6
    return leak,audit,delivered,reserve

def inputs(config):
    p=CONFIGS[config];r=evaluate(p);assert r['feasible']
    required=math.ceil(r['labor_hours']/(p.hours*46));assert required<=ELIGIBLE
    return p,r,required

def draw(seed):
    rng=np.random.default_rng(seed)
    eligible=rng.permutation(N)[:ELIGIBLE]
    owners=rng.permutation(N)[:OWNER_COUNT]
    z=rng.standard_normal(ELIGIBLE);leak_quantile=rng.random()
    return eligible,owners,z,leak_quantile

def simulate(config,policy,motivation,governance,seed,allocation=None):
    p,r,required=inputs(config); eligible,owners,z,u=draw(seed)
    emp,cit=POLICIES[policy] if allocation is None else allocation
    if min(emp,cit)<0 or emp+cit>1+1e-12:raise ValueError("invalid allocation")
    median,sigma,income_effect=MOTIVATION[motivation];low,high,audit_fraction=GOVERNANCE[governance]
    # All monetary quantities converted from million RUB/year to RUB/year.
    fund=r['public_fund']*1e6;target=r['basic']*1e6;pool=(1-p.tax)*r['nva']*1e6
    wage_pool=pool*LABOR_SHARE;capital=pool-wage_pool
    wage=wage_pool/required;bonus=emp*capital/required; equal_dividend=cit*capital/N
    rent=(1-emp-cit)*capital/OWNER_COUNT
    leakage,audit,basic,reserve=fiscal(fund,target,low+(high-low)*u,audit_fraction)
    # Potential workers value money differently. Benefits are not withdrawn if refusing paid work.
    # Additional nonlabor income raises reservation cost under this assumed coefficient;
    # incentives are fixed offers conditional on the target output, not realized income.
    passive=np.full(N,equal_dividend)+basic/N
    passive[owners]+=rent+leakage/OWNER_COUNT
    reservation=np.exp(np.log(median)+sigma*z)*p.hours*46+income_effect*passive[eligible]
    willing=(wage+bonus>=reservation); volunteers=int(willing.sum())
    # Full-production distribution benchmark at random roster, independent of volunteers.
    # Never present these incomes as realized when target supply/funding fails.
    cash=np.full(N,equal_dividend);cash[owners]+=rent+leakage/OWNER_COUNT
    cash[eligible[:required]]+=wage+bonus
    inclusive=cash+basic/N
    dist_error=cash.sum()-(pool+leakage)
    budget_error=fund-(leakage+audit+basic+reserve)
    labor_ok=volunteers>=required; budget_ok=basic>=target-1e-6
    return {'config':config,'policy':policy,'motivation':motivation,'governance':governance,'seed':seed,
        'required_workers':required,'volunteers':volunteers,'labor_pass':labor_ok,'budget_pass':budget_ok,'joint_pass':labor_ok and budget_ok,
        'guarantee_coverage':basic/target,'fiscal_reserve_mrub':reserve/1e6,'leakage_mrub':leakage/1e6,'audit_mrub':audit/1e6,
        'cash_gini_benchmark':gini(cash),'inclusive_gini_benchmark':gini(inclusive),'top_10_share_benchmark':np.sort(cash)[-100:].sum()/cash.sum(),
        'bottom_40_share_benchmark':np.sort(cash)[:400].sum()/cash.sum(),'zero_cash_benchmark':float(np.mean(cash==0)),
        'wage_annual':wage,'worker_bonus_annual':bonus,'citizen_dividend_annual':equal_dividend,'distribution_error_rub':dist_error,'budget_error_rub':budget_error}

def run():
    rows=[simulate(c,p,m,g,s) for c,p,m,g,s in product(CONFIGS,POLICIES,MOTIVATION,GOVERNANCE,range(SEEDS))]
    summary=[]
    for c,p,m,g in product(CONFIGS,POLICIES,MOTIVATION,GOVERNANCE):
        subset=[r for r in rows if (r['config'],r['policy'],r['motivation'],r['governance'])==(c,p,m,g)]
        stats={k:float(np.mean([r[k] for r in subset])) for k in ['volunteers','labor_pass','budget_pass','joint_pass','guarantee_coverage','cash_gini_benchmark','inclusive_gini_benchmark','top_10_share_benchmark','bottom_40_share_benchmark','zero_cash_benchmark','fiscal_reserve_mrub']}
        summary.append({'config':c,'policy':p,'motivation':m,'governance':g,'runs':len(subset),'required_workers':subset[0]['required_workers'],**stats})
    for name,data in [('institution_runs.csv',rows),('institution_summary.csv',summary)]:
        with (ROOT/name).open('w',newline='',encoding='utf8') as f:w=csv.DictWriter(f,fieldnames=data[0]);w.writeheader();w.writerows(data)
    parameters={'synthetic':True,'residents':N,'eligible':ELIGIBLE,'legacy_owners':OWNER_COUNT,'labor_share_net_private_income':LABOR_SHARE,'policies':POLICIES,'motivation':MOTIVATION,'governance':GOVERNANCE,'configs':{k:v.__dict__ for k,v in CONFIGS.items()},'seeds':list(range(SEEDS))}
    (ROOT/'institution_parameters.json').write_text(json.dumps(parameters,indent=2),encoding='utf8')
    print('runs',len(rows),'groups',len(summary)); print('max errors',max(abs(r['distribution_error_rub']) for r in rows),max(abs(r['budget_error_rub']) for r in rows))
    for r in summary:
        if r['motivation']=='central' and r['governance']=='low_leakage':print(r['config'],r['policy'],'volunteers',round(r['volunteers'],1),'worker requirement',r['required_workers'],'joint',round(r['joint_pass']*100,1),'cash gini',round(r['cash_gini_benchmark'],3),'inc gini',round(r['inclusive_gini_benchmark'],3),'zero cash',round(r['zero_cash_benchmark'],3))
    for g in GOVERNANCE:
        r=next(r for r in summary if (r['config'],r['policy'],r['motivation'],r['governance'])==('32h','hybrid','central',g));print(g,'budget pass',r['budget_pass'],'coverage',r['guarantee_coverage'],'joint',r['joint_pass'])
if __name__=='__main__':run()
