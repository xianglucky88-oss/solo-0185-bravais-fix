"""Command-line end-to-end demonstration for the handoff package.

Run from the repository root::

    python3 -m bravaisfix.handoff.cli demo
"""

from __future__ import annotations

import argparse
import json
from fractions import Fraction
from typing import Any

from .factory import three_round_demo_declaration
from .ledger import ControlPlane, IndependentAuditor, Receipt
from .runtime import run_sequence
from .solver import PolicyInfeasible, install_policy


def _vector_json(vector) -> list[str]:
    return [str(Fraction(x)) for x in vector]


def _issue_json(issue) -> dict[str, Any] | None:
    if issue is None:
        return None
    return {
        "round": issue.round,
        "kind": issue.kind,
        "reasons": list(issue.reasons),
        "receipt_id": issue.receipt_id,
    }


def run_demo() -> int:
    declaration = three_round_demo_declaration()
    try:
        policy = install_policy(declaration)
    except PolicyInfeasible as exc:
        print(
            json.dumps(
                {"installed": False, "reason": str(exc)},
                ensure_ascii=False,
                indent=2,
                default=str,
            )
        )
        return 2

    schedules = ((), (1,), (2,), (1, 2))
    invariance: list[dict[str, Any]] = []
    for sequence in declaration.sequences:
        streams: dict[str, list[list[str]]] = {}
        final_run = None
        for schedule in schedules:
            run = run_sequence(policy, sequence, handoff_schedule=schedule)
            final_run = run
            key = "-".join(map(str, schedule)) or "no-cut"
            streams[key] = [_vector_json(code) for code in run.code_stream]
            if not run.all_within_bounds:
                raise RuntimeError(f"round bound violated for {sequence.sequence_id}")
        base = streams["no-cut"]
        if any(stream != base for stream in streams.values()):
            raise RuntimeError("cut schedules produced different code streams")
        invariance.append(
            {
                "sequence_id": sequence.sequence_id,
                "code_stream": base,
                "round_reconstruction": [
                    _vector_json(outcome.reconstruction) for outcome in final_run.outcomes
                ],
                "round_deviation2": [str(outcome.deviation2) for outcome in final_run.outcomes],
                "worst_sequence_total_loss": str(final_run.total_loss2),
                "cut_schedules": list(streams),
                "cut_streams_identical": True,
            }
        )

    # Full control-plane publication plus deliberately out-of-order receipts.
    plane = ControlPlane(declaration, policy)
    protocol_run = run_sequence(
        policy,
        declaration.sequences[0],
        handoff_schedule=(1, 2),
        publisher=plane.publication,
    )
    audit = IndependentAuditor(declaration).audit_records(plane.publication.records())
    ledger = plane.confirmations

    receipt_events = []
    for receipt in (
        Receipt("receipt-r3", 3, (Fraction(0),), (Fraction(4),)),
        Receipt("receipt-r1", 1, (Fraction(4),), (Fraction(4),)),
        Receipt("receipt-r2", 2, (Fraction(0),), (Fraction(4),)),
    ):
        result = ledger.ingest(receipt)
        receipt_events.append(
            {
                "receipt_id": receipt.receipt_id,
                "round": receipt.round,
                "confirmed_prefix": result.confirmed_prefix,
                "earliest_issue": _issue_json(result.issue),
                "duplicate": result.duplicate,
            }
        )
    duplicate = ledger.ingest(Receipt("receipt-r3", 3, (Fraction(0),), (Fraction(4),)))

    # A separate stream shows that a wrong received code is rejected even when
    # the sender's own cumulative deviation remains within its bound.
    fault_plane = ControlPlane(declaration, policy)
    run_sequence(policy, declaration.sequences[1], publisher=fault_plane.publication)
    fault_ledger = fault_plane.confirmations
    fault_ledger.ingest(Receipt("fault-r1", 1, (Fraction(4),), (Fraction(4),)))
    fault_result = fault_ledger.ingest(
        Receipt("fault-r2-code", 2, (Fraction(5),), (Fraction(9),))
    )

    report = {
        "installed": True,
        "policy": policy.manifest(),
        "sequence_replays": invariance,
        "publication_and_receipts": {
            "hash_chain_valid": audit.valid,
            "published_records": len(plane.publication.records()),
            "handoff_packets": len(protocol_run.packets),
            "out_of_order_events": receipt_events,
            "duplicate_ignored": duplicate.duplicate,
            "confirmed_prefix": ledger.confirmed_prefix,
            "earliest_issue": _issue_json(ledger.earliest_issue()),
        },
        "wrong_received_code_case": {
            "confirmed_prefix": fault_ledger.confirmed_prefix,
            "round_2_status": fault_ledger.round_status(2),
            "earliest_issue": _issue_json(fault_ledger.earliest_issue()),
            "ingest_rejected": fault_result.evaluation.rejected
            if fault_result.evaluation
            else None,
            "reasons": fault_result.evaluation.reasons if fault_result.evaluation else (),
        },
    }
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python3 -m bravaisfix.handoff.cli",
        description="Run the exact lattice handoff policy/protocol demonstration.",
    )
    parser.add_argument("command", nargs="?", default="demo", choices=("demo",))
    args = parser.parse_args(argv)
    if args.command == "demo":
        return run_demo()
    parser.error(f"unknown command {args.command}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
