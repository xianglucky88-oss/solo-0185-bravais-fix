"""Robust online lattice handoff policy and verifiable receipt protocol.

Public entry points:

* :class:`Declaration`, :class:`UpdateSequence`, :class:`Codeword`
* :func:`install_policy` and :class:`InstalledPolicy`
* :func:`run_sequence`, :class:`PolicySession`, :class:`HandoffCoordinator`
* :class:`PublicationLog`, :class:`Receipt`, :class:`ConfirmationLedger`,
  :class:`ControlPlane`

The package is offline and uses only the Python standard library plus the
existing exact ``bravaisfix`` lattice/metric modules.
"""

from .ledger import (
    AuditReport,
    ConfirmationLedger,
    ControlPlane,
    IndependentAuditor,
    IngestResult,
    Issue,
    PublicationError,
    PublicationLog,
    Receipt,
    ReceiptError,
    SentRecord,
    audit_publication_records,
)
from .model import (
    Codeword,
    Declaration,
    RoundOutcome,
    UpdateSequence,
    as_vector,
    vector_add,
    vector_key,
)
from .runtime import (
    DeclarationEvaluation,
    HandoverError,
    HandoffConflict,
    HandoffCoordinator,
    HandoffPacket,
    PolicySession,
    SequenceRun,
    SendingStopped,
    evaluate_declaration,
    run_sequence,
)
from .solver import (
    Checkpoint,
    Choice,
    InstallationError,
    InstalledPolicy,
    PolicyInfeasible,
    StateNode,
    install_policy,
)

__all__ = [
    "AuditReport",
    "Codeword",
    "ConfirmationLedger",
    "ControlPlane",
    "Declaration",
    "DeclarationEvaluation",
    "HandoverError",
    "HandoffConflict",
    "HandoffCoordinator",
    "HandoffPacket",
    "IndependentAuditor",
    "IngestResult",
    "InstallationError",
    "InstalledPolicy",
    "Issue",
    "PolicyInfeasible",
    "PolicySession",
    "PublicationError",
    "PublicationLog",
    "Receipt",
    "ReceiptError",
    "RoundOutcome",
    "SentRecord",
    "SequenceRun",
    "SendingStopped",
    "StateNode",
    "UpdateSequence",
    "audit_publication_records",
    "as_vector",
    "evaluate_declaration",
    "install_policy",
    "run_sequence",
    "vector_add",
    "vector_key",
]
