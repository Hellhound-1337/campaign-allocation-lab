"""Strict CLI, all-or-nothing files, and independently enumerated allocations."""
from itertools import product
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parent
SAMPLE=(ROOT/"fixtures/scenario-example.json")
SAMPLE_BYTES=SAMPLE.read_bytes()
RESULT=ROOT/"evidence/scenario-example-result.json"


def run(*args):
    return subprocess.run([sys.executable,"-B",str(ROOT/"scenario.py"),*map(str,args)],
                          capture_output=True,timeout=5)


def enumerate_optima(channels,budget,state):
    bounds=[range(x["min_units"],x["max_units"]+1) for x in channels]
    curves=[[sum(max(x["starts"][state]-j*x["decrement"],0) for j in range(n))
             for n in range(x["max_units"]+1)] for x in channels]
    pairs=[(sum(c[n] for c,n in zip(curves,alloc,strict=True)),alloc)
           for alloc in product(*bounds) if sum(alloc)==budget]
    best=max(score for score,_ in pairs)
    return best,{alloc for score,alloc in pairs if score==best}


class ScenarioCLI(unittest.TestCase):
    def test_clean_actual_cli_sample(self):
        out=run(SAMPLE)
        self.assertEqual(out.returncode,0,out.stderr)
        self.assertEqual(out.stdout,RESULT.read_bytes())

    def test_base_fixture_stays_legacy_default(self):
        legacy=subprocess.check_output([sys.executable,"-B",str(ROOT/"m08.py")],timeout=5)
        self.assertEqual(legacy,(ROOT/"demo/report.json").read_bytes())

    def test_channels_and_members_reorder_canonical_bytes(self):
        model=json.loads(SAMPLE_BYTES)
        model["channels"].reverse()
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"reorder.json"
            path.write_text(json.dumps(model,sort_keys=True,separators=(",",":")))
            self.assertEqual(run(path).stdout,RESULT.read_bytes())

    def test_rejects_ambiguous_nonfinite_and_out_of_contract(self):
        texts=[
            SAMPLE_BYTES.replace(b'"budget_units": 5',b'"budget_units": 5,"budget_units": 8'),
            SAMPLE_BYTES.replace(b'"low": 900',b'"low": 900,"low": 950'),
            SAMPLE_BYTES.replace(b'"id": "maple"',b'"id": "cedar"'),
            SAMPLE_BYTES.replace(b'"budget_units": 5',b'"budget_units": NaN'),
            SAMPLE_BYTES.replace(b'"budget_units": 5',b'"budget_units": Infinity'),
            SAMPLE_BYTES.replace(b'"budget_units": 5',b'"budget_units": true'),
            SAMPLE_BYTES.replace(b'"budget_units": 5',b'"budget_units": 5.0'),
            SAMPLE_BYTES.replace(b'"budget_units": 5',b'"budget_units": 1'),
            SAMPLE_BYTES.replace(b'"budget_units": 5',b'"budget_units": 200'),
            SAMPLE_BYTES.replace(b'"high": 1500',b'"high": 1199'),
            SAMPLE_BYTES.replace(b'"unit_dollars": 80',b'"real_account":"test","unit_dollars": 80'),
            b" "*32001, b"\xff", b'{"truncated":',
        ]
        with tempfile.TemporaryDirectory() as folder:
            f=Path(folder)/"in.json"; out=Path(folder)/"result.json"
            for raw in texts:
                with self.subTest(prefix=raw[:60]):
                    f.write_bytes(raw)
                    got=run(f,"--output",out)
                    self.assertEqual(got.returncode,2)
                    self.assertFalse(got.stdout)
                    self.assertFalse(out.exists())
                    self.assertFalse(list(Path(folder).glob(".m08-*")))

    def test_error_edit_retry_success_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            f=Path(folder)/"in.json"; out=Path(folder)/"result.json"
            f.write_bytes(SAMPLE_BYTES.replace(b'"budget_units": 5',b'"budget_units": 1'))
            self.assertEqual(run(f,"--output",out).returncode,2)
            self.assertFalse(out.exists())
            f.write_bytes(SAMPLE_BYTES)
            success=run(f,"--output",out)
            self.assertEqual(success.returncode,0,success.stderr)
            self.assertEqual(out.read_bytes(),RESULT.read_bytes())
            retry=run(f,"--output",out)
            self.assertEqual(retry.returncode,2)
            self.assertIn(b"output exists",retry.stderr)
            self.assertEqual(out.read_bytes(),RESULT.read_bytes())
            self.assertEqual(run(f,"--output",f).returncode,2)
            self.assertEqual(f.read_bytes(),SAMPLE_BYTES)

    def test_exact_oracle_for_three_small_prespecified_cases(self):
        sample=json.loads(SAMPLE_BYTES)
        flat={"unit_dollars":25,"budget_units":3,"channels":[
            dict(id="a",min_units=0,max_units=3,starts=dict(low=0,base=10,high=25),decrement=0),
            dict(id="b",min_units=1,max_units=2,starts=dict(low=0,base=10,high=25),decrement=0)]}
        taper={"unit_dollars":5,"budget_units":4,"channels":[
            dict(id="x",min_units=2,max_units=4,starts=dict(low=1,base=4,high=7),decrement=8),
            dict(id="y",min_units=0,max_units=2,starts=dict(low=1,base=4,high=9),decrement=0)]}
        expected=[(2450,3950,6050),(0,30,75),(3,12,25)]
        with tempfile.TemporaryDirectory() as folder:
            f=Path(folder)/"oracle.json"
            for model,known in zip((sample,flat,taper),expected,strict=True):
                f.write_text(json.dumps(model))
                p=run(f)
                self.assertEqual(p.returncode,0,p.stderr)
                got=json.loads(p.stdout)["result"]
                for state,constant in zip(("low","base","high"),known,strict=True):
                    ref,allocations=enumerate_optima(model["channels"],model["budget_units"],state)
                    self.assertEqual(ref,constant)
                    oracle=got["scenario_checks"][state]
                    self.assertEqual(oracle["oracle_optimum_milli"],ref)
                    self.assertIn(tuple(oracle["reoptimized_units"][c["id"]] for c in model["channels"]),allocations)


if __name__=="__main__":
    unittest.main()
