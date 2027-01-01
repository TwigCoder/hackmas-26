import datetime as dt

import pytest

from marley import say


@pytest.fixture(autouse=True)
def today(monkeypatch):
    monkeypatch.setattr(say, "today", lambda: dt.date(2026, 12, 27))
