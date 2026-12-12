"""Shared two-dimensional lattice quantizer: calibration, adjudication, acceptance.

All geometry and arithmetic is exact rational (:mod:`fractions`).  Physical
lattice points are ambient integer tuples; every decision is made on physical
points, so equivalent bases and calibration re-sharding cannot change results.
"""
from .adjudication import NoFeasibleOrder, choose_order
from .calibration import CalibrationResult, Piece, calibrate, merge_calibrations
from .cells import QuantizerCells, build_cells
from .model import FixedModel
from .quantizer import Quantization, Quantizer
from .regions import HalfPlane, Polygon
from .supports import PointSupport, PolygonSupport, Record, SegmentSupport
from .acceptance import (
    AcceptanceReport,
    AcceptanceStatus,
    DeviceReport,
    SampleResult,
    accept_device,
)
from .versioning import canonical_digest

__all__ = [
    'AcceptanceReport', 'AcceptanceStatus', 'CalibrationResult', 'DeviceReport',
    'FixedModel', 'HalfPlane', 'NoFeasibleOrder', 'Piece', 'PointSupport',
    'Polygon', 'PolygonSupport', 'Quantization', 'Quantizer', 'QuantizerCells',
    'Record', 'SampleResult', 'SegmentSupport', 'accept_device', 'build_cells',
    'calibrate', 'canonical_digest', 'choose_order', 'merge_calibrations',
]
