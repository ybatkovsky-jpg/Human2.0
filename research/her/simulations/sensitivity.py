import csv
from pathlib import Path
from budget import balance

def required_productivity(e,r,a,b):
    return b/(e*(1-r)*a)

def hours(g):
    return 40/(1+g)

if __name__ == '__main__':
    out=Path(__file__).with_name('sensitivity.csv')
    with out.open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['employment','productivity','allocation','balance','break_even_productivity'])
        for e in (.4,.5,.6,.7):
            for v in (120000,150000,187500,200000,250000):
                for a in (.3,.4,.5):
                    w.writerow([e,v,a,round(balance(1000,e,v,.25,a,30000)),round(required_productivity(e,.25,a,30000),2)])
    assert abs(required_productivity(.6,.25,.4,30000)-166666.6666667)<.001
    assert hours(1)==20
    print('60 scenarios; 2 assertions passed')
