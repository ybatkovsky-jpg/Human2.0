import sys, unittest, itertools
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'simulations'))
from io_model import *
class IOTests(unittest.TestCase):
    def test_column_balance(self):
        a,m,v,*_=system(Params(auto=.5)); np.testing.assert_allclose(a.sum(axis=0)+m+v,1)
    def test_accounting_grid(self):
        for h,a,prod,e,t in itertools.product([20,25,32,40],[0,.5,1],[.8,1,1.25],[.7,1],[.35,.45,.55]):
            r=evaluate(Params(hours=h,auto=a,productivity=prod,export_factor=e,tax=t))
            self.assertLess(abs(r['balance_error']),1e-8);self.assertLess(abs(r['flow_error']),1e-8);self.assertLess(abs(r['saving_error']),1e-8)
    def test_baseline_not_feasible(self):
        r=evaluate(Params()); self.assertFalse(r['feasible']); self.assertGreater(r['public_balance'],0);self.assertIn('labor',r['failed'])
    def test_automation_cost_and_labor(self):
        a=evaluate(Params());b=evaluate(Params(auto=1));self.assertLess(b['labor_hours'],a['labor_hours']);self.assertGreater(b['dep'],a['dep']);self.assertGreater(b['energy_mwh'],a['energy_mwh'])
    def test_investment_transition(self):
        self.assertAlmostEqual(evaluate(Params(auto=1,new_auto=1))['investment']-evaluate(Params(auto=1))['investment'],200)
    def test_recovery(self):
        for p in [Params(),Params(hours=20),Params(auto=1),Params(energy_factor=.7),Params(tax=.55)]:
            for floor in [0,.5]:
                f,r=recovery(p,floor);self.assertTrue(r['feasible']);self.assertGreaterEqual(f[1],floor-1e-8);self.assertTrue(np.all(f>=-1e-8));self.assertTrue(np.all(f<=1+1e-8))
    def test_higher_private_floor(self):
        self.assertLessEqual(recovery(Params(),.5)[0][0],recovery(Params())[0][0]+1e-8)
    def test_expanded_scenario(self):
        r=evaluate(Params(hours=20,auto=1,productivity=2,energy_factor=1.7,import_factor=1.4,capacity_factor=1.5));self.assertTrue(r['feasible'])
    def test_zero_import_capacity(self):
        self.assertIsNone(recovery(Params(import_factor=0)))
    def test_invalid_params(self):
        with self.assertRaises(ValueError):evaluate(Params(auto=.5,new_auto=1))
if __name__=='__main__':unittest.main()
