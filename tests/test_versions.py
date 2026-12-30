"""The README says Python 3.10. Newer ones quietly accept f-strings that stop 3.10 from starting at all."""
import io
import pathlib
import sys
import tokenize

import pytest

ROOT = pathlib.Path(__file__).parent.parent


def too_new(source: str) -> list[int]:
    """Lines where a quote is used again, or a backslash or line break appears, inside an f-string's braces."""
    inside, bad = [], []
    for t in tokenize.generate_tokens(io.StringIO(source).readline):
        name = tokenize.tok_name[t.type]; mark = t.string.lstrip("rRbBfFuU")
        if name in ("FSTRING_START", "STRING") and inside and (mark[:len(inside[-1])] == inside[-1] or mark[0] == inside[-1][0] and len(inside[-1]) == 1 or name == "STRING" and "\\" in t.string): bad.append(t.start[0])
        if name == "FSTRING_START": inside.append(mark)
        elif name == "FSTRING_END": inside.pop()
    return bad


@pytest.mark.skipif(sys.version_info < (3, 12), reason="older ones refuse it by themselves")
def test_runs_on_310():
    assert too_new('x = f"a {f"b"}"') and not too_new("x = f\"a {f'b'}\"")  # it does notice
    assert not {p.name: bad for d in ("marley", "scripts") for p in sorted((ROOT / d).rglob("*.py")) if (bad := too_new(p.read_text()))}
