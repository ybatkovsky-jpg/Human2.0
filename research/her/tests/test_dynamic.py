import unittest
from simulations.dynamic import run,POLICIES,SHOCKS
class DynamicTests(unittest.TestCase):
 def test_bounds(self):
  for p in POLICIES:
   for s in SHOCKS:
    for r in run(p,s):
     self.assertTrue(0<=r['coverage']<=1 and 0<=r['reserve']<=480 and r['capital']>=0)
 def test_identical(self):
  for s in SHOCKS:self.assertEqual(run('resource',s),run('hybrid',s))
 def test_shock(self):self.assertLess(min(r['coverage'] for r in run('hybrid','trade')),1)
 def test_reproducible(self):self.assertEqual(run('market','normal'),run('market','normal'))
