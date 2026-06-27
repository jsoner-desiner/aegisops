"""Diagnosis engine for AegisOps."""

from aegisops.diagnosis.engine import DiagnosisEngine
from aegisops.diagnosis.prompts import DIAGNOSIS_PROMPT, DECISION_PROMPT

__all__ = ["DiagnosisEngine", "DIAGNOSIS_PROMPT", "DECISION_PROMPT"]
