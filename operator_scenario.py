"""Bounded portable scenario envelopes and truthful numerical guard states."""
import hashlib
import hmac
import json
import re

SCHEMA = "m08.forge.assumptions.v2"
KINDS = ("fictional", "unverified-local", "operator-authorized-aggregate")
REF = re.compile(r"[a-z0-9][a-z0-9-]{0,39}",re.ASCII)


def hash_json(value):
    canonical=json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def settings(value):
    if type(value) is not dict or set(value)!={"basis","reference","regret_cap_milli"}:
        raise ValueError("Expected a basis, safe reference alias and explicit regret cap.")
    basis,alias,cap=(value[k] for k in ("basis","reference","regret_cap_milli"))
    if (basis not in KINDS or type(alias) is not str or not REF.fullmatch(alias)
            or type(cap) is not int or not 0<=cap<=200_000_000):
        raise ValueError("Choose a permitted declaration, a safe source alias and a nonnegative regret cap.")
    return value


def config_shape(config):
    if (type(config) is not dict or set(config)!={"unit_dollars","budget_units","channels"}
        or type(config["unit_dollars"]) is not int or type(config["budget_units"]) is not int
        or not 1<=config["unit_dollars"]<=10_000 or not 1<=config["budget_units"]<=200
        or type(config["channels"]) is not list or not 2<=len(config["channels"])<=6):
        raise ValueError("A scenario requires 2–6 channels, a valid dollar grid and 1–200 budget units.")
    for row in config["channels"]:
        if (type(row) is not dict or set(row)!={"id","min_units","max_units","starts","decrement"}
            or type(row["id"]) is not str or not REF.fullmatch(row["id"]) or len(row["id"])>24
            or type(row["starts"]) is not dict or set(row["starts"])!={"low","base","high"}):
            raise ValueError("A channel has unexpected fields or ID.")
        for k in ("min_units","max_units","decrement"):
            if type(row[k]) is not int or not 0<=row[k]<=(1_000_000 if k=="decrement" else 200):
                raise ValueError("A constraint or decrement is out of range.")
        if any(type(v) is not int or not 0<=v<=1_000_000 for v in row["starts"].values()):
            raise ValueError("A response assumption is out of range.")
    return config


def envelope(a,b, meta):
    body={"schema":SCHEMA,"A":config_shape(a),"B":config_shape(b),"assumptions":settings(meta)}
    return {**body,"content_sha256":hash_json(body)}


def reopen(blob):
    if type(blob) is not dict or set(blob)!={"schema","A","B","assumptions","content_sha256"} or blob["schema"]!=SCHEMA:
        raise ValueError("Expected an M08 v2 portable scenario.")
    expected=envelope(blob["A"],blob["B"],blob["assumptions"])
    stated=blob["content_sha256"]
    if type(stated) is not str or not stated.isascii() or not hmac.compare_digest(expected["content_sha256"],stated):
        raise ValueError("Scenario checksum mismatch. Reopen the original or start a new explicit assumption set.")
    return expected


def guard(result,threshold):
    if result["state"]!="feasible":
        return {"status":"not_evaluated","cap_milli":threshold}
    robust=result["robust_verification"]
    lo,hi=robust["global_lower_bound_milli"],robust["worst_regret_milli"]
    status=("within_cap_feasible_candidate" if hi<=threshold else
            "above_cap_proven" if lo>threshold else "undetermined")
    return {"status":status,"cap_milli":threshold,"lower_bound_milli":lo,"candidate_regret_milli":hi}
