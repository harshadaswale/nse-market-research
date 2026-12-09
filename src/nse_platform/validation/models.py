"""Validation result models for three-severity quality checks."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar

from nse_platform.common.types import DatasetType, ValidationSeverity

T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class ValidationIssue:
    """Single validation diagnostic recorded in ``validation_events``."""

    dataset_type: DatasetType
    severity: ValidationSeverity
    rule_code: str
    entity_key: str
    message: str
    observed_values: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class QuarantinedItem:
    """Critical-failure record preserved verbatim for inspection in ``quarantined_records``."""

    dataset_type: DatasetType
    entity_key: str
    rule_codes: tuple[str, ...]
    raw_payload: dict[str, Any]


@dataclass(frozen=True, slots=True)
class ValidatedRecord(Generic[T]):
    """Accepted record annotated with its warning flag (never silently mutated)."""

    record: T
    has_warnings: bool


@dataclass(frozen=True, slots=True)
class ValidationReport(Generic[T]):
    """Outcome of validating a batch of canonical records."""

    dataset_type: DatasetType
    accepted: tuple[ValidatedRecord[T], ...]
    quarantined: tuple[QuarantinedItem, ...]
    issues: tuple[ValidationIssue, ...]

    @property
    def warning_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == ValidationSeverity.WARNING)

    @property
    def critical_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == ValidationSeverity.CRITICAL)
