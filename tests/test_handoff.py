"""Exact behavior tests for the handoff policy and receipt protocol."""

from fractions import Fraction as F
from dataclasses import replace
import unittest

from bravaisfix import Basis, Metric
from bravaisfix.handoff import (
    Codeword,
    ConfirmationLedger,
    ControlPlane,
    Declaration,
    HandoffConflict,
    PublicationLog,
    Receipt,
    PolicyInfeasible,
    PolicySession,
    SendingStopped,
    UpdateSequence,
    audit_publication_records,
    evaluate_declaration,
    install_policy,
    run_sequence,
)


def code(basis, coefficient, code_id=None):
    return Codeword.from_coefficients(basis, (coefficient,), code_id=code_id or f"c{coefficient}")


def optimal_declaration(metric=None):
    basis = Basis(((1,),))
    seq_a = UpdateSequence("A", ((F(0),), (F(10),)))
    seq_b = UpdateSequence("B", ((F(0),), (F(-2),)))
    code_sets = (
        (code(basis, 0), code(basis, 1), code(basis, 2), code(basis, 3), code(basis, 4)),
        (code(basis, 0),),
    )
    return Declaration(
        basis=basis,
        metric=metric or Metric((1,)),
        initial_reconstruction=(F(0),),
        initial_reference=(F(0),),
        sequences=(seq_a, seq_b),
        codewords=code_sets,
        bounds2=(F(16), F(36)),
        cut_points=(1,),
        declaration_id="optimal-hedge",
    )


def impossible_online_declaration():
    basis = Basis(((1,),))
    seq_a = UpdateSequence("A", ((F(0),), (F(10),)))
    seq_b = UpdateSequence("B", ((F(0),), (F(-10),)))
    return Declaration(
        basis=basis,
        metric=Metric((1,)),
        initial_reconstruction=(F(0),),
        initial_reference=(F(0),),
        sequences=(seq_a, seq_b),
        codewords=((code(basis, -10), code(basis, 10)), (code(basis, 0),)),
        bounds2=(F(100), F(0)),
        cut_points=(1,),
        declaration_id="offline-but-not-online",
    )


def offline_feasible_paths(declaration):
    """Independent Cartesian check that every sequence has some full path."""
    paths = {}
    for sequence in declaration.sequences:
        found = []
        choices = [list(options) for options in declaration.codewords]

        def search(t, reconstruction, reference, path):
            if t == declaration.horizon:
                found.append(tuple(path))
                return
            update = sequence.updates[t]
            for word in choices[t]:
                r2 = tuple(a + b for a, b in zip(reconstruction, word.vector))
                y2 = tuple(a + b for a, b in zip(reference, update))
                e2 = tuple(a - b for a, b in zip(r2, y2))
                loss = declaration.metric.dot(e2, e2)
                if loss <= declaration.bounds2[t]:
                    search(t + 1, r2, y2, path + [word])

        search(0, declaration.initial_reconstruction, declaration.initial_reference, [])
        paths[sequence.sequence_id] = found
    return paths


class PolicySynthesisTests(unittest.TestCase):
    def test_exact_minimax_hedge_and_cut_invariance(self):
        declaration = optimal_declaration()
        policy = install_policy(declaration)
        self.assertEqual(policy.worst_cost2, F(52))

        expected = {
            "A": ((F(4),), (F(0),)),
            "B": ((F(4),), (F(0),)),
        }
        losses = {}
        for sequence in declaration.sequences:
            plain = run_sequence(policy, sequence)
            handed = run_sequence(policy, sequence, handoff_schedule=(1,))

            self.assertTrue(plain.all_within_bounds)
            self.assertTrue(handed.all_within_bounds)
            self.assertEqual(plain.code_stream, expected[sequence.sequence_id])
            self.assertEqual(handed.code_stream, expected[sequence.sequence_id])
            self.assertEqual(plain.code_stream, handed.code_stream)
            self.assertEqual(len(handed.packets), 1)
            packet = handed.packets[0]
            self.assertEqual((packet.after_round, packet.next_round), (1, 2))
            self.assertEqual(packet.error, (F(4),))
            self.assertFalse(handed.coordinator.stopped)

            losses[sequence.sequence_id] = plain.total_loss2
            self.assertEqual(plain.total_loss2, F(52))
            self.assertEqual(handed.total_loss2, plain.total_loss2)

        self.assertEqual(max(losses.values()), F(52))
        evaluation = evaluate_declaration(policy, handoff_schedule=(1,))
        self.assertTrue(evaluation.all_feasible)
        self.assertEqual(evaluation.worst_total_loss2, policy.worst_cost2)
        manifest = policy.manifest()
        self.assertEqual(manifest["worst_total_squared_loss"], "52")
        self.assertGreater(manifest["state_count"], 2)

    def test_metric_changes_cost_scale_but_not_policy(self):
        declaration = optimal_declaration(Metric((3,)))
        # The published bounds are squared metric distances, so scale them too.
        object.__setattr__(declaration, "bounds2", (F(48), F(108)))
        policy = install_policy(declaration)
        self.assertEqual(policy.worst_cost2, F(156))  # 3 * 52
        run = run_sequence(policy, declaration.sequences[0])
        self.assertEqual(run.code_stream, ((F(4),), (F(0),)))
        self.assertEqual(run.outcomes[0].deviation2, F(48))
        self.assertEqual(run.outcomes[1].deviation2, F(108))
        self.assertEqual(run.total_loss2, F(156))

    def test_offline_feasible_but_online_impossible_is_rejected_first(self):
        declaration = impossible_online_declaration()
        paths = offline_feasible_paths(declaration)
        self.assertTrue(all(paths.values()))
        self.assertEqual(len(paths["A"][0]), 2)
        with self.assertRaises(PolicyInfeasible):
            install_policy(declaration)

    def test_deterministic_tie_break_and_policy_digest(self):
        d1 = optimal_declaration()
        d2 = optimal_declaration()
        p1 = install_policy(d1)
        p2 = install_policy(d2)
        self.assertEqual(p1.policy_digest, p2.policy_digest)
        self.assertEqual(p1.decision_table_digest(), p2.decision_table_digest())
        a = run_sequence(p1, d1.sequences[0])
        b = run_sequence(p2, d2.sequences[0])
        self.assertEqual(a.code_stream, b.code_stream)

    def test_three_round_all_declared_cut_schedules_match(self):
        from bravaisfix.handoff.factory import three_round_demo_declaration

        declaration = three_round_demo_declaration()
        policy = install_policy(declaration)
        self.assertEqual(policy.worst_cost2, F(88))
        schedules = ((), (1,), (2,), (1, 2))
        for sequence in declaration.sequences:
            streams = []
            for schedule in schedules:
                run = run_sequence(policy, sequence, handoff_schedule=schedule)
                self.assertTrue(run.all_within_bounds)
                self.assertEqual(len(run.outcomes), 3)
                streams.append(run.code_stream)
            self.assertTrue(all(stream == streams[0] for stream in streams))
            self.assertEqual(streams[0], ((F(4),), (F(0),), (F(0),)))

    def test_lattice_adapter_preserves_original_basis_and_metric(self):
        from bravaisfix import Problem
        from bravaisfix.handoff.factory import codewords_within, nearest_codeword

        basis = Basis(((7, 1, 0), (42, 7, 0)))
        problem = Problem(basis, (F(11, 2), F(3, 2), 2), Metric((1, 2, 3)))
        nearest = nearest_codeword(problem)
        self.assertEqual(nearest.coefficients, (-5, 1))
        self.assertEqual(nearest.vector, (F(7), F(2), F(0)))
        words, report = codewords_within(problem, 150, limit=3)
        self.assertTrue(report.certificate.complete)
        self.assertEqual(len(words), 3)
        self.assertEqual(words[0].coefficients, (-5, 1))


class ProtocolTests(unittest.TestCase):
    def test_publication_chain_and_out_of_order_confirmations(self):
        declaration = optimal_declaration()
        policy = install_policy(declaration)
        plane = ControlPlane(declaration, policy)
        session = PolicySession(policy, publisher=plane.publication)
        seq = declaration.sequences[0]  # A: updates 0, 10
        o1, r1rec = session.send_update(seq.updates[0])
        o2, r2rec = session.send_update(seq.updates[1])
        self.assertEqual((o1.codeword.vector, o2.codeword.vector), ((F(4),), (F(0),)))

        chain_ok, errors = plane.publication.verify_chain()
        self.assertTrue(chain_ok, errors)
        self.assertEqual([r.round for r in plane.publication.records()], [1, 2])

        audit = audit_publication_records(plane.publication.records(), declaration)
        self.assertTrue(audit.valid, audit.errors)
        tampered_first = replace(r1rec, code=(F(99),))
        tampered_audit = audit_publication_records(
            (tampered_first, plane.publication.get(2)), declaration
        )
        self.assertFalse(tampered_audit.valid)
        self.assertTrue(any("hash" in e or "lattice" in e for e in tampered_audit.errors))

        ledger = plane.confirmations
        receipt2 = Receipt("r2", 2, (F(0),), (F(4),))
        result2 = ledger.ingest(receipt2)
        self.assertFalse(result2.duplicate)
        self.assertEqual(ledger.confirmed_prefix, 0)
        issue = ledger.earliest_issue()
        self.assertEqual((issue.round, issue.kind), (1, "missing"))
        self.assertEqual(ledger.round_status(2), "pending")

        duplicate = ledger.ingest(Receipt("r2", 2, (F(0),), (F(4),)))
        self.assertTrue(duplicate.duplicate)
        self.assertEqual(len(ledger._receipts), 1)

        receipt1 = Receipt("r1", 1, (F(4),), (F(4),))
        result1 = ledger.ingest(receipt1)
        self.assertEqual(ledger.confirmed_prefix, 2)
        self.assertIsNone(ledger.earliest_issue())
        self.assertEqual(ledger.confirmed_rounds(), (1, 2))
        self.assertEqual(ledger.round_status(1), "confirmed")
        self.assertEqual(ledger.round_status(2), "confirmed")

        replay = ledger.ingest(Receipt("r1", 1, (F(4),), (F(4),)))
        self.assertTrue(replay.duplicate)
        self.assertEqual(ledger.confirmed_prefix, 2)

    def test_code_mismatch_rejects_even_when_sender_error_is_compliant(self):
        declaration = optimal_declaration()
        policy = install_policy(declaration)
        plane = ControlPlane(declaration, policy)
        session = PolicySession(policy, publisher=plane.publication)
        seq = declaration.sequences[0]
        session.send_update(seq.updates[0])
        session.send_update(seq.updates[1])
        self.assertTrue(all(o.feasible for o in session.outcomes))

        ledger = plane.confirmations
        ledger.ingest(Receipt("r1", 1, (F(4),), (F(4),)))
        # The receiver actually got code 5 at round 2 and correctly summed it.
        bad_code_receipt = Receipt("bad-code", 2, (F(5),), (F(9),))
        result = ledger.ingest(bad_code_receipt)
        self.assertEqual(ledger.confirmed_prefix, 1)
        issue = ledger.earliest_issue()
        self.assertEqual((issue.round, issue.kind), (2, "rejected"))
        self.assertIn("received_code_differs_from_published_code", issue.reasons)
        evaluation = ledger.evaluation(2)
        self.assertTrue(evaluation.rejected)
        self.assertEqual(evaluation.expected_code, (F(0),))
        self.assertEqual(result.evaluation.reasons, evaluation.reasons)

    def test_cumulative_report_mismatch_is_rejected_from_physical_stream(self):
        declaration = optimal_declaration()
        policy = install_policy(declaration)
        log = PublicationLog(declaration, policy)
        session = PolicySession(policy, publisher=log)
        seq = declaration.sequences[1]  # B: updates 0, -2
        session.send_update(seq.updates[0])
        session.send_update(seq.updates[1])

        ledger = ConfirmationLedger(log)
        ledger.ingest(Receipt("r1", 1, (F(4),), (F(4),)))
        bad_report = Receipt("bad-report", 2, (F(0),), (F(5),))
        ledger.ingest(bad_report)
        issue = ledger.earliest_issue()
        self.assertEqual(issue.round, 2)
        self.assertIn(
            "reported_reconstruction_differs_from_received_code_stream", issue.reasons
        )
        self.assertEqual(ledger.confirmed_prefix, 1)
        expected = ConfirmationLedger.reconstruction_from_code_stream(
            (F(0),), [(F(4),), (F(0),)]
        )
        self.assertEqual(expected, (F(4),))

    def test_handoff_conflict_stops_sending_and_late_progress_is_monotone(self):
        declaration = optimal_declaration()
        policy = install_policy(declaration)
        from bravaisfix.handoff import HandoffCoordinator

        coordinator = HandoffCoordinator(declaration)
        old = PolicySession(policy, duty_id="duty-0", coordinator=coordinator)
        seq = declaration.sequences[0]
        old.send_update(seq.updates[0])
        packet = old.handoff(1, "relief-1")

        relief = PolicySession.resume(policy, packet, duty_id="relief-1")
        relief.coordinator = coordinator

        # The old duty is no longer active; its late send is a handoff conflict.
        with self.assertRaises(HandoffConflict):
            old.send_update(seq.updates[1])
        self.assertTrue(coordinator.stopped)
        with self.assertRaises(SendingStopped):
            relief.send_update(seq.updates[1])

        # Late old progress cannot move the monotone completed round backward.
        coordinator.completed_round = 2
        coordinator.note_completed(1)
        self.assertEqual(coordinator.completed_round, 2)

    def test_duplicate_handoff_cut_is_conflict(self):
        declaration = optimal_declaration()
        policy = install_policy(declaration)
        from bravaisfix.handoff import HandoffCoordinator

        coordinator = HandoffCoordinator(declaration)
        session = PolicySession(policy, coordinator=coordinator)
        session.send_update(declaration.sequences[0].updates[0])
        session.handoff(1, "relief-1")
        with self.assertRaises(HandoffConflict):
            session.handoff(1, "relief-2")
        self.assertTrue(coordinator.stopped)


if __name__ == "__main__":
    unittest.main(verbosity=2)
