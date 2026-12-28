"""Synthetic aggregate real-resource model; monetary units millions/year.
Not a forecast. Common shocks and parameter grid for all policy variants.
"""
import itertools,csv
POLICIES={'market':(.25,.22),'plan':(.40,.27),'resource':(.40,.25),'hybrid':(.40,.25)} # public share, investment target; no intrinsic productivity advantage
SHOCKS={'normal':(1,1,1),'energy':(.65,1,1),'trade':(1,.55,1),'labor':(1,1,.75),'combined':(.65,.55,.75),'persistent':(.8,.8,.85)}
def run(policy,shock,eff=1,leak=.03,dep=.05,years=50):
    tax,invest=POLICIES[policy]; K=3350.; reserve=0.; rows=[]
    for t in range(1,years+1):
        e,m,l=SHOCKS[shock] if (shock=='persistent' or 6<=t<=10) else (1,1,1)
        # Aggregate bottleneck; external inputs embedded in output ceiling, no separate trade account.
        output=min(1600*eff*l,1600*e,1600*m,.48*K)
        public=output*tax; loss=public*leak; available=public-loss+reserve
        guarantee=min(480,available); reserve=min(480,max(0,available-guarantee)); overflow=max(0,available-guarantee-reserve)
        private=output-public; investment=min(private,output*invest); consumption=private-investment+overflow
        old=K; K=K*(1-dep)+investment
        assert abs(output+ (rows[-1]['reserve'] if rows else 0)-loss-guarantee-reserve-investment-consumption)<1e-7
        assert abs(K-old*(1-dep)-investment)<1e-7
        rows.append(dict(year=t,output=output,coverage=guarantee/480,capital=K,reserve=reserve,investment=investment,private_consumption=consumption,loss=loss))
    return rows

def main():
    with open('simulations/dynamic_results.csv','w',newline='') as f:
        w=csv.writer(f);w.writerow(['policy','shock','efficiency','leak','depreciation','min_coverage','mean_coverage','years_full','final_capital','mean_private_consumption'])
        for p,s,e,l,d in itertools.product(POLICIES,SHOCKS,[.8,1,1.2],[0,.03,.12],[.05,.10]):
            r=run(p,s,e,l,d);w.writerow([p,s,e,l,d,min(x['coverage'] for x in r),sum(x['coverage'] for x in r)/50,sum(x['coverage']>=1-1e-9 for x in r),r[-1]['capital'],sum(x['private_consumption'] for x in r)/50])
if __name__=='__main__':main()
