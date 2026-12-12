"""Exact finite-horizon robust policy synthesis.

The synthesis is a backward induction over the finite public scenario tree.
A controller node is ``(completed_round, observed update prefix, current
cumulative error)``.  After observing the next actual update, the installed
deterministic table selects one published codeword.  The recursion uses exact
:class:`Fraction` costs and rejects the installation when no causal strategy
can satisfy every published bound.

A runtime checkpoint is only the integer graph state plus the carried error.
It is transferred at a declared cut; raw old update vectors are not part of the
handoff packet.  Because checkpoint transitions depend only on the installed
graph and the newly observed update, every cut schedule replays the same
code stream for the same actual sequence.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction
import sys
from typing import Mapping

from .model import (
    Codeword,
    Declaration,
    Vector,
    metric_distance2,
    sha256_hex,
    vector_add,
    vector_key,
)


class InstallationError(RuntimeError):
    """Base class for a policy that cannot be installed as required."""


class PolicyInfeasible(InstallationError):
    """No online causal strategy guarantees all declared sequences/bounds."""


@dataclass(frozen=True)
class Checkpoint:
    """Opaque-ish continuation state transferred across a duty cut."""

    state_id: int
    round: int
    error: Vector
    policy_digest: str

    def token(self) -> str:
        return f"hp-{self.policy_digest[:12]}-s{self.state_id}-r{self.round}"


@dataclass(frozen=True)
class Choice:
    codeword: Codeword
    next_state_id: int
    round_loss2: Fraction
    future_worst_cost: Fraction
    total_worst_cost: Fraction


@dataclass(frozen=True)
class StateNode:
    state_id: int
    round: int
    prefix: tuple[Vector, ...]
    error: Vector
    value: Fraction
    decisions: Mapping[Vector, Choice] = field(default_factory=dict)

    def decision_for(self, update: Vector) -> Choice:
        try:
            return self.decisions[update]
        except KeyError as exc:
            raise KeyError(
                f"policy has no decision at state {self.state_id} for update {update!r}"
            ) from exc


@dataclass(frozen=True)
class PolicyStep:
    choice: Choice
    checkpoint: Checkpoint


class InstalledPolicy:
    """A deterministic, exact minimax policy installed at every duty end."""

    def __init__(
        self,
        declaration: Declaration,
        nodes: Mapping[int, StateNode],
        root_id: int,
        worst_cost2: Fraction,
        policy_digest: str,
    ) -> None:
        self.declaration = declaration
        self.nodes = dict(nodes)
        self.root_id = root_id
        self.worst_cost2 = worst_cost2
        self.policy_digest = policy_digest

    @property
    def horizon(self) -> int:
        return self.declaration.horizon

    def root_checkpoint(self) -> Checkpoint:
        root = self.nodes[self.root_id]
        return Checkpoint(root.state_id, root.round, root.error, self.policy_digest)

    def step(self, checkpoint: Checkpoint, update: Vector) -> PolicyStep:
        if checkpoint.policy_digest != self.policy_digest:
            raise InstallationError("checkpoint belongs to a different installed policy")
        node = self.nodes.get(checkpoint.state_id)
        if node is None:
            raise InstallationError(f"unknown policy state {checkpoint.state_id}")
        if node.round != checkpoint.round or node.error != checkpoint.error:
            raise InstallationError("checkpoint does not match the installed policy state")
        choice = node.decision_for(update)
        next_node = self.nodes[choice.next_state_id]
        next_checkpoint = Checkpoint(
            next_node.state_id, next_node.round, next_node.error, self.policy_digest
        )
        return PolicyStep(choice=choice, checkpoint=next_checkpoint)

    def decision_table_digest(self) -> str:
        table = []
        for state_id in sorted(self.nodes):
            node = self.nodes[state_id]
            table.append(
                {
                    "state": state_id,
                    "round": node.round,
                    "prefix": [vector_key(u) for u in node.prefix],
                    "error": vector_key(node.error),
                    "value": str(node.value),
                    "decisions": {
                        "|".join(map(str, vector_key(u))): {
                            "code": choice.codeword.coefficients,
                            "next": choice.next_state_id,
                            "total": str(choice.total_worst_cost),
                        }
                        for u, choice in sorted(
                            node.decisions.items(), key=lambda item: vector_key(item[0])
                        )
                    },
                }
            )
        return sha256_hex({"declaration": self.declaration.fingerprint(), "table": table})

    def manifest(self) -> dict:
        return {
            "declaration_digest": self.declaration.fingerprint(),
            "policy_digest": self.policy_digest,
            "decision_table_digest": self.decision_table_digest(),
            "horizon": self.horizon,
            "worst_total_squared_loss": str(self.worst_cost2),
            "state_count": len(self.nodes),
            "cut_points": list(self.declaration.cut_points),
        }


class _Builder:
    def __init__(self, declaration: Declaration) -> None:
        self.d = declaration
        self.nodes: dict[int, StateNode] = {}
        self.keys: dict[tuple[tuple[Vector, ...], Vector], int] = {}
        self.prefix_groups: dict[tuple[Vector, ...], list[int]] = {}
        for sid, sequence in enumerate(declaration.sequences):
            for t in range(declaration.horizon + 1):
                prefix = sequence.updates[:t]
                self.prefix_groups.setdefault(prefix, []).append(sid)
        self._next_id = 0
        self.failure_reason: str | None = None

    def state_id(self, t: int, prefix: tuple[Vector, ...], error: Vector) -> int:
        key = (prefix, error)
        existing = self.keys.get(key)
        if existing is not None:
            return existing
        state_id = self._next_id
        self._next_id += 1
        # Placeholder; solve fills the immutable decision map/value.
        node = StateNode(state_id, t, prefix, error, Fraction(0), {})
        self.nodes[state_id] = node
        self.keys[key] = state_id
        return state_id

    def solve(self, t: int, prefix: tuple[Vector, ...], error: Vector) -> Fraction | None:
        state_id = self.state_id(t, prefix, error)
        existing = self.nodes[state_id]
        if existing.decisions or t == self.d.horizon:
            return existing.value

        group = self.prefix_groups[prefix]
        round_index = t
        possible_updates = sorted(
            {self.d.sequences[sid].updates[round_index] for sid in group},
            key=vector_key,
        )

        worst = Fraction(0)
        decisions: dict[Vector, Choice] = {}
        weight = self.d.round_weight(round_index)

        for update in possible_updates:
            candidates: list[Choice] = []
            for code in self.d.codewords[round_index]:
                next_error = vector_add(
                    vector_add(error, code.vector), update, -1
                )  # E + c - u
                loss2 = metric_distance2(self.d.metric, next_error)
                if loss2 > self.d.bounds2[round_index]:
                    continue
                next_prefix = prefix + (update,)
                next_id = self.state_id(round_index + 1, next_prefix, next_error)
                future_value = self.solve(round_index + 1, next_prefix, next_error)
                if future_value is None:
                    # This code leads to a state from which some declared
                    # continuation cannot be guaranteed.
                    continue
                immediate = weight * loss2
                candidates.append(
                    Choice(
                        codeword=code,
                        next_state_id=next_id,
                        round_loss2=loss2,
                        future_worst_cost=future_value,
                        total_worst_cost=immediate + future_value,
                    )
                )

            if not candidates:
                self.failure_reason = (
                    f"no online continuation satisfies the bound at round {round_index + 1} "
                    f"for observed update {vector_key(update)} at prefix length {t}"
                )
                return None

            best = min(
                candidates,
                key=lambda choice: (
                    choice.total_worst_cost,
                    choice.codeword.sort_key(),
                ),
            )
            decisions[update] = best
            if best.total_worst_cost > worst:
                worst = best.total_worst_cost

        solved = StateNode(state_id, t, prefix, error, worst, decisions)
        self.nodes[state_id] = solved
        return worst


def install_policy(declaration: Declaration) -> InstalledPolicy:
    """Synthesize and install the exact robust policy.

    Raises :class:`PolicyInfeasible` before any round is sent when the public
    declaration does not admit a causal online strategy.
    """
    if not isinstance(declaration, Declaration):
        raise TypeError("install_policy expects a Declaration")
    needed_recursion = max(1000, declaration.horizon * 4 + 100)
    if sys.getrecursionlimit() < needed_recursion:
        sys.setrecursionlimit(needed_recursion)

    builder = _Builder(declaration)
    root_id = builder.state_id(0, (), declaration.initial_error)
    worst = builder.solve(0, (), declaration.initial_error)
    if worst is None:
        raise PolicyInfeasible(builder.failure_reason or "declaration is not online-feasible")

    policy_digest = sha256_hex(
        {
            "declaration": declaration.fingerprint(),
            "policy_kind": "exact-finite-scenario-causal-minimax-v1",
            "root_state": root_id,
            "worst_cost": str(worst),
        }
    )
    return InstalledPolicy(
        declaration=declaration,
        nodes=builder.nodes,
        root_id=root_id,
        worst_cost2=worst,
        policy_digest=policy_digest,
    )
