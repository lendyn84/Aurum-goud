import unittest
import pandas as pd
from engine import evaluate_v21
from lab import indicators,scan,simulate

class LabTests(unittest.TestCase):
    def test_projection(self):
        r=evaluate_v21(101,95,90,60,2,100,80,100,70,-1,-1,"Long")
        self.assertEqual(r["target"],120)
        self.assertTrue(r["risk"])
    def test_pullback(self):
        r=evaluate_v21(101,95,90,60,2,110,80,120,70,-1,-1,"Long","Pullback",94,102,96)
        self.assertTrue(r["entry"])
    def test_causal(self):
        d=pd.DataFrame({"Open":range(250),"High":range(1,251),"Low":range(250),"Close":range(250)})
        a=indicators(d)
        b=indicators(d.iloc[:230])
        pd.testing.assert_frame_equal(a.iloc[:230],b)
        self.assertEqual(a.H20.iloc[220],220)
        self.assertFalse(scan(d,"Breakout").full.any())
    def test_stop_first(self):
        d=pd.DataFrame({"Open":[100,100],"High":[101,110],"Low":[99,95],"Close":[100,105]})
        s=pd.DataFrame([dict(time=0,direction="Long",stop=97,target=106,technical=True,full=False)])
        t=simulate(d,s,0)
        self.assertEqual(t.reason.iloc[0],"Stop")
        self.assertEqual(t.R.iloc[0],-1)
    def test_gap_reject(self):
        d=pd.DataFrame({"Open":[100,105],"High":[101,110],"Low":[99,95],"Close":[100,105]})
        s=pd.DataFrame([dict(time=0,direction="Long",stop=97,target=106,technical=True,full=False)])
        self.assertTrue(simulate(d,s,0).empty)
