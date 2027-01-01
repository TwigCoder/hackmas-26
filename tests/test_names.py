import ast
from collections import Counter
from pathlib import Path

import pytest

FILES = sorted((Path(__file__).parent.parent / "marley").rglob("*.py"))


def names(node):
    if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
        return [node.name]
    if isinstance(node, ast.Assign):
        return [n.id for t in node.targets for n in ast.walk(t) if isinstance(n, ast.Name)]
    return []


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_no_name_is_used_for_two_things(path):
    seen = Counter(n for node in ast.parse(path.read_text()).body for n in names(node))
    assert [n for n, times in seen.items() if times > 1 and n != "SMALL"] == []
