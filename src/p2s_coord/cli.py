"""Command-line interface for the local P2S coordination runtime."""

from __future__ import annotations

import argparse
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
import json
from pathlib import Path
import sys
from typing import Any

from p2s_coord import __version__
from p2s_coord.claims import ClaimRequest, ClaimService
from p2s_coord.configuration_service import build_configuration_plan
from p2s_coord.config import load_config
from p2s_coord.context_service import build_context
from p2s_coord.doctor import run_doctor, setup_diagnostics
from p2s_coord.errors import ConflictError, P2SError, PlanChangedError
from p2s_coord.finalize_service import consume, finalize
from p2s_coord.git_facts import collect_git_facts
from p2s_coord.handoff_service import create_handoff_with_lifecycle
from p2s_coord.legacy import (
    build_detach_plan,
    build_migration_plan,
    ensure_new_key_allowed,
    reopen,
)
from p2s_coord.planning import MutationPlan, apply_plan
from p2s_coord.routing import route_documents
from p2s_coord.setup_service import build_setup_plan
from p2s_coord.selftest import run_selftest


_CHANGE_TYPES = (
    "ui",
    "architecture",
    "domain-logic",
    "data-contract",
    "security-rule",
    "documentation",
    "bug-fix",
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="p2s-coord")
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    subparsers = parser.add_subparsers(dest="command", required=True)

    setup = subparsers.add_parser("setup")
    setup.add_argument("--mode", choices=("new", "adopt", "repair"), required=True)
    setup.add_argument("--apply", metavar="PLAN_ID")

    configure = subparsers.add_parser("configure")
    configure.add_argument("--selection", type=Path, required=True)
    configure.add_argument("--apply", metavar="PLAN_ID")

    context = subparsers.add_parser("context")
    context.add_argument("--path", action="append", default=[])
    context.add_argument("--work-key")

    claim = subparsers.add_parser("claim")
    claim.add_argument("--work-key", required=True)
    claim.add_argument("--agent", choices=("codex", "claude"), required=True)
    claim.add_argument("--path", action="append", required=True)
    claim.add_argument("--summary", required=True)

    for name in ("renew", "release"):
        claim_command = subparsers.add_parser(name)
        claim_command.add_argument("--work-key", required=True)
        claim_command.add_argument("--token", required=True)

    takeover = subparsers.add_parser("takeover")
    takeover.add_argument("--work-key", required=True)
    takeover.add_argument("--agent", choices=("codex", "claude"), required=True)
    takeover.add_argument("--reason", required=True)

    route = subparsers.add_parser("docs-route")
    route.add_argument("--change-type", choices=_CHANGE_TYPES, required=True)
    route.add_argument("--intent", required=True)
    route.add_argument("--path", action="append", default=[])

    handoff = subparsers.add_parser("handoff")
    handoff.add_argument("--work-key", required=True)
    handoff.add_argument("--report", type=Path, required=True)
    handoff.add_argument("--token")
    handoff.add_argument("--keep-claim", action="store_true")

    consume_parser = subparsers.add_parser("consume")
    consume_parser.add_argument("--work-key", required=True)

    finalize_parser = subparsers.add_parser("finalize")
    finalize_parser.add_argument("--work-key", required=True)
    finalize_parser.add_argument(
        "--verification",
        choices=("complete", "accepted-no-change", "superseded", "partial"),
        required=True,
    )
    finalize_parser.add_argument(
        "--memory-disposition",
        choices=("updated", "not-required", "failed"),
        required=True,
    )
    finalize_parser.add_argument("--evidence-file", type=Path, required=True)
    finalize_parser.add_argument("--next-lifecycle", choices=("active", "blocked"))

    reopen_parser = subparsers.add_parser("reopen")
    reopen_parser.add_argument("--work-key", required=True)
    reopen_parser.add_argument("--reason", required=True)

    doctor = subparsers.add_parser("doctor")
    doctor.add_argument("--setup", action="store_true")
    doctor.add_argument("--json", action="store_true")

    selftest = subparsers.add_parser("selftest")
    selftest.add_argument("--json", action="store_true")

    for name in ("migrate-legacy", "detach"):
        planned = subparsers.add_parser(name)
        planned.add_argument("--apply", metavar="PLAN_ID")

    subparsers.add_parser("version")
    return parser


def _json_ready(value: object) -> object:
    if isinstance(value, Mapping):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_ready(item) for item in value]
    return value


def _emit(payload: object) -> None:
    print(json.dumps(_json_ready(payload), ensure_ascii=False, sort_keys=True))


def _plan_payload(plan: MutationPlan) -> dict[str, object]:
    return {
        "planId": plan.plan_id,
        **dict(plan.metadata),
        "mutations": [
            {
                "path": mutation.relative_path,
                "beforeHash": mutation.before_hash,
                "afterHash": mutation.after_hash,
            }
            for mutation in plan.mutations
        ],
    }


def _apply_or_print(plan: MutationPlan, requested: str | None) -> int:
    if requested is None:
        _emit(_plan_payload(plan))
        return 0
    if requested != plan.plan_id:
        raise PlanChangedError("plan-id no longer matches current targets")
    apply_plan(plan)
    _emit({"applied": plan.plan_id})
    return 0


def _configuration(repo: Path) -> dict[str, Any]:
    return load_config(repo / ".agent-coordination" / "config.json")


def _claim_expiry(config: dict[str, Any], now: datetime) -> datetime:
    return now + timedelta(minutes=int(config["claimPolicy"]["defaultTtlMinutes"]))


def handle_setup(args: argparse.Namespace) -> int:
    return _apply_or_print(build_setup_plan(args.repo, args.mode), args.apply)


def handle_configure(args: argparse.Namespace) -> int:
    return _apply_or_print(
        build_configuration_plan(args.repo, args.selection), args.apply
    )


def handle_context(args: argparse.Namespace) -> int:
    payload = build_context(
        args.repo, _configuration(args.repo), args.path, args.work_key
    )
    sys.stdout.buffer.write(payload)
    return 0


def handle_claim(args: argparse.Namespace) -> int:
    config = _configuration(args.repo)
    ensure_new_key_allowed(args.repo, args.work_key, config["legacy"]["state"])
    now = datetime.now(UTC)
    request = ClaimRequest(
        work_key=args.work_key,
        owner=args.agent,
        paths=tuple(args.path),
        summary=args.summary,
        base_head=collect_git_facts(args.repo).head,
        now=now,
        expires_at=_claim_expiry(config, now),
    )
    claim = ClaimService(args.repo).claim(request)
    _emit({"workKey": claim["workKey"], "ownerToken": claim["ownerToken"]})
    return 0


def handle_renew(args: argparse.Namespace) -> int:
    config = _configuration(args.repo)
    now = datetime.now(UTC)
    claim = ClaimService(args.repo).renew(
        args.work_key, args.token, _claim_expiry(config, now), now
    )
    _emit({"workKey": claim["workKey"], "expiresAt": claim["expiresAt"]})
    return 0


def handle_release(args: argparse.Namespace) -> int:
    ClaimService(args.repo).release(args.work_key, args.token)
    _emit({"workKey": args.work_key, "released": True})
    return 0


def handle_takeover(args: argparse.Namespace) -> int:
    config = _configuration(args.repo)
    now = datetime.now(UTC)
    claim = ClaimService(args.repo).takeover(
        args.work_key,
        args.agent,
        args.reason,
        now,
        _claim_expiry(config, now),
    )
    _emit({"workKey": claim["workKey"], "ownerToken": claim["ownerToken"]})
    return 0


def handle_docs_route(args: argparse.Namespace) -> int:
    result = route_documents(
        _configuration(args.repo), args.change_type, args.intent, args.path
    )
    _emit(
        {
            "readAlways": result.read_always,
            "readNow": result.read_now,
            "updateAfter": result.update_when,
            "verificationProfile": result.verification_profile,
            "rationale": result.rationale,
        }
    )
    return 0


def handle_handoff(args: argparse.Namespace) -> int:
    config = _configuration(args.repo)
    ensure_new_key_allowed(args.repo, args.work_key, config["legacy"]["state"])
    claims = ClaimService(args.repo)
    claimed = claims.has_claim(args.work_key)
    if args.keep_claim and not claimed:
        raise ConflictError("--keep-claim requires an active claim")
    if claimed and not args.token:
        raise ConflictError("claimed handoff requires --token")
    if claimed and not claims.validate_owner_token(args.work_key, args.token):
        raise ConflictError("invalid owner token")
    claim_metadata = claims.public_metadata(args.work_key) if claimed else None
    target, lifecycle = create_handoff_with_lifecycle(
        args.repo,
        args.work_key,
        args.report,
        claim_metadata,
        keep_claim=args.keep_claim,
    )
    now = datetime.now(UTC)
    if claimed and args.keep_claim:
        claims.retain_for_handoff(args.work_key, args.token, lifecycle, now)
    elif claimed:
        claims.release_to_handoff(args.work_key, args.token, now)
    _emit({"path": str(target), "claimReleased": claimed and not args.keep_claim})
    return 0


def handle_consume(args: argparse.Namespace) -> int:
    result = consume(args.repo, args.work_key)
    _emit(
        {
            "metadata": result.metadata,
            "snapshotMatches": result.snapshot_matches,
            "changedPaths": result.changed_paths,
            "headMatches": result.head_matches,
        }
    )
    return 0


def handle_finalize(args: argparse.Namespace) -> int:
    finalize(
        args.repo,
        args.work_key,
        args.verification,
        args.memory_disposition,
        args.evidence_file,
        args.next_lifecycle,
    )
    _emit({"workKey": args.work_key, "verification": args.verification})
    return 0


def handle_reopen(args: argparse.Namespace) -> int:
    _emit({"path": str(reopen(args.repo, args.work_key, args.reason))})
    return 0


def handle_doctor(args: argparse.Namespace) -> int:
    if args.setup:
        payload = setup_diagnostics(args.repo)
        if args.json:
            _emit(payload)
        else:
            print(
                "\n".join(
                    [
                        f"runtime: {payload['runtime']['installedVersion'] or 'missing'}",
                        f"config: {payload['config']['coordinationVersion'] or 'missing'}",
                        f"readiness: {payload['config']['readiness'] or 'missing'}",
                        f"codex plugin: {'ok' if payload['codexPlugin']['compatible'] else 'incompatible'}",
                        f"codex standalone skills: {'ok' if payload['codexSkills']['compatible'] else 'missing'}",
                        f"claude skills: {'ok' if payload['claudeSkills']['compatible'] else 'missing'}",
                    ]
                )
            )
        return int(payload["exitCode"])
    result = run_doctor(args.repo)
    if args.json:
        print(result.to_json())
    elif result.issues:
        print(
            "\n".join(
                f"{issue.code}: {issue.message}"
                + (f" [{issue.path}]" if issue.path else "")
                for issue in result.issues
            )
        )
    else:
        print("OK")
    return result.exit_code


def handle_selftest(args: argparse.Namespace) -> int:
    payload = run_selftest(args.repo)
    if args.json:
        _emit(payload)
    else:
        for check in payload["checks"]:
            print(f"{check['status']}: {check['name']} - {check['message']}")
            if "remediation" in check:
                print(f"  remedy: {check['remediation']}")
        print("READY" if payload["ready"] else "NOT READY")
    return 0 if payload["ready"] else 2


def handle_migrate_legacy(args: argparse.Namespace) -> int:
    return _apply_or_print(build_migration_plan(args.repo), args.apply)


def handle_detach(args: argparse.Namespace) -> int:
    return _apply_or_print(build_detach_plan(args.repo), args.apply)


def dispatch(namespace: argparse.Namespace) -> int:
    handlers = {
        "setup": handle_setup,
        "configure": handle_configure,
        "context": handle_context,
        "claim": handle_claim,
        "renew": handle_renew,
        "release": handle_release,
        "takeover": handle_takeover,
        "docs-route": handle_docs_route,
        "handoff": handle_handoff,
        "consume": handle_consume,
        "finalize": handle_finalize,
        "reopen": handle_reopen,
        "doctor": handle_doctor,
        "selftest": handle_selftest,
        "migrate-legacy": handle_migrate_legacy,
        "detach": handle_detach,
    }
    return handlers[namespace.command](namespace)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        namespace = parser.parse_args(argv)
        if namespace.command == "version":
            print(__version__)
            return 0
        return dispatch(namespace)
    except P2SError as error:
        print(f"error: {error}", file=sys.stderr)
        return error.exit_code
