"""Round execution, cut handoff, and cut-invariant replay."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Any, Iterable, Sequence

from .model import (
    Codeword,
    Declaration,
    RoundOutcome,
    UpdateSequence,
    Vector,
    as_vector,
    metric_distance2,
    vector_add,
)
from .solver import Checkpoint, InstalledPolicy, PolicyInfeasible


class HandoverError(RuntimeError):
    """Invalid handoff request or handoff state."""


class HandoffConflict(HandoverError):
    """A conflicting/overlapping handoff or stale duty attempted to send."""


class SendingStopped(RuntimeError):
    """Sending has been permanently stopped after a handoff conflict."""


@dataclass(frozen=True)
class HandoffPacket:
    after_round: int
    from_duty: str
    to_duty: str
    epoch: int
    next_round: int
    error: Vector
    reconstruction: Vector
    confirmed_prefix: int
    cut_point: int
    checkpoint: Checkpoint


class HandoffCoordinator:
    """Monotone cut/epoch coordinator; conflicts permanently stop sending."""

    def __init__(self, declaration: Declaration) -> None:
        self.declaration = declaration
        self.allowed_cuts = set(declaration.cut_points)
        self.active_duty = "duty-0"
        self.epoch = 0
        self.completed_round = 0
        self.stopped = False
        self.handoffs: list[HandoffPacket] = []
        self._used_cuts: set[int] = set()
        self.duty_epochs: dict[str, int] = {"duty-0": 0}

    def halt(self, reason: str) -> None:
        self.stopped = True
        raise HandoffConflict(reason)

    def note_completed(self, round_number: int) -> None:
        if round_number > self.completed_round:
            self.completed_round = round_number

    def handoff(
        self,
        *,
        after_round: int,
        from_duty: str,
        to_duty: str,
        checkpoint: Checkpoint,
        error: Vector,
        reconstruction: Vector,
        confirmed_prefix: int | None = None,
    ) -> HandoffPacket:
        if self.stopped:
            self.halt("handoff requested after sending was stopped")
        if type(after_round) is not int or not (1 <= after_round < self.declaration.horizon):
            self.halt(f"cut after round {after_round} is outside the executable horizon")
        if after_round not in self.allowed_cuts:
            self.halt(f"round {after_round} is not a declared allowed cut point")
        if after_round != self.completed_round:
            self.halt(
                f"handoff after round {after_round} conflicts with completed round "
                f"{self.completed_round}; late progress cannot move rounds backward"
            )
        if from_duty != self.active_duty:
            self.halt(f"duty {from_duty!r} is not the active duty {self.active_duty!r}")
        if not to_duty or to_duty == from_duty:
            self.halt("a handoff must name a distinct successor duty")
        if after_round in self._used_cuts:
            self.halt(f"cut after round {after_round} was already used")
        if to_duty in self.duty_epochs:
            self.halt(f"successor duty {to_duty!r} has already participated in a handoff")

        self.epoch += 1
        self.active_duty = to_duty
        self._used_cuts.add(after_round)
        self.duty_epochs[to_duty] = self.epoch
        packet = HandoffPacket(
            after_round=after_round,
            from_duty=from_duty,
            to_duty=to_duty,
            epoch=self.epoch,
            next_round=after_round + 1,
            error=error,
            reconstruction=reconstruction,
            confirmed_prefix=self.completed_round
            if confirmed_prefix is None
            else confirmed_prefix,
            cut_point=after_round,
            checkpoint=checkpoint,
        )
        self.handoffs.append(packet)
        return packet


@dataclass
class SequenceRun:
    sequence_id: str
    outcomes: tuple[RoundOutcome, ...]
    packets: tuple[HandoffPacket, ...] = ()
    coordinator: HandoffCoordinator | None = None
    records: tuple[Any, ...] = ()

    @property
    def codewords(self) -> tuple[Codeword, ...]:
        return tuple(outcome.codeword for outcome in self.outcomes)

    @property
    def code_stream(self) -> tuple[Vector, ...]:
        return tuple(outcome.codeword.vector for outcome in self.outcomes)

    @property
    def total_loss2(self) -> Fraction:
        weights = self.coordinator.declaration.round_weights if self.coordinator else None
        total = Fraction(0)
        for outcome in self.outcomes:
            weight = weights[outcome.round - 1] if weights is not None else Fraction(1)
            total += weight * outcome.deviation2
        return total

    @property
    def all_within_bounds(self) -> bool:
        return all(o.feasible and o.deviation2 <= o.bound2 for o in self.outcomes)

    def reconstruction_stream(self) -> tuple[Vector, ...]:
        return tuple(o.reconstruction for o in self.outcomes)


class PolicySession:
    """One deterministic execution of an installed policy by one duty."""

    def __init__(
        self,
        policy: InstalledPolicy,
        *,
        duty_id: str = "duty-0",
        coordinator: HandoffCoordinator | None = None,
        publisher: Any | None = None,
    ) -> None:
        self.policy = policy
        self.duty_id = duty_id
        self.coordinator = coordinator
        self.publisher = publisher
        self.checkpoint = policy.root_checkpoint()
        self.completed_round = 0
        self.reconstruction = policy.declaration.initial_reconstruction
        self.reference = policy.declaration.initial_reference
        self.error = policy.declaration.initial_error
        self.outcomes: list[RoundOutcome] = []
        self.records: list[Any] = []
        self.stopped = False

    @classmethod
    def resume(
        cls,
        policy: InstalledPolicy,
        packet: HandoffPacket,
        *,
        duty_id: str | None = None,
        coordinator: HandoffCoordinator | None = None,
        publisher: Any | None = None,
    ) -> "PolicySession":
        session = cls(
            policy,
            duty_id=duty_id or packet.to_duty,
            coordinator=coordinator,
            publisher=publisher,
        )
        if packet.checkpoint.policy_digest != policy.policy_digest:
            raise PolicyInfeasible("handoff checkpoint does not match installed policy")
        session.checkpoint = packet.checkpoint
        session.completed_round = packet.after_round
        session.reconstruction = packet.reconstruction
        # E = R - Y, so Y = R - E.  No old raw update vector is required.
        session.reference = vector_add(packet.reconstruction, packet.error, -1)
        session.error = packet.error
        return session

    def _check_can_send(self) -> None:
        if self.stopped:
            raise SendingStopped(f"duty {self.duty_id!r} session is stopped")
        if self.completed_round >= self.policy.horizon:
            raise SendingStopped("all declared rounds have already been sent")
        if self.coordinator is not None:
            if self.coordinator.stopped:
                raise SendingStopped("handoff coordinator has stopped sending")
            if self.coordinator.active_duty != self.duty_id:
                self.coordinator.halt(
                    f"inactive duty {self.duty_id!r} attempted to send; "
                    f"active duty is {self.coordinator.active_duty!r}"
                )

    def send_update(
        self, update: Sequence[Any] | Vector, *, sequence_id: str = ""
    ) -> tuple[RoundOutcome, Any | None]:
        self._check_can_send()
        update_vector = as_vector(update, "actual update")
        step = self.policy.step(self.checkpoint, update_vector)
        choice = step.choice
        round_index = self.completed_round  # zero-based

        next_reconstruction = vector_add(self.reconstruction, choice.codeword.vector)
        next_reference = vector_add(self.reference, update_vector)
        next_error = vector_add(next_reconstruction, next_reference, -1)
        loss2 = metric_distance2(self.policy.declaration.metric, next_error)
        bound2 = self.policy.declaration.bounds2[round_index]
        outcome = RoundOutcome(
            round=round_index + 1,
            update=update_vector,
            codeword=choice.codeword,
            reconstruction=next_reconstruction,
            reference=next_reference,
            error=next_error,
            deviation2=loss2,
            bound2=bound2,
            feasible=loss2 <= bound2,
        )
        if not outcome.feasible:
            # The synthesizer should have excluded this; defensive failure is
            # preferable to emitting an out-of-bound round.
            self.stopped = True
            raise PolicyInfeasible(
                f"round {outcome.round} selected code violates published bound: "
                f"{loss2} > {bound2}"
            )

        self.outcomes.append(outcome)
        self.checkpoint = step.checkpoint
        self.completed_round = outcome.round
        self.reconstruction = next_reconstruction
        self.reference = next_reference
        self.error = next_error
        if self.coordinator is not None:
            self.coordinator.note_completed(outcome.round)

        record = None
        if self.publisher is not None:
            publish = getattr(self.publisher, "publish_outcome", None)
            if publish is None:
                raise TypeError("publisher must expose publish_outcome(outcome, policy)")
            record = publish(outcome, self.policy)
            self.records.append(record)
        return outcome, record

    def handoff(
        self, after_round: int, to_duty: str, *, confirmed_prefix: int | None = None
    ) -> HandoffPacket:
        if self.coordinator is None:
            raise HandoverError("session was not attached to a HandoffCoordinator")
        return self.coordinator.handoff(
            after_round=after_round,
            from_duty=self.duty_id,
            to_duty=to_duty,
            checkpoint=self.checkpoint,
            error=self.error,
            reconstruction=self.reconstruction,
            confirmed_prefix=confirmed_prefix,
        )


def run_sequence(
    policy: InstalledPolicy,
    sequence: UpdateSequence,
    *,
    handoff_schedule: Iterable[int] = (),
    publisher: Any | None = None,
    initial_duty: str = "duty-0",
) -> SequenceRun:
    """Replay one actual sequence, performing handoffs after selected cuts.

    ``handoff_schedule`` contains 1-based round boundaries.  Every boundary
    must be one of the declaration's allowed cut points.
    """
    declaration = policy.declaration
    requested = tuple(sorted(set(int(k) for k in handoff_schedule)))
    if any(k not in declaration.cut_points for k in requested):
        raise HandoverError(f"handoff schedule {requested} contains undeclared cut points")
    # Boundary cuts 0 and H describe start/end of the whole horizon and do not
    # create an intermediate duty transition.
    schedule = tuple(k for k in requested if 1 <= k < declaration.horizon)

    coordinator = HandoffCoordinator(declaration)
    session = PolicySession(
        policy, duty_id=initial_duty, coordinator=coordinator, publisher=publisher
    )
    packets: list[HandoffPacket] = []
    records: list[Any] = []
    outcomes: list[RoundOutcome] = []

    for update in sequence.updates:
        outcome, record = session.send_update(update, sequence_id=sequence.sequence_id)
        outcomes.append(outcome)
        if record is not None:
            records.append(record)
        if outcome.round in schedule:
            packet = session.handoff(outcome.round, f"relief-{len(packets) + 1}")
            packets.append(packet)
            session = PolicySession.resume(
                policy,
                packet,
                coordinator=coordinator,
                publisher=publisher,
            )

    return SequenceRun(
        sequence_id=sequence.sequence_id,
        outcomes=tuple(outcomes),
        packets=tuple(packets),
        coordinator=coordinator,
        records=tuple(records),
    )


@dataclass(frozen=True)
class DeclarationEvaluation:
    """All declared actual sequences replayed under one installed policy."""

    runs: tuple[SequenceRun, ...]
    worst_total_loss2: Fraction

    @property
    def all_feasible(self) -> bool:
        return all(run.all_within_bounds for run in self.runs)

    def run_for(self, sequence_id: str) -> SequenceRun:
        for run in self.runs:
            if run.sequence_id == sequence_id:
                return run
        raise KeyError(f"unknown sequence {sequence_id!r}")


def evaluate_declaration(
    policy: InstalledPolicy,
    *,
    handoff_schedule: Iterable[int] = (),
) -> DeclarationEvaluation:
    """Replay every public sequence and return the realized worst total loss."""
    runs = tuple(
        run_sequence(policy, sequence, handoff_schedule=handoff_schedule)
        for sequence in policy.declaration.sequences
    )
    return DeclarationEvaluation(
        runs=runs,
        worst_total_loss2=max(run.total_loss2 for run in runs),
    )
