import sys,unittest,tempfile
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from run_final import score,summarize
from freeze_final import verify,digest
import sklearn
class FinalTests(unittest.TestCase):
    def test_fixed_floor_and_threshold_independent_scores(self):
        rows=[dict(target="5",lag_1="3",mean_12="2",std_12="0")]
        pred,s=score(rows,"rolling_12",dict(window=12,scale_floor=.5))
        self.assertEqual(s.tolist(),[6.])
        _,p=score(rows,"persistence",{})
        self.assertEqual(p.tolist(),[2.])
    def test_labels_never_enter_predictors(self):
        class Model:
            def predict(self,x):
                self.seen=x.copy()
                return x[:,0]
        from models import FEATURES
        row={k:"2" for k in FEATURES}
        row.update(target="4",anomaly="yes")
        m=Model();score([row],"random_forest",{},m);a=m.seen.copy()
        row["anomaly"]="no";row["target"]="999"
        score([row],"random_forest",{},m)
        np.testing.assert_array_equal(a,m.seen)
    def test_modified_frozen_file_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);p=root/"file";p.write_text("a")
            f=dict(files={"file":digest(p)},numpy=np.__version__,sklearn=sklearn.__version__)
            verify(root,f);p.write_text("b")
            with self.assertRaises(ValueError):verify(root,f)
    def test_eventless_series_excluded_only_from_detection(self):
        base=dict(method="persistence",budget=.5,missed_windows=0,alert_fraction=0.)
        rows=[dict(base,detected_windows=1,total_windows=1,detection_rate=1.,false_episodes_per_day=0.),
              dict(base,detected_windows=0,total_windows=0,detection_rate=None,false_episodes_per_day=2.)]
        r=summarize(rows)[0]
        self.assertEqual(r["macro_detection_rate"],1.)
        self.assertEqual(r["macro_false_episodes_per_day"],1.)
        self.assertEqual(r["series_exceeding_development_budget"],1)

class ReproductionTransportTests(unittest.TestCase):
    def test_only_verified_line_endings_can_be_restored(self):
        import hashlib
        from reproduce_final import restore_bytes
        original=b"one\ntwo\n"
        expected=hashlib.sha256(original).hexdigest()
        self.assertEqual(restore_bytes(b"one\r\ntwo\r\n",expected),original)
        with self.assertRaises(ValueError):
            restore_bytes(b"one\nchanged\n",expected)

if __name__=="__main__":unittest.main()
