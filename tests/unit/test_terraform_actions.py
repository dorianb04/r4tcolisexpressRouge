import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_terraform_action_declares_every_referenced_input():
    action = (ROOT / ".github" / "actions" / "terraform-init" / "action.yml").read_text(
        encoding="utf-8"
    )
    inputs = action.split("\ninputs:\n", 1)[1].split("\nruns:\n", 1)[0]
    declared = set(re.findall(r"^  ([a-z0-9-]+):$", inputs, re.MULTILINE))
    referenced = set(re.findall(r"\binputs\.([a-z0-9-]+)", action))
    assert referenced <= declared, f"Undeclared inputs: {sorted(referenced - declared)}"


@pytest.mark.parametrize("workflow", ["ci.yml", "cd.yml", "drift.yml"])
def test_every_terraform_init_call_forwards_the_capacity_guard(workflow):
    source = (ROOT / ".github" / "workflows" / workflow).read_text(encoding="utf-8")
    calls = source.split("uses: ./.github/actions/terraform-init\n")[1:]
    assert calls, f"No Terraform init call found in {workflow}"
    for call in calls:
        step = re.split(r"\n      - ", call, maxsplit=1)[0]
        assert re.search(
            r"^\s+fabric-skip-capacity-state-validation:\s*"
            r"\$\{\{ vars\.FABRIC_SKIP_CAPACITY_STATE_VALIDATION \}\}$",
            step,
            re.MULTILINE,
        ), f"A Terraform init call in {workflow} drops the configured capacity guard"
