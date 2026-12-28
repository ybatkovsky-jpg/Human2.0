import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'simulations'))
from institutions import *
class InstitutionTests(unittest.TestCase):
    def test_gini(self):
        self.assertAlmostEqual(gini([1,1,1]),0); self.assertAlmostEqual(gini([0,0,0,4]),.75)
    def test_governance_conservation(self):
        for leak in [.0,.03,.07,.2]:
            result=fiscal(510e6,480e6,leak,.015);self.assertAlmostEqual(sum(result),510e6,places=5)
    def test_fund_threshold(self):
        self.assertEqual(fiscal(510e6,480e6,.03,.015)[2],480e6)
        self.assertLess(fiscal(510e6,480e6,.10,.002)[2],480e6)
    def test_feasible_contexts(self):
        for c in CONFIGS:self.assertEqual(inputs(c)[2],574)
    def test_identical_draws(self):
        a=draw(25);b=draw(25)
        for i in range(3):np.testing.assert_array_equal(a[i],b[i])
        self.assertEqual(a[3],b[3])
    def test_same_fiscal_across_policies(self):
        r=[simulate('32h',p,'central','medium_leakage',20) for p in POLICIES]
        for x in r[1:]:self.assertEqual(x['guarantee_coverage'],r[0]['guarantee_coverage']);self.assertEqual(x['budget_pass'],r[0]['budget_pass'])
    def test_gates_and_accounting(self):
        for c,p,m,g,s in product(CONFIGS,POLICIES,MOTIVATION,GOVERNANCE,range(8)):
            r=simulate(c,p,m,g,s);self.assertLess(abs(r['distribution_error_rub']),1e-5);self.assertLess(abs(r['budget_error_rub']),1e-5);self.assertEqual(r['joint_pass'],r['labor_pass'] and r['budget_pass']);self.assertTrue(0<=r['cash_gini_benchmark']<1);self.assertTrue(0<=r['guarantee_coverage']<=1)
    def test_participation_inducement(self):
        for s in range(10):
            baseline=simulate('32h','concentrated','central','low_leakage',s)
            bonus=simulate('32h','employee_sharing','central','low_leakage',s)
            self.assertGreaterEqual(bonus['volunteers'],baseline['volunteers'])
    def test_universal_dividend_zero_cash(self):
        r=simulate('32h','citizen_dividend','central','low_leakage',0);self.assertEqual(r['zero_cash_benchmark'],0)
    def test_capture_gate(self):
        for p in POLICIES:self.assertFalse(simulate('32h',p,'central','high_leakage',0)['budget_pass'])
    def test_invalid_share(self):
        with self.assertRaises(ValueError):simulate('32h','grid','central','low_leakage',0,(.7,.5))
if __name__=='__main__':unittest.main()
