from fractions import Fraction
from pathlib import Path
import unittest
from response_calibration import check

HEADER='cohort,case_alias,slice,forecast_milli,observed_milli\n'

def distinct_cases(calibration, validation, actual=False):
    return (HEADER+''.join(f'{cohort},{cohort}-{i},{slice},1000,{1000+error}\n'
            for cohort,data,slice in [('calibration',calibration,'target'),('validation',validation,'target'),
                 ('validation',[3000],'off-slice')]
            for i,error in enumerate(data, 101 if slice=='off-slice' else 1))).encode()


class TestResponseCalibration(unittest.TestCase):
    def test_fresh_ordered_rank_and_blind_validation_independence(self):
        # Oracle chooses smallest value meeting the exchangeable finite-rank mass.
        calibration = [117, 12, 56, 39, 98, 111, 61, 144, 164, 201, 251, 273, 311, 343, 351, 383, 489, 528, 601, 1100]
        target_rank = next(i for i in range(1,len(calibration)+1) if Fraction(i,len(calibration)+1)>=Fraction(9,10))
        independent_radius = sorted(calibration)[target_rank-1]
        friendly=distinct_cases(calibration,[0,10,17,28,36,48,59,82,95,109,588,1200])
        rep=check(friendly,'target','400',90,'fictional',True)
        self.assertEqual(rep['absolute_residual_rank'],target_rank)
        self.assertEqual(rep['radius_milli'],independent_radius)
        self.assertEqual(rep['interval_milli'],[0,1001])
        self.assertEqual(rep['validation_holdout']['covered'],11)
        self.assertEqual(rep['excluded_other_slice_cases'],1)
        shifted=distinct_cases(calibration,list(range(4000,4012)))
        rep=check(shifted,'target','400',90,'fictional',True)
        self.assertEqual(rep['absolute_residual_rank'],target_rank)
        self.assertEqual(rep['validation_holdout']['covered'],0)
        self.assertIsNone(rep['interval_milli'])
        self.assertIsNone(rep['radius_milli'])

    def test_hold_when_thin_mislabeled_or_uncorroborated(self):
        small=distinct_cases([7]*12,[6]*12)
        self.assertIsNone(check(small,'target','80',95,'fictional',True)['interval_milli'])
        self.assertIsNone(check(small,'target','80',90,'fictional',False)['interval_milli'])
        self.assertIsNone(check(small,'absent','80',90,'fictional',True)['interval_milli'])
        name_overlap=small.replace(b'validation-1,target',b'calibration-1,target')
        with self.assertRaises(ValueError):check(name_overlap,'target','80',90,'fictional',True)

    def test_fictional_fixture_never_labeled_historical(self):
        raw=(Path(__file__).parent/'fixtures'/'fictional-response.csv').read_bytes()
        out=check(raw,'fictional-media','12000',90,'fictional',True)
        self.assertEqual(out['interval_milli'],[11380,12620])
        self.assertEqual(out['validation_holdout']['covered'],13)
        self.assertIn('synthetic coverage',out['warnings'][-2])
        self.assertNotIn('hold-1',str(out))


if __name__=='__main__':
    unittest.main()
