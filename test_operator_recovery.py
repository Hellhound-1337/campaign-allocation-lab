from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request,urlopen

from allocation_workbench import compare,dumps
from operator_scenario import envelope
from test_operator_scenario import A,B,P


class OperatorRecovery(unittest.TestCase):
    def test_cli_v2_report_in_same_canonical_format(self):
        pack=envelope(A,B,P)
        with TemporaryDirectory() as d:
            f=Path(d)/"portable.json"
            f.write_text(dumps(pack))
            got=subprocess.check_output([sys.executable,'-B','m08.py','workbench','--comparison',str(f)])
        expected=compare(A,B,{k:pack[k] for k in ('assumptions','content_sha256')})
        self.assertEqual(got,(dumps(expected)+'\n').encode())

    def test_cold_launch_and_missing_action_never_return_an_allocation(self):
        with subprocess.Popen([sys.executable,'-B','m08.py','serve-workbench','--port','0'],
                              stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as p:
            try:
                url=p.stdout.readline().split()[-1]
                initial=urlopen(url,timeout=3).read().decode()
                self.assertIn('No allocation calculated',initial)
                self.assertNotIn('Allocation units and hypothetical response',initial)
                self.assertNotIn('id="comparison"',initial)
                req=Request(url,data=urlencode({'A.budget':'17','B.budget':'18'}).encode(),headers={'Origin':url})
                with self.assertRaises(HTTPError) as failed:urlopen(req,timeout=3)
                self.assertEqual(failed.exception.code,400)
                refusal=failed.exception.read().decode()
                self.assertIn('Choose an explicit local analysis',refusal)
                self.assertNotIn('Allocation units and hypothetical response',refusal)
            finally:p.terminate()

    def test_bad_form_recovery_does_not_show_example_result(self):
        with subprocess.Popen([sys.executable,'-B','m08.py','serve-workbench','--port','0'],
                              stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as p:
            try:
                url=p.stdout.readline().split()[-1]
                form={'action':'run','A.budget':'17','A.unit':'75','A.0.id':'fresh-channel',
                      'B.budget':'abc','B.unit':'75','regret_cap':'200','basis':'fictional','reference':'recovery-check'}
                req=Request(url,data=urlencode(form).encode(),headers={'Origin':url})
                with self.assertRaises(HTTPError) as failed:urlopen(req,timeout=3)
                self.assertEqual(failed.exception.code,400)
                html=failed.exception.read().decode()
                self.assertIn('role="alert"',html)
                self.assertIn('No allocation is displayed or exported',html)
                self.assertIn('name="A.budget" type="number" min="0" max="200" value="17"',html)
                self.assertIn('fresh-channel',html)
                self.assertNotIn('bundled-fictional',html)
                self.assertNotIn('Allocation units and hypothetical response',html)
            finally:p.terminate()
