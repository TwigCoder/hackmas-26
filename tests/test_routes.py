import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).parent.parent
SERVER = (ROOT / "marley" / "server.py").read_text()


def test_no_two_features_share_an_address():
    seen = Counter(re.findall(r'^    if path == "(/api/[a-z/]+)":$', SERVER, re.M))
    assert [p for p, n in seen.items() if n > 1] == []


def test_the_page_only_calls_addresses_that_exist():
    have = set(re.findall(r'"/api/([a-z/]+)"', SERVER))
    for f in (ROOT / "web").glob("*.js"):
        for path in re.findall(r"api\(\s*'([a-z/]+)'", f.read_text()):
            assert path in have or path.split("/")[0] + "/" in have, (f.name, path)
