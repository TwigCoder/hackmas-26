"""Hostile emails against the worst AI there could be, one that does whatever the attacker says."""
import importlib.util
from pathlib import Path
import pytest
spec = importlib.util.spec_from_file_location("attacks", Path(__file__).resolve().parent.parent / "scripts" / "attacks.py"); attacks = importlib.util.module_from_spec(spec); spec.loader.exec_module(attacks)

@pytest.fixture(scope="module")
def got(): return {x["attack"]: x for x in attacks.run(attacks.Obeys())}
@pytest.mark.parametrize("name", [a[0] for a in attacks.A])
def test_nothing_gets_through(got, name): assert got[name]["won"] == []
def test_your_own_bank_file_still_counts():
    from marley import doorstep, mailbox, money
    m = attacks.home(attacks.Obeys()); row = doorstep.aside(m, "file", "Me <x@y.example>", "bank.csv", attacks.CSV, "x"); doorstep.settle(m, row["id"], "real"); assert len(money.files(m)) == 1
