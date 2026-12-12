"""Pre-activation acceptance of independent inference devices.

Every device is exercised on the same known inputs and independently reports
its quantized codeword, rational score and class plus the calibration version
it loaded.  The acceptance party holds the original inputs, the published order
and the expected calibration.  A device is activatable only when the full batch
is present, the version matches, and every physical codeword (including the
concrete winner among equidistant points), score and class are correct.

Acceptance never mutates the already computed calibration result.
"""
from dataclasses import dataclass
from enum import Enum
from fractions import Fraction

from .cells import normalize_codeword
from .versioning import canonical_digest


class AcceptanceStatus(str, Enum):
    OK = 'ok'
    INCOMPLETE = 'incomplete'          # sample identities not all present
    WRONG_VERSION = 'wrong_version'    # loaded calibration version differs
    MISMATCH = 'mismatch'              # first mismatching sample
    NOT_ACTIVATABLE = 'not_activatable'


@dataclass(frozen=True)
class SampleResult:
    sample_id: object
    codeword: tuple
    score: Fraction
    label: int


@dataclass(frozen=True)
class DeviceReport:
    device_id: object
    calibration_version: str
    samples: tuple

    def by_id(self):
        return {sample.sample_id: sample for sample in self.samples}


@dataclass(frozen=True)
class AcceptanceReport:
    device_id: object
    status: AcceptanceStatus
    expected_version: str
    reported_version: str
    first_mismatch: object | None
    detail: str
    checked: int

    @property
    def activatable(self):
        return self.status is AcceptanceStatus.OK


def _expected(sample_inputs, quantizer):
    expected = {}
    for sample_id, point in sample_inputs:
        quantization = quantizer.quantize(point)
        expected[sample_id] = SampleResult(
            sample_id=sample_id,
            codeword=normalize_codeword(quantization.codeword),
            score=Fraction(quantization.score),
            label=quantization.label,
        )
    return expected


def accept_device(report, sample_inputs, quantizer, expected_version=None):
    """Validate one device report against independently computed expectations."""
    sample_inputs = tuple(sample_inputs)
    expected_ids = tuple(sample_id for sample_id, _ in sample_inputs)
    if expected_version is None:
        expected_version = canonical_digest(
            quantizer.cells, quantizer.order, quantizer.model)

    # 1. Completeness: every sample identity must be present exactly once.
    reported = report.by_id()
    if len(report.samples) != len(set(reported)) or \
            set(reported) != set(expected_ids):
        missing = sorted(set(expected_ids) - set(reported), key=str)
        extra = sorted(set(reported) - set(expected_ids), key=str)
        return AcceptanceReport(
            report.device_id, AcceptanceStatus.INCOMPLETE,
            expected_version, report.calibration_version, None,
            f'missing={missing} extra={extra}', 0)

    # 2. Version: the loaded calibration must be the published one.
    if report.calibration_version != expected_version:
        return AcceptanceReport(
            report.device_id, AcceptanceStatus.WRONG_VERSION,
            expected_version, report.calibration_version, None,
            'device loaded a different calibration version', 0)

    # 3. Sample-by-sample exact check in the published input order.
    expected = _expected(sample_inputs, quantizer)
    checked = 0
    for sample_id in expected_ids:
        actual = reported[sample_id]
        wanted = expected[sample_id]
        checked += 1
        mismatch_field = _first_field_mismatch(actual, wanted)
        if mismatch_field is not None:
            return AcceptanceReport(
                report.device_id, AcceptanceStatus.MISMATCH,
                expected_version, report.calibration_version, sample_id,
                f'field {mismatch_field}: reported={_render(actual)} '
                f'expected={_render(wanted)}', checked)

    return AcceptanceReport(
        report.device_id, AcceptanceStatus.OK, expected_version,
        report.calibration_version, None,
        'all samples match exactly', checked)


def _first_field_mismatch(actual, wanted):
    # The physical codeword is checked first, so tied codewords with equal
    # score and class still fail when the concrete winner differs.
    if normalize_codeword(actual.codeword) != normalize_codeword(wanted.codeword):
        return 'codeword'
    if Fraction(actual.score) != Fraction(wanted.score):
        return 'score'
    if int(actual.label) != int(wanted.label):
        return 'label'
    return None


def _render(sample):
    return (f'SampleResult(id={sample.sample_id}, codeword={sample.codeword}, '
            f'score={Fraction(sample.score)}, label={sample.label})')
