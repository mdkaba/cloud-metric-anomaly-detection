import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from compare_development import paired_timing

class PairedTimingTests(unittest.TestCase):
    def test_only_common_windows_and_rate_filter(self):
        per=[dict(series='s',method=m,budget='0.5',false_episodes_per_day=str(rate))
             for m,rate in [('rolling_12',0),('persistence',0.01),('random_forest',0.2)]]
        episodes=[dict(series='s',method=m,budget='0.5',window_index=w,kind='detection',start=t)
                  for m,w,t in [('rolling_12','0','2020-01-01T00:10:00'),
                                ('persistence','0','2020-01-01T00:05:00'),
                                ('random_forest','1','2020-01-01T00:00:00'),
                                ('random_forest','0','2020-01-01T00:20:00')]]
        rows=paired_timing(per,episodes,0.05)
        self.assertEqual(len(rows),3)
        accepted=[r for r in rows if r['comparable_rates']]
        self.assertEqual(len(accepted),1)
        self.assertEqual(accepted[0]['b_minus_a_minutes'],-5)
        self.assertTrue(all(r['window_index']=='0' for r in rows))

if __name__=='__main__': unittest.main()
