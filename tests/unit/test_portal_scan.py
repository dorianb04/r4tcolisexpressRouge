"""Lecture des codes scannés par le portail Terrain : seule une référence de colis sort du parseur."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

PARSER = Path(__file__).resolve().parents[2] / "src" / "portal" / "static" / "parcel-code.js"
NODE = shutil.which("node")
GUID = "3f2504e0-4f89-11d3-9a0c-0305e82c3301"
CASES = [
    ("DEMO-001", "DEMO-001"),
    (" demo-004\r\n", "DEMO-004"),
    ("GLOBAL-012", "GLOBAL-012"),
    (GUID, GUID.upper()),
    ("https://suivi.example/colis/DEMO-001", "DEMO-001"),
    (f"https://suivi.example/suivi?colis={GUID}&lang=fr", GUID.upper()),
    ("https://suivi.example/colis/DEMO-001?ref=demo-001", "DEMO-001"),
    ("https://suivi.example/colis/DEMO-001?ref=DEMO-002", None),
    ("https://agent:secret@suivi.example/colis/DEMO-001", None),
    ("https://suivi.example/%E0/DEMO-001", None),
    ("ftp://suivi.example/DEMO-001", None),
    ("javascript:alert(1)//DEMO-001", None),
    ("<img src=x onerror=alert(1)>DEMO-001", None),
    ("DEMO-001\u0000", None),
    ("DEMO 001", None),
    ("DEMO-TOURS", None),
    ("4006381333931", None),
    (GUID + "0", None),
    ("https://suivi.example/" + "a" * 500 + "/DEMO-001", None),
    ("", None),
    (None, None),
]


@pytest.mark.skipif(NODE is None, reason="Node.js absent : parseur JavaScript non exécutable")
def test_scanned_code_yields_only_an_allowlisted_parcel_reference():
    script = (
        "const { parseParcelCode } = require(process.argv[1]);"
        "let input = '';"
        "process.stdin.on('data', chunk => { input += chunk; });"
        "process.stdin.on('end', () => console.log(JSON.stringify(JSON.parse(input).map(parseParcelCode))));"
    )
    result = subprocess.run(
        [NODE, "-e", script, str(PARSER)],
        input=json.dumps([raw for raw, _ in CASES]),
        capture_output=True, text=True, encoding="utf-8", timeout=30, check=True,
    )
    assert json.loads(result.stdout) == [expected for _, expected in CASES]
