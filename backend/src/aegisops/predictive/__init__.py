"""Predictive module for AegisOps.

Provides capacity trend prediction, predictive anomaly detection,
and automated daily report generation capabilities.
"""

from aegisops.predictive.capacity_predictor import CapacityPrediction, CapacityPredictor
from aegisops.predictive.anomaly_detector import PredictedAnomaly, PredictiveAnomalyDetector
from aegisops.predictive.daily_report import DailyReport, DailyReportGenerator

__all__ = [
    "CapacityPrediction",
    "CapacityPredictor",
    "PredictedAnomaly",
    "PredictiveAnomalyDetector",
    "DailyReport",
    "DailyReportGenerator",
]
