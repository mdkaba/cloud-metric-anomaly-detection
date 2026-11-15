import sys
from pathlib import Path
import unittest
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from evaluation import evaluate,calibrate
from models import rolling_score
from run_development import load_period

class EpisodeTests(unittest.TestCase):
    def times(self, minutes):
        return np.datetime64('2020-01-01T00:00:00')+np.array(minutes)*np.timedelta64(1,'m')

    def test_consecutive_flags_and_unflagged_reset(self):
        result=evaluate(self.times([0,5,10,15]),[2,2,0,2],1,300,[])
        self.assertEqual(len(result['episodes']),2)
        self.assertEqual(result['false_episodes'],2)
        self.assertIsNone(result['detection_rate'])
        self.assertAlmostEqual(result['exposure_days'],20/1440)

    def test_removed_gap_or_exclusion_resets_episode(self):
        result=evaluate(self.times([0,5,20]),[2,2,2],1,300,[])
        self.assertEqual(len(result['episodes']),2)
        self.assertAlmostEqual(result['exposure_days'],15/1440)

    def test_episode_starting_before_window_is_false(self):
        windows=[tuple(self.times([5,15]))]
        result=evaluate(self.times([0,5,10]),[2,2,2],1,300,windows)
        self.assertEqual(result['false_episodes'],1)
        self.assertEqual(result['detected_windows'],0)

    def test_duplicate_alerts_receive_one_detection_credit(self):
        windows=[tuple(self.times([0,20]))]
        result=evaluate(self.times([0,5,10]),[2,0,2],1,300,windows)
        self.assertEqual(result['detected_windows'],1)
        self.assertEqual(result['duplicate_episodes'],1)
        self.assertEqual(result['mean_detection_minutes'],0)

    def test_window_end_is_inclusive_and_timing_has_minutes(self):
        result=evaluate(self.times([0,5,10]),[0,0,2],1,300,[tuple(self.times([5,10]))])
        self.assertEqual(result['detected_windows'],1)
        self.assertEqual(result['mean_detection_minutes'],5)

    def test_separate_calls_cannot_bridge_split_boundaries(self):
        for times in [self.times([0,5]),self.times([10,15])]:
            result=evaluate(times,[2,2],1,300,[])
            self.assertEqual(len(result['episodes']),1)

    def test_budget_selection_and_all_zero_scores(self):
        t=self.times(list(range(0,100,5)))
        threshold,result=calibrate(t,np.zeros(20),300,[],0.1)
        self.assertEqual(threshold,0)
        self.assertEqual(result['alert_readings'],0)
        threshold,result=calibrate(t,np.arange(20),300,[],0.1)
        self.assertLessEqual(result['false_episodes_per_day'],0.1)

    def test_threshold_equality_does_not_alert(self):
        result=evaluate(self.times([0,5]),[1,1],1,300,[])
        self.assertEqual(result['alert_readings'],0)

    def test_zero_false_budget_keeps_useful_detection(self):
        times=self.times(list(range(0,100,5)))
        scores=np.zeros(20);scores[10]=10
        threshold,result=calibrate(times,scores,300,[(times[10],times[10])],0.1)
        self.assertEqual(result['detected_windows'],1)
        self.assertEqual(result['false_episodes'],0)
        self.assertEqual(result['alert_readings'],1)

    def test_detection_tie_prefers_fewer_false_episodes(self):
        times=self.times(list(range(0,100,5)))
        scores=np.zeros(20);scores[10]=10;scores[15]=5
        _,result=calibrate(times,scores,300,[(times[10],times[10])],100)
        self.assertEqual(result['detected_windows'],1)
        self.assertEqual(result['false_episodes'],0)

    def test_no_events_retains_budget_calibration(self):
        times=self.times(list(range(0,100,5)))
        scores=np.zeros(20);scores[10]=10
        _,result=calibrate(times,scores,300,[],15)
        self.assertEqual(result['false_episodes'],1)

    def test_episode_count_can_increase_with_threshold(self):
        times=self.times([0,5,10])
        self.assertEqual(evaluate(times,[3,1,3],0,300,[])['false_episodes'],1)
        self.assertEqual(evaluate(times,[3,1,3],2,300,[])['false_episodes'],2)

    def test_one_episode_cannot_detect_two_windows(self):
        windows=[tuple(self.times([0,5])),tuple(self.times([10,15]))]
        result=evaluate(self.times([0,5,10,15]),[2,2,2,2],1,300,windows)
        self.assertEqual(result['detected_windows'],1)

    def test_invalid_data_rejected(self):
        with self.assertRaises(ValueError): evaluate(self.times([0,0]),[1,2],1,300,[])
        with self.assertRaises(ValueError): evaluate(self.times([0,5]),[1,float('nan')],1,300,[])

class ModelBoundaryTests(unittest.TestCase):
    def test_constant_training_and_zero_spread_remain_finite(self):
        train=[{'target':'0'}]*5
        dev=[{'target':'2','mean_6':'0','std_6':'0'}]
        _,scores,floor=rolling_score(train,dev,6,0.01)
        self.assertGreater(floor,0)
        self.assertTrue(np.isfinite(scores).all())

    def test_test_split_rejected_before_file_access(self):
        with patch('run_development.read_csv') as read:
            with self.assertRaises(ValueError): load_period(Path('.'),'example','test')
            read.assert_not_called()

if __name__=='__main__': unittest.main()
