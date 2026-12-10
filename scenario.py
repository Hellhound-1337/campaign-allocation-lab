"""Strict input and deterministic JSON export for fictional M08 scenarios only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

import m08

VERSION="0.1.1-dev"
MAX_BYTES=32_000


def unique_pairs(pairs):
    result={}
    for name,value in pairs:
        if name in result:
            raise ValueError("ambiguous duplicate JSON member")
        result[name]=value
    return result


def reject_constant(token):
    raise ValueError("nonfinite JSON number is not allowed")


def canonical(value):
    return (json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)+"\n").encode("ascii")


def load(path):
    if not path.is_file():
        raise ValueError("scenario input must be a regular file")
    with path.open("rb") as stream:
        raw=stream.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:
        raise ValueError("scenario exceeds the 32,000-byte limit")
    return json.loads(raw.decode("utf-8"),object_pairs_hook=unique_pairs,parse_constant=reject_constant)


def result(config):
    unit,budget,channels=m08.validate(config)
    normalized=dict(unit_dollars=unit,budget_units=budget,channels=channels)
    return dict(schema="m08-synthetic-scenario-result",version=VERSION,
                scope="Fictional local experiment; not return, profit, or a budget action",
                canonical_scenario_sha256=hashlib.sha256(canonical(normalized)).hexdigest(),
                result=m08.allocate(normalized))


def save_new(path, data):
    """Publish an already-complete file without clobbering an existing path."""
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(prefix=".m08-",dir=path.parent,delete=False) as stream:
            tmp=Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(tmp,path)
        except FileExistsError:
            raise ValueError("output exists; choose a new output path") from None
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("scenario",type=Path,help="explicit local fictional scenario JSON")
    p.add_argument("--output",type=Path,help="new JSON output file; default stdout")
    a=p.parse_args(argv)
    try:
        data=canonical(result(load(a.scenario)))
        if a.output is not None:
            save_new(a.output,data)
        else:
            sys.stdout.buffer.write(data)
    except (ValueError,OSError,RecursionError) as exc:
        p.exit(2,f"M08 scenario refused: {exc}\n")
    except RuntimeError as exc:
        p.exit(3,f"M08 verification failed; no result: {exc}\n")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
