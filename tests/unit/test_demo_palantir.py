"""La console « Palantir des colis » se génère, reste autonome et ne contient aucune clé."""

import importlib.util
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("demo_palantir", ROOT / "tools" / "demo_palantir.py")
demo = importlib.util.module_from_spec(SPEC)
sys.modules["demo_palantir"] = demo
SPEC.loader.exec_module(demo)



def test_page_is_deterministic_and_is_a_decision_queue_over_the_map():
    html = demo.render(ROOT)
    assert html == demo.render(ROOT)
    for hook in ('id="pz-qp"', "window.R4T_SOURCE", "capacites()", "positions()", "Ce que je propose",
                 "Si vous refusez"):
        assert hook in html
    assert "PALANTIR_FALLBACK" in html and "pz-svgmap" in html
    assert '<script src="assets/source-locale.js">' in demo.render(ROOT, inline_sources=False)
    assert len(html.encode("utf-8")) < 2_000_000


def test_only_azure_maps_is_loaded_from_the_network_and_no_key_is_embedded():
    html = demo.render(ROOT)
    refs = re.findall(r"""(?:src|href)\s*=\s*["'](https?://[^"']+)|url\(\s*["']?(https?://[^"')]+)|"""
                      r"""(?:fetch|import)\(\s*[`"'](https?://[^`"']+)""", html)
    hosts = {re.match(r"https?://([^/]+)", u).group(1) for ref in refs for u in ref if u}
    assert hosts == {"atlas.microsoft.com"}
    assert not re.search(r"""mapsKey\s*:\s*['"][^'"]+['"]""", html)
    assert not re.search(r"subscription-key=[A-Za-z0-9]{16,}", html)


def test_missing_engine_outputs_fall_back_to_labelled_fixtures(tmp_path):
    template = (demo.ASSETS / "tour-de-controle.html").read_text(encoding="utf-8")
    payload = demo.build_payload(tmp_path, template)
    for key in demo.SOURCES:
        assert payload["sources"][key]["kind"] == "fixture"
    assert payload["plans"]["avant"]["kpis"]["baseline_fifo"]
    assert payload["croyances"]["zara"]["snaps"]
    assert payload["tour"]["comptes"]["vertbaudet"]["etats"]["Enregistré"] == 41
