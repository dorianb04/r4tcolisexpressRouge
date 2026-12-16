"""Operational entry point. Input JSON files stay outside the shared knowledge index."""

import argparse
import json
import logging
from pathlib import Path
from uuid import UUID

from .agents import AgentService
from .audit import AuditJournal
from .decisions import DecisionService
from .knowledge import KnowledgeService, prepare_corpus
from .mailbox import GraphMailbox, save_mail_corpus
from .replay import replay_claims
from .settings import Settings
from .transport import AzureTransport
from .workflow import GovernedAI


def build_parser():
    parser = argparse.ArgumentParser(prog="r4t-ai")
    parser.add_argument("--work-dir", type=Path, default=Path(".ai-work"))
    commands = parser.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser("ingest")
    ingest.add_argument("--root", type=Path, default=Path.cwd())
    commands.add_parser("ensure-agents")
    search = commands.add_parser("search")
    search.add_argument("query")
    mailbox = commands.add_parser("import-mailbox")
    mailbox.add_argument("--tenant", required=True)
    mailbox.add_argument("--mailbox", required=True)
    mailbox.add_argument(
        "--operator-upn",
        help="Expected signed-in operator for shared mailbox access; defaults to --mailbox.",
    )
    mailbox.add_argument("--folder-id", required=True)
    mailbox.add_argument("--output", type=Path, required=True)
    mailbox.add_argument("--fictitious", action="store_true", required=True)
    for name in (
        "classify-claim", "qualify-incident", "guard-reply", "draft-support", "explain-incident",
        "replay-claims",
    ):
        command = commands.add_parser(name)
        command.add_argument("--input", type=Path, required=True)
        if name in ("draft-support", "explain-incident"):
            command.add_argument("--assistant-id", required=True)
    from .damage_claims import CLAIMS
    from .damage_fixtures import FIXTURES
    from .damage_pilot import Observation

    fixtures = commands.add_parser("damage-fixtures")
    fixtures.add_argument("--output", type=Path, required=True)
    commands.add_parser("damage-preview").add_argument("--fixture", choices=FIXTURES, required=True)
    assess = commands.add_parser("damage-assess")
    assess.add_argument("--case-id", type=UUID, required=True)
    assess.add_argument("--parcel-id", type=int, required=True)
    assess.add_argument("--fixture", choices=FIXTURES, required=True)
    review = commands.add_parser("damage-review")
    review.add_argument("--case-id", type=UUID, required=True)
    review.add_argument("--observation", choices=list(Observation), required=True)
    commands.add_parser("damage-show").add_argument("--case-id", type=UUID, required=True)
    claim = commands.add_parser("damage-claim")
    claim.add_argument("--claim-id", type=UUID, required=True)
    claim.add_argument("--parcel-id", type=int, required=True)
    claim.add_argument("--scenario", choices=CLAIMS, required=True)
    claim.add_argument("--evidence-case", type=UUID)
    commands.add_parser("damage-support-queue")
    return parser


def execute(args, client=None, settings=None):
    if args.command.startswith("damage-"):
        from .damage_pilot import execute_damage

        return execute_damage(args)
    if args.command == "import-mailbox":
        if args.output.exists():
            raise FileExistsError("Choose a new export path; existing labels must not be overwritten.")
        corpus = GraphMailbox(
            tenant_id=args.tenant, mailbox=args.mailbox, operator_upn=args.operator_upn,
        ).import_folder(
            args.folder_id, fictitious=args.fictitious,
        )
        save_mail_corpus(corpus, args.output)
        return {
            "imported": len(corpus["cases"]), "output": str(args.output),
            "labels_reviewed_by_human": False,
        }
    settings = settings or Settings.from_env()
    client = client or AzureTransport()
    knowledge = KnowledgeService(client, settings)
    if args.command == "ingest":
        documents, provenance = prepare_corpus(
            args.root, args.work_dir / "source-snapshots",
        )
        result = knowledge.ingest(documents, args.work_dir / "embeddings")
        report = {**result, "provenance": provenance}
        (args.work_dir / "ingestion.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8",
        )
        return report
    agents = AgentService(client, settings)
    if args.command == "ensure-agents":
        result = agents.ensure_agents()
        args.work_dir.mkdir(parents=True, exist_ok=True)
        (args.work_dir / "agents.json").write_text(json.dumps(result), encoding="utf-8")
        return result
    if args.command == "search":
        return knowledge.search(args.query)
    inputs = json.loads(args.input.read_text(encoding="utf-8-sig"))
    workflow = GovernedAI(
        DecisionService(client, settings), agents,
        AuditJournal(args.work_dir / "audit.jsonl"), settings,
    )
    if args.command == "classify-claim":
        return workflow.classify_claim(inputs["text"])
    if args.command == "qualify-incident":
        return workflow.qualify_incident(inputs["text"], inputs["warehouses"])
    if args.command == "guard-reply":
        return workflow.guard_reply(inputs["draft"], inputs["evidence"])
    if args.command == "draft-support":
        return workflow.draft_support(inputs["message"], inputs["evidence"], args.assistant_id)
    if args.command == "explain-incident":
        return workflow.explain_incident(
            inputs["incident"], inputs.get("optimizer_proposal"), args.assistant_id,
        )
    if args.command == "replay-claims":
        result = replay_claims(inputs, workflow)
        args.work_dir.mkdir(parents=True, exist_ok=True)
        (args.work_dir / "replay.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8",
        )
        return result
    raise ValueError(f"Unknown operation: {args.command}")


def main(argv=None):
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    args = build_parser().parse_args(argv)
    result = execute(args)
    print(json.dumps(result, ensure_ascii=True, indent=2))
    if isinstance(result, dict):
        guard = result.get("guard") or {}
        if (
            result.get("error") or guard.get("error")
            or result.get("status") in {
                "failed", "cancelled", "expired", "incomplete", "requires_action", "timeout",
            }
        ):
            raise SystemExit(1)


if __name__ == "__main__":
    main()
