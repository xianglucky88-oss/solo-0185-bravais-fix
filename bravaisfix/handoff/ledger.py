"""Verifiable sent-code publication and idempotent downstream receipts.

The publication log is an append-only hash chain.  The confirmation ledger
treats receipts as sparse round slots: duplicates have no effect, late/out-of
order receipts fill slots but cannot move the contiguous confirmed prefix
backwards, and the earliest missing or rejected round is always queryable.

Downstream cumulative reconstruction is recomputed from physical code vectors,
the round number, and the public initial reconstruction only.  Sender-side
cumulative values are never trusted for this check.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Any, Mapping, Sequence

from ..coordinates import combine
from .model import (
    Declaration,
    RoundOutcome,
    Vector,
    as_vector,
    sha256_hex,
    vector_add,
    vector_key,
)
from .solver import InstalledPolicy

GENESIS_HASH = "0" * 64


class PublicationError(RuntimeError):
    """The published record chain is invalid or out of round order."""


class ReceiptError(ValueError):
    """A receipt is malformed or reuses an id with different content."""


@dataclass(frozen=True)
class SentRecord:
    round: int
    code: Vector
    coefficients: tuple[int, ...]
    code_id: str
    reconstruction: Vector
    deviation2: Fraction
    policy_digest: str
    declaration_digest: str
    previous_hash: str
    record_hash: str

    def verification_payload(self) -> dict[str, Any]:
        return {
            "round": self.round,
            "code": self.code,
            "coefficients": self.coefficients,
            "code_id": self.code_id,
            "reconstruction": self.reconstruction,
            "deviation2": self.deviation2,
            "policy_digest": self.policy_digest,
            "declaration_digest": self.declaration_digest,
            "previous_hash": self.previous_hash,
        }


class PublicationLog:
    """Control-side append-only, hash-chained record of actually sent codes."""

    def __init__(self, declaration: Declaration, policy: InstalledPolicy | None = None) -> None:
        self.declaration = declaration
        self.policy_digest = policy.policy_digest if policy is not None else ""
        self._records: dict[int, SentRecord] = {}
        self._chain: list[SentRecord] = []
        self._last_hash = GENESIS_HASH

    @property
    def horizon(self) -> int:
        return self.declaration.horizon

    def publish_outcome(
        self, outcome: RoundOutcome, policy: InstalledPolicy | None = None
    ) -> SentRecord:
        if outcome.round != len(self._chain) + 1:
            raise PublicationError(
                f"sent rounds must be published sequentially; next expected "
                f"{len(self._chain) + 1}, got {outcome.round}"
            )
        policy_digest = policy.policy_digest if policy is not None else self.policy_digest
        declaration_digest = (
            policy.declaration.fingerprint()
            if policy is not None
            else self.declaration.fingerprint()
        )
        payload = {
            "round": outcome.round,
            "code": outcome.codeword.vector,
            "coefficients": outcome.codeword.coefficients,
            "code_id": outcome.codeword.code_id,
            "reconstruction": outcome.reconstruction,
            "deviation2": outcome.deviation2,
            "policy_digest": policy_digest,
            "declaration_digest": declaration_digest,
            "previous_hash": self._last_hash,
        }
        record_hash = sha256_hex(payload)
        record = SentRecord(
            round=outcome.round,
            code=outcome.codeword.vector,
            coefficients=outcome.codeword.coefficients,
            code_id=outcome.codeword.code_id,
            reconstruction=outcome.reconstruction,
            deviation2=outcome.deviation2,
            policy_digest=policy_digest,
            declaration_digest=declaration_digest,
            previous_hash=self._last_hash,
            record_hash=record_hash,
        )
        self._records[outcome.round] = record
        self._chain.append(record)
        self._last_hash = record_hash
        return record

    def get(self, round_number: int) -> SentRecord | None:
        return self._records.get(round_number)

    def records(self) -> tuple[SentRecord, ...]:
        return tuple(self._chain)

    def verify_chain(self) -> tuple[bool, tuple[str, ...]]:
        errors: list[str] = []
        previous = GENESIS_HASH
        reconstructed = self.declaration.initial_reconstruction
        for expected_round, record in enumerate(self._chain, start=1):
            if record.round != expected_round:
                errors.append(f"record round {record.round} is not at chain position {expected_round}")
            if record.previous_hash != previous:
                errors.append(f"round {record.round}: broken previous-hash link")
            expected_hash = sha256_hex(record.verification_payload())
            if expected_hash != record.record_hash:
                errors.append(f"round {record.round}: record hash mismatch")
            expected_physical = tuple(
                Fraction(x)
                for x in combine(self.declaration.basis.columns, record.coefficients)
            )
            if vector_key(record.code) != vector_key(expected_physical):
                errors.append(f"round {record.round}: published code is not its lattice point")
            reconstructed = vector_add(reconstructed, record.code)
            if vector_key(reconstructed) != vector_key(record.reconstruction):
                errors.append(f"round {record.round}: sender reconstruction is not the code stream sum")
            previous = record.record_hash
        if len(self._chain) != self.horizon:
            errors.append(
                f"publication has {len(self._chain)} rounds, declaration horizon is {self.horizon}"
            )
        return (not errors, tuple(errors))


@dataclass(frozen=True)
class Receipt:
    """A downstream model's actual receipt for one physical codeword."""

    receipt_id: str
    round: int
    received_code: Vector
    reported_reconstruction: Vector
    note: str = ""

    def __post_init__(self) -> None:
        if not self.receipt_id or not isinstance(self.receipt_id, str):
            raise ReceiptError("receipt_id must be non-empty")
        if type(self.round) is not int or self.round < 1:
            raise ReceiptError("receipt round must be a positive integer")
        object.__setattr__(self, "received_code", as_vector(self.received_code, "received_code"))
        object.__setattr__(
            self,
            "reported_reconstruction",
            as_vector(self.reported_reconstruction, "reported_reconstruction"),
        )

    def content_hash(self) -> str:
        return sha256_hex(
            {
                "receipt_id": self.receipt_id,
                "round": self.round,
                "received_code": self.received_code,
                "reported_reconstruction": self.reported_reconstruction,
                "note": self.note,
            }
        )


@dataclass(frozen=True)
class RoundEvaluation:
    round: int
    receipt_id: str
    rejected: bool
    reasons: tuple[str, ...]
    expected_code: Vector | None
    expected_reconstruction: Vector | None


@dataclass(frozen=True)
class Issue:
    round: int
    kind: str  # missing | rejected
    reasons: tuple[str, ...]
    receipt_id: str | None = None


@dataclass(frozen=True)
class IngestResult:
    duplicate: bool
    round: int
    confirmed_prefix: int
    issue: Issue | None
    evaluation: RoundEvaluation | None


class ConfirmationLedger:
    """Sparse receipt slots with monotone contiguous confirmation."""

    def __init__(
        self,
        publication: PublicationLog,
        *,
        initial_reconstruction: Vector | None = None,
        horizon: int | None = None,
    ) -> None:
        self.publication = publication
        self.initial_reconstruction = (
            initial_reconstruction
            if initial_reconstruction is not None
            else publication.declaration.initial_reconstruction
        )
        self.horizon = horizon or publication.horizon
        self._receipts: dict[int, Receipt] = {}
        self._receipt_ids: dict[str, int] = {}
        self._content_hashes: dict[str, int] = {}
        self._conflicting: dict[int, Receipt] = {}
        self._id_conflicts: dict[str, Receipt] = {}
        self._evaluations: dict[int, RoundEvaluation] = {}
        self._confirmed_prefix = 0

    @staticmethod
    def reconstruction_from_code_stream(
        initial_reconstruction: Vector, code_stream: Mapping[int, Vector] | Sequence[Vector]
    ) -> Vector:
        """Recompute R_t using only physical codes, rounds, and public R0."""
        total = as_vector(initial_reconstruction, "initial_reconstruction")
        if isinstance(code_stream, Mapping):
            rounds = sorted(code_stream)
            if rounds != list(range(1, len(rounds) + 1)):
                raise ValueError("code stream must be contiguous from round 1")
            ordered = [code_stream[r] for r in rounds]
        else:
            ordered = tuple(as_vector(code, "code") for code in code_stream)
        for code in ordered:
            total = vector_add(total, code)
        return total

    def _evaluate_round(self, round_number: int) -> RoundEvaluation:
        receipt = self._receipts[round_number]
        sent = self.publication.get(round_number)
        reasons: list[str] = []
        expected_code: Vector | None = None
        expected_r: Vector | None = None
        rejected = False

        if sent is None:
            rejected = True
            reasons.append("sent_record_missing")
        else:
            expected_code = sent.code
            if vector_key(receipt.received_code) != vector_key(sent.code):
                rejected = True
                reasons.append("received_code_differs_from_published_code")

        if all(r in self._receipts for r in range(1, round_number + 1)):
            stream = {r: self._receipts[r].received_code for r in range(1, round_number + 1)}
            expected_r = self.reconstruction_from_code_stream(self.initial_reconstruction, stream)
            if vector_key(receipt.reported_reconstruction) != vector_key(expected_r):
                rejected = True
                reasons.append("reported_reconstruction_differs_from_received_code_stream")
        else:
            reasons.append("earlier_receipt_missing_cumulative_check_pending")

        evaluation = RoundEvaluation(
            round=round_number,
            receipt_id=receipt.receipt_id,
            rejected=rejected,
            reasons=tuple(reasons),
            expected_code=expected_code,
            expected_reconstruction=expected_r,
        )
        self._evaluations[round_number] = evaluation
        return evaluation

    def _rebuild_prefix(self) -> None:
        prefix = 0
        for round_number in range(1, self.horizon + 1):
            receipt = self._receipts.get(round_number)
            if receipt is None:
                break
            evaluation = self._evaluations.get(round_number)
            if evaluation is None:
                evaluation = self._evaluate_round(round_number)
            if evaluation.rejected:
                break
            # Cumulative check must have been possible.  In a sequential scan
            # all earlier receipts exist; a pending reason means impossible.
            if any("cumulative_check_pending" in reason for reason in evaluation.reasons):
                break
            prefix = round_number
        self._confirmed_prefix = prefix

    def ingest(self, receipt: Receipt) -> IngestResult:
        if type(receipt.round) is not int or not 1 <= receipt.round <= self.horizon:
            raise ReceiptError(f"receipt round {receipt.round} outside horizon 1..{self.horizon}")

        old_round = self._receipt_ids.get(receipt.receipt_id)
        if old_round is not None:
            old = self._receipts.get(old_round)
            if old is not None and old.content_hash() == receipt.content_hash():
                return IngestResult(
                    duplicate=True,
                    round=receipt.round,
                    confirmed_prefix=self._confirmed_prefix,
                    issue=self.earliest_issue(),
                    evaluation=self._evaluations.get(receipt.round),
                )
            self._id_conflicts[receipt.receipt_id] = receipt
            self._conflicting[receipt.round] = receipt
            evaluation = RoundEvaluation(
                round=receipt.round,
                receipt_id=receipt.receipt_id,
                rejected=True,
                reasons=("receipt_id_reused_with_different_content",),
                expected_code=(self.publication.get(receipt.round).code
                               if self.publication.get(receipt.round) else None),
                expected_reconstruction=None,
            )
            self._evaluations[receipt.round] = evaluation
            self._rebuild_prefix()
            return IngestResult(False, receipt.round, self._confirmed_prefix,
                                self.earliest_issue(), evaluation)

        content_hash = receipt.content_hash()
        content_round = self._content_hashes.get(content_hash)
        if content_round is not None:
            return IngestResult(
                duplicate=True,
                round=content_round,
                confirmed_prefix=self._confirmed_prefix,
                issue=self.earliest_issue(),
                evaluation=self._evaluations.get(content_round),
            )

        existing = self._receipts.get(receipt.round)
        if existing is not None:
            if existing.content_hash() == content_hash:
                return IngestResult(
                    duplicate=True,
                    round=receipt.round,
                    confirmed_prefix=self._confirmed_prefix,
                    issue=self.earliest_issue(),
                    evaluation=self._evaluations.get(receipt.round),
                )
            self._conflicting[receipt.round] = receipt
            evaluation = RoundEvaluation(
                round=receipt.round,
                receipt_id=receipt.receipt_id,
                rejected=True,
                reasons=("conflicting_receipt_for_same_round",),
                expected_code=(self.publication.get(receipt.round).code
                               if self.publication.get(receipt.round) else None),
                expected_reconstruction=None,
            )
            self._evaluations[receipt.round] = evaluation
            self._rebuild_prefix()
            return IngestResult(False, receipt.round, self._confirmed_prefix,
                                self.earliest_issue(), evaluation)

        self._receipts[receipt.round] = receipt
        self._receipt_ids[receipt.receipt_id] = receipt.round
        self._content_hashes[content_hash] = receipt.round
        self._evaluate_round(receipt.round)

        # Re-evaluate later rounds whose cumulative stream may now be complete.
        for later in range(receipt.round + 1, self.horizon + 1):
            if later in self._receipts:
                self._evaluate_round(later)
        self._rebuild_prefix()

        return IngestResult(
            duplicate=False,
            round=receipt.round,
            confirmed_prefix=self._confirmed_prefix,
            issue=self.earliest_issue(),
            evaluation=self._evaluations.get(receipt.round),
        )

    def earliest_issue(self) -> Issue | None:
        for round_number in range(1, self.horizon + 1):
            receipt = self._receipts.get(round_number)
            evaluation = self._evaluations.get(round_number)
            if receipt is None:
                return Issue(round_number, "missing", ("receipt_not_received",))
            if evaluation is not None and evaluation.rejected:
                return Issue(
                    round_number,
                    "rejected",
                    evaluation.reasons,
                    evaluation.receipt_id,
                )
            if evaluation is not None and any(
                "cumulative_check_pending" in reason for reason in evaluation.reasons
            ):
                # A missing earlier slot must have been returned above.
                return Issue(round_number, "pending", evaluation.reasons, receipt.receipt_id)
        return None

    @property
    def confirmed_prefix(self) -> int:
        return self._confirmed_prefix

    def confirmed_rounds(self) -> tuple[int, ...]:
        return tuple(range(1, self._confirmed_prefix + 1))

    def round_status(self, round_number: int) -> str:
        if round_number <= self._confirmed_prefix:
            return "confirmed"
        evaluation = self._evaluations.get(round_number)
        if evaluation is not None and evaluation.rejected:
            return "rejected"
        if round_number in self._receipts:
            return "pending"
        return "missing"

    def evaluation(self, round_number: int) -> RoundEvaluation | None:
        return self._evaluations.get(round_number)

    def receipt(self, round_number: int) -> Receipt | None:
        return self._receipts.get(round_number)


class ControlPlane:
    """Convenience facade for the control-end publication/receipt service."""

    def __init__(self, declaration: Declaration, policy: InstalledPolicy | None = None) -> None:
        self.declaration = declaration
        self.publication = PublicationLog(declaration, policy)
        self.confirmations = ConfirmationLedger(self.publication)

    def publish(self, outcome: RoundOutcome, policy: InstalledPolicy | None = None) -> SentRecord:
        return self.publication.publish_outcome(outcome, policy)

    def receive_receipt(self, receipt: Receipt) -> IngestResult:
        return self.confirmations.ingest(receipt)


@dataclass(frozen=True)
class AuditReport:
    valid: bool
    errors: tuple[str, ...]
    reconstructions: Mapping[int, Vector]
    record_hashes: tuple[str, ...]


def audit_publication_records(
    records: Sequence[SentRecord],
    declaration: Declaration,
    *,
    initial_reconstruction: Vector | None = None,
) -> AuditReport:
    """Verify an exported record batch as an independent receiver would.

    The auditor checks the hash chain, round continuity, original-lattice
    physical codes, and the sender's cumulative reconstruction.  Downstream
    receipt confirmation separately recomputes from received physical codes.
    """
    r0 = (
        initial_reconstruction
        if initial_reconstruction is not None
        else declaration.initial_reconstruction
    )
    errors: list[str] = []
    reconstructions: dict[int, Vector] = {}
    hashes: list[str] = []
    previous = GENESIS_HASH
    reconstruction = as_vector(r0, "initial_reconstruction")

    for expected_round, record in enumerate(records, start=1):
        if record.round != expected_round:
            errors.append(
                f"record round {record.round} appears at chain position {expected_round}"
            )
        if record.previous_hash != previous:
            errors.append(f"round {record.round}: previous hash link is invalid")
        if sha256_hex(record.verification_payload()) != record.record_hash:
            errors.append(f"round {record.round}: record hash verification failed")
        expected_physical = tuple(
            Fraction(x)
            for x in combine(declaration.basis.columns, record.coefficients)
        )
        if vector_key(record.code) != vector_key(expected_physical):
            errors.append(f"round {record.round}: code is not in the published original lattice")
        reconstruction = vector_add(reconstruction, record.code)
        reconstructions[record.round] = reconstruction
        if vector_key(reconstruction) != vector_key(record.reconstruction):
            errors.append(f"round {record.round}: published reconstruction is not the code sum")
        previous = record.record_hash
        hashes.append(record.record_hash)

    if len(records) != declaration.horizon:
        errors.append(
            f"expected {declaration.horizon} published rounds, received {len(records)}"
        )
    return AuditReport(
        valid=not errors,
        errors=tuple(errors),
        reconstructions=dict(reconstructions),
        record_hashes=tuple(hashes),
    )


class IndependentAuditor:
    """A separate receiver side that audits exported sent-code records."""

    def __init__(self, declaration: Declaration) -> None:
        self.declaration = declaration
        self.audit: AuditReport | None = None

    def audit_records(self, records: Sequence[SentRecord]) -> AuditReport:
        self.audit = audit_publication_records(records, self.declaration)
        if not self.audit.valid:
            raise PublicationError("; ".join(self.audit.errors))
        return self.audit

