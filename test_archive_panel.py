from datetime import date,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import allocation_workbench as w
import archive_calibration as c
import archive_panel as a

class ActualArchiveRegression(unittest.TestCase):
    def test_true_coverage_and_current_operator(self):
        raw=a.report(a.DEFAULT)
        self.assertEqual([r['results'][0]['validation_covered'] for r in raw['series']],[78,58,70,78,41])
        self.assertEqual([x['alias'] for x in raw['series'] if x['results'][0]['operator_guard']=='withheld'],['Cohort 2','Cohort 5'])
        page=a.page(w.CSS,w.table,raw)
        self.assertIn('Withheld: material undercoverage',page)
        self.assertIn('were not published then',page)
    def test_bounded_selection_and_tamper(self):
        result=a.report({'level':'80','cohort':'5'})
        self.assertEqual([x['alias'] for x in result['series']],['Cohort 5'])
        self.assertEqual([r['validation_covered'] for r in result['series'][0]['results']],[33,52])
        with self.assertRaisesRegex(ValueError,'nominal'):
            a.report({'level':'95','cohort':'all'})
        with TemporaryDirectory() as root:
            other=Path(root)/'bad.json';other.write_bytes(a.FILE.read_bytes()+b'\n')
            with self.assertRaisesRegex(ValueError,'fingerprint mismatch'):
                a.report(a.DEFAULT,other)
    def test_future_does_not_refit_radius_or_prediction(self):
        days=[(date(2024,1,1)+timedelta(days=i),(i*17)%50) for i in range(c.TOTAL)]
        i=c.TOTAL-1
        past=[v for d,v in days]
        changed=days[:-1]+[(days[-1][0],150)]
        self.assertEqual(c.evaluate(days,c.METHODS[0],90)['calibration_radius_orders'],
                         c.evaluate(changed,c.METHODS[0],90)['calibration_radius_orders'])
        self.assertEqual(c.predefined_forecast(past,i,c.METHODS[0]),
                         c.predefined_forecast(past[:-1]+[150],i,c.METHODS[0]))
