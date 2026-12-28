import csv,itertools
from pathlib import Path

def balance(workers,hours,productivity,share,cost=40000):
    return workers*hours*46*productivity*share/12-1000*cost

def threshold(workers,hours,share,cost=40000):
    return 1000*cost*12/(workers*hours*46*share)

if __name__=='__main__':
    assert balance(600,20,3000,.4)==15200000
    assert abs(balance(600,20,threshold(600,20,.4),.4))<1e-6
    assert balance(600,20,0,.4)==-40000000
    with Path(__file__).with_name('community.csv').open('w',newline='') as f:
        w=csv.writer(f); w.writerow(['workers','hours','value_added_per_hour','public_share','monthly_balance'])
        for a in itertools.product([400,500,600,700],[20,25,30,40],[1000,2000,3000,4000],[.25,.4,.5]): w.writerow([*a,balance(*a)])
    print('3 assertions passed; 192 scenarios')
