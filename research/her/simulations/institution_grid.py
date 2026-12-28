"""Sensitivity sweep; no empirical optimization claim."""
from institutions import *
def run():
    rows=[]
    for i in range(9):
        for j in range(9-i):
            emp,cit=i/10,j/10
            sample=[simulate('32h','grid','central','low_leakage',s,(emp,cit)) for s in range(SEEDS)]
            rows.append({'employee_share':emp,'citizen_share':cit,'owner_share':round(1-emp-cit,3),'runs':len(sample),'joint_pass':float(np.mean([x['joint_pass'] for x in sample])),'inclusive_gini_benchmark':float(np.mean([x['inclusive_gini_benchmark'] for x in sample])),'cash_gini_benchmark':float(np.mean([x['cash_gini_benchmark'] for x in sample])),'zero_cash_benchmark':float(np.mean([x['zero_cash_benchmark'] for x in sample]))})
    with (ROOT/'institution_policy_grid.csv').open('w',newline='',encoding='utf8') as f:w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    eligible=[r for r in rows if r['joint_pass']>=.95]
    print(len(rows),'allocations',len(rows)*SEEDS,'runs',len(eligible),'meet 95% illustrative gate')
    if eligible:print('lowest benchmark cash Gini:',min(eligible,key=lambda r:r['cash_gini_benchmark']))
if __name__=='__main__':run()
