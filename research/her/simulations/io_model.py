"""Synthetic open regional Leontief model, constant prices, million RUB/year.
No empirical calibration. Python 3 + NumPy; SciPy for constrained recovery.
"""
from dataclasses import dataclass, replace
from pathlib import Path
import csv, json, itertools
import numpy as np
from scipy.optimize import linprog
ROOT = Path(__file__).parent
S = ['food','energy','industry','construction','transport','health','education','services']
# Rows supplier, columns producer; domestic intermediate expense per unit output.
A = np.array([
 [.10,.00,.01,.00,.00,.02,.02,.02],
 [.05,.09,.07,.04,.08,.03,.03,.03],
 [.06,.09,.12,.17,.10,.08,.03,.06],
 [.02,.04,.03,.05,.03,.02,.02,.02],
 [.04,.03,.05,.04,.05,.02,.01,.03],
 [.00,.00,.00,.00,.00,.01,.00,.00],
 [.00,.00,.01,.00,.00,.01,.02,.01],
 [.04,.06,.06,.05,.06,.08,.07,.10]])
M = np.array([.12,.10,.20,.12,.16,.12,.05,.10]) # imported intermediate cost share
B = np.array([144,48,48,96,24,48,36,36.]) # v0.4 total public guarantees 480/year
C = np.array([36,12,60,24,24,12,12,60.])   # illustrative private final demand 240
E = np.array([120,30,390,40,70,0,0,310.])    # potential external sales 960; NOT contracted
D = np.array([.20,.04,.35,.05,.05,.08,.02,.10]) # final imports share
K = np.array([200,250,450,1900,150,180,120,100.])
DELTA = np.array([.06,.05,.09,.025,.10,.06,.05,.12])
DEP = K@DELTA
REPLACE_MIX = np.array([0,0,.60,.40,0,0,0,0])
AUTO_MIX = np.array([0,0,.78,0,0,0,0,.22])
H = np.array([530,340,520,760,750,1350,1450,820.]) # hours / m RUB gross output
P = np.array([1.5,2.0,4.0,1.3,1.2,.6,.4,.7]) # local direct MWh / m RUB
SAVE = np.array([.35,.20,.50,.30,.35,.15,.15,.45]) # hypothetical maximum labor-saving
CAP = np.array([350,200,850,360,260,125,110,650.]) # max annual output in m RUB
@dataclass(frozen=True)
class Params:
    hours: float = 40
    workers: int = 600
    productivity: float = 1
    auto: float = 0 # installed fraction of assumed maximum technology
    new_auto: float = 0 # share purchased this year; must <= auto
    export_factor: float = 1
    energy_factor: float = 1
    import_factor: float = 1
    capacity_factor: float = 1
    tax: float = .45
    basic_factor: float = 1
    tech_cost: float = 200 # cost of full automation stock, m RUB

def system(p):
    if not (0<=p.new_auto<=p.auto<=1 and 0<=p.tax<=1 and p.workers>0 and p.hours>0 and p.productivity>0 and min(p.energy_factor,p.import_factor,p.capacity_factor,p.export_factor,p.basic_factor,p.tech_cost)>=0): raise ValueError('invalid params')
    # Model automation servicing cost as local service inputs plus imported parts;
    # constant prices and fixed recipe otherwise, no free labor reduction.
    a=A.copy();a[7,:]+=.015*p.auto
    m=M+.015*p.auto
    v=1-a.sum(axis=0)-m
    if (v<=0).any() or max(abs(np.linalg.eigvals(a)))>=1: raise ValueError('nonproductive recipe')
    inverse=np.linalg.inv(np.eye(8)-a)
    labor=H*(1-SAVE*p.auto)/p.productivity
    energy=P*(1+.15*p.auto)
    # 5-year straight-line equipment life; charge full annual replacement in steady state.
    dep=DEP+p.tech_cost*p.auto*.20
    replacement=DEP*REPLACE_MIX+p.tech_cost*p.auto*.20*AUTO_MIX
    expansion=p.tech_cost*p.new_auto*AUTO_MIX
    i=replacement+expansion
    return a,m,v,inverse,labor,energy,dep,i

def evaluate(p, fractions=(1.,1.,1.)):
    a,m,v,inv,labor,energy,dep,i=system(p)
    b=B*p.basic_factor*fractions[0];c=C*fractions[1];e=E*p.export_factor*fractions[2]
    f=b+c+i; final_import=D@f
    x=inv@((1-D)*f+e)
    imports=m@x+final_import
    gva=v@x; nva=gva-dep
    fund=p.tax*nva; pubgap=fund-b.sum()
    private_saving=(1-p.tax)*nva-c.sum()-(i.sum()-dep)
    trade=e.sum()-imports
    hours_avail=p.workers*p.hours*46
    labor_need=labor@x; energy_need=energy@x
    # imports limit is an independent quantity/value proxy at fixed base prices.
    import_cap=500*p.import_factor
    caps=CAP*p.capacity_factor
    gaps={'labor':hours_avail-labor_need,'energy':4000*p.energy_factor-energy_need,
          'capacity':min(caps-x),'import':import_cap-imports,'external':trade,
          'public':pubgap,'private':private_saving}
    tol=1e-7
    return dict(x=x, gva=gva,nva=nva,dep=dep,investment=i.sum(),basic=b.sum(),private=c.sum(),exports=e.sum(),imports=imports,net_exports=trade,public_fund=fund,public_balance=pubgap,private_saving=private_saving,labor_hours=labor_need,labor_available=hours_avail,energy_mwh=energy_need,energy_available=4000*p.energy_factor,min_capacity_margin=gaps['capacity'],balance_error=gva-(f.sum()+trade),flow_error=float(np.max(np.abs(x-a@x-((1-D)*f+e)))),saving_error=pubgap+private_saving-trade,feasible=all(g>=-tol for g in gaps.values()),failed=';'.join(k for k,g in gaps.items() if g < -tol),gaps=gaps)

def recovery(p, private_floor=0.):
    """Maximise guaranteed benefit fraction, then private consumption, then minimise exports.
    Full replacement + committed new investment mandatory; export sales can be curtailed.
    Each linear constraint is derived from accounting/physical slack at zero and unit fractions.
    No interpretation as equilibrium, only feasibility envelope under assumed inputs.
    """
    base=evaluate(p,(0,0,0)); keys=list(base['gaps'])
    # individual sector capacity margins required, not min(slack) affine approximation
    def slack(f):
        r=evaluate(p,f); return np.r_[[r['gaps'][k] for k in keys if k!='capacity'],CAP*p.capacity_factor-r['x']]
    intercept=slack((0,0,0)); coef=np.column_stack([slack(np.eye(3)[i])-intercept for i in range(3)])
    A_ub=-coef; b_ub=intercept
    res=linprog([-1,0,0],A_ub=A_ub,b_ub=b_ub,bounds=[(0,1),(private_floor,1),(0,1)],method='highs')
    if not res.success: return None
    bb=float(np.clip(res.x[0],0,1));res2=linprog([0,-1,0],A_ub=A_ub,b_ub=b_ub,bounds=[(bb,bb),(private_floor,1),(0,1)],method='highs')
    if not res2.success: return (res.x,evaluate(p,res.x))
    cc=float(np.clip(res2.x[1],0,1));res3=linprog([0,0,1],A_ub=A_ub,b_ub=b_ub,bounds=[(bb,bb),(cc,cc),(0,1)],method='highs')
    f=res3.x if res3.success else res2.x
    return (f,evaluate(p,f))

def scalar(r): return {k:v for k,v in r.items() if k not in ('x','gaps')}

def run():
    cases={'baseline':Params(),'32h':Params(hours=32),'20h':Params(hours=20),'20h_half_auto':Params(hours=20,auto=.5),'20h_full_auto':Params(hours=20,auto=1),'32h_full_auto':Params(hours=32,auto=1),'32h_auto_transition':Params(hours=32,auto=1,new_auto=1),'20h_auto_plus_25pct':Params(hours=20,auto=1,productivity=1.25),'export_minus_30':Params(export_factor=.7),'energy_minus_30':Params(energy_factor=.7),'imports_minus_30':Params(import_factor=.7),'workers_minus_20':Params(workers=480),'combined':Params(hours=32,auto=.5,export_factor=.7,energy_factor=.7,workers=480),'basic_plus_20':Params(basic_factor=1.2),'tax_55':Params(tax=.55),'expanded_32h':Params(hours=32,auto=1,productivity=1.25,energy_factor=1.7,import_factor=1.4,capacity_factor=1.5),'expanded_20h':Params(hours=20,auto=1,productivity=2,energy_factor=1.7,import_factor=1.4,capacity_factor=1.5),'expanded_transition':Params(hours=32,auto=1,new_auto=1,productivity=1.25,energy_factor=1.7,import_factor=1.4,capacity_factor=1.5)}
    results=[];sector_rows=[]
    for name,p in cases.items():
        r=evaluate(p);rec=recovery(p);rec_floor=recovery(p,.5)
        results.append({'scenario':name,**p.__dict__,**scalar(r),'recovery_basic_fraction':None if rec is None else rec[0][0],'recovery_private_fraction':None if rec is None else rec[0][1],'recovery_export_fraction':None if rec is None else rec[0][2],'recovery_feasible':False if rec is None else rec[1]['feasible'],'recovery_basic_with_private_floor_50pct':None if rec_floor is None else rec_floor[0][0]})
        for s,x,cap in zip(S,r['x'],CAP*p.capacity_factor): sector_rows.append({'scenario':name,'sector':s,'output_mrub':float(x),'capacity_mrub':float(cap)})
    for file,rows in [('io_scenarios.csv',results),('io_sectors.csv',sector_rows)]:
        with (ROOT/file).open('w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    grid=[]
    for hours,auto,prod,exports,tax in itertools.product([20,25,32,40],[0,.5,1],[.8,1,1.25],[.7,1],[.35,.45,.55]):
        p=Params(hours=hours,auto=auto,productivity=prod,export_factor=exports,tax=tax);r=evaluate(p)
        grid.append({**p.__dict__,**scalar(r)})
    with (ROOT/'io_grid.csv').open('w',newline='',encoding='utf8') as f:w=csv.DictWriter(f,fieldnames=grid[0]);w.writeheader();w.writerows(grid)
    conf={'units':'million RUB/year, hours/year, MWh/year; fixed hypothetical prices','sectors':S,'domestic_coefficients':A.tolist(),'intermediate_import_share':M.tolist(),'basic':B.tolist(),'private':C.tolist(),'export_max':E.tolist(),'final_import_share':D.tolist(),'capital_stock':K.tolist(),'depreciation_rate':DELTA.tolist(),'replacement_mix':REPLACE_MIX.tolist(),'automation_investment_mix':AUTO_MIX.tolist(),'labor_intensity':H.tolist(),'direct_energy_intensity':P.tolist(),'automation_max_save':SAVE.tolist(),'output_capacity':CAP.tolist(),'direct_energy_cap_mwh':4000,'intermediate_and_final_import_cap_mrub':500,'work_weeks':46,'residents':1000}
    (ROOT/'io_parameters.json').write_text(json.dumps(conf,indent=2),encoding='utf8')
    for r in results: print(r['scenario'], 'VA',round(r['gva'],1),'public',round(r['public_balance'],1),'labor',round(r['labor_hours']/1000,1),'trade',round(r['net_exports'],1),'failed',r['failed'] or 'NONE','recovery',r['recovery_basic_fraction'])
    print('grid feasible',sum(r['feasible'] for r in grid),'/',len(grid))
if __name__=='__main__': run()
