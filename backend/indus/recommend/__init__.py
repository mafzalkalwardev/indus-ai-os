"""Hardware- and benchmark-aware model recommendation (isolated from ManagedEngine)."""

from indus.recommend.catalog import ModelCandidate
from indus.recommend.engine import Recommendation, TaskProfile, recommend_models

__all__ = ["ModelCandidate", "Recommendation", "TaskProfile", "recommend_models"]
