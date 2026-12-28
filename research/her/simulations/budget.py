import csv
from pathlib import Path
def balance(n, employment, productivity, reserve, allocation, basic):
    return n*employment*productivity*(1-reserve)*allocation-n*basic
if __name__ == "__main__":
    cases=[("baseline",.6,150000),("productivity -20%",.6,120000),("employment -10 pp",.5,150000),("productivity +25%",.6,187500)]
    out=Path(__file__).with_name("results.csv")
    with out.open("w",newline="") as f:
        w=csv.writer(f);w.writerow(["scenario","monthly_balance"]);w.writerows((name,round(balance(1000,e,v,.25,.4,30000))) for name,e,v in cases)
    assert round(balance(1000,.6,150000,.25,.4,30000))==-3000000
    print(out.read_text())
