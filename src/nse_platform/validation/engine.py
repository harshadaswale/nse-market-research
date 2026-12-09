"""Batch validation engine routing records to accepted vs. quarantined buckets."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import date
from typing import Any, Protocol, TypeVar

from nse_platform.common.time_utils import ist_today
from nse_platform.common.types import DatasetType, ValidationSeverity
from nse_platform.validation.models import (
    QuarantinedItem,
    ValidatedRecord,
    ValidationIssue,
    ValidationReport,
)


class _HasNaturalKeyAndRaw(Protocol):
    @property
    def natural_key(self) -> tuple[Any, ...]: ...

    raw_payload: dict[str, Any]


T = TypeVar("T", bound=_HasNaturalKeyAndRaw)


def validate_batch(
    records: Sequence[T],
    *,
    dataset_type: DatasetType,
    record_validator: Callable[[T], list[ValidationIssue]],
    expected_min_rows: int | None = None,
    stale_after_days: int | None = None,
    observed_date: date | None = None,
    reference_ist_date: date | None = None,
) -> ValidationReport[T]:
    """Run batch-level and record-level validation without mutating any record.

    - Exact duplicate natural keys with identical raw payloads are deduplicated
      with an ``INFO_EXACT_DUPLICATE_IN_BATCH`` event.
    - Conflicting duplicate natural keys in the same batch are quarantined with
      ``CRIT_IN_BATCH_CONFLICT``.
    - Records with any ``CRITICAL`` issue are quarantined verbatim.
    - Records with only ``WARNING`` issues are accepted with ``has_warnings=True``.
    """
    ref_date = reference_ist_date or ist_today()
    all_issues: list[ValidationIssue] = []
    accepted: list[ValidatedRecord[T]] = []
    quarantined: list[QuarantinedItem] = []

    # Batch-level completeness check
    if expected_min_rows is not None and len(records) < expected_min_rows:
        all_issues.append(
            ValidationIssue(
                dataset_type=dataset_type,
                severity=ValidationSeverity.WARNING,
                rule_code="WARN_LOW_COMPLETENESS",
                entity_key="BATCH",
                message=(
                    f"Batch row count {len(records)} is below expected minimum {expected_min_rows}."
                ),
                observed_values={"row_count": len(records), "expected_min": expected_min_rows},
            )
        )

    # Batch-level freshness check
    if stale_after_days is not None and observed_date is not None:
        lag_days = (ref_date - observed_date).days
        if lag_days > stale_after_days:
            all_issues.append(
                ValidationIssue(
                    dataset_type=dataset_type,
                    severity=ValidationSeverity.WARNING,
                    rule_code="WARN_STALE_SOURCE",
                    entity_key="BATCH",
                    message=(
                        f"Observed date {observed_date} lags IST date {ref_date} by {lag_days} days."
                    ),
                    observed_values={"observed_date": observed_date.isoformat(), "lag_days": lag_days},
                )
            )

    # Detect in-batch duplicates (exact vs. conflicting)
    seen_by_key: dict[tuple[Any, ...], T] = {}
    conflicting_keys: set[tuple[Any, ...]] = set()
    unique_records: list[T] = []

    for rec in records:
        key = rec.natural_key
        if key not in seen_by_key:
            seen_by_key[key] = rec
            unique_records.append(rec)
        elif seen_by_key[key].raw_payload == rec.raw_payload:
            all_issues.append(
                ValidationIssue(
                    dataset_type=dataset_type,
                    severity=ValidationSeverity.INFO,
                    rule_code="INFO_EXACT_DUPLICATE_IN_BATCH",
                    entity_key=str(key),
                    message="Exact duplicate record in same batch skipped idempotently.",
                )
            )
        else:
            conflicting_keys.add(key)

    for rec in unique_records:
        key = rec.natural_key
        entity_key = ":".join(str(part) for part in key)

        if key in conflicting_keys:
            issue = ValidationIssue(
                dataset_type=dataset_type,
                severity=ValidationSeverity.CRITICAL,
                rule_code="CRIT_IN_BATCH_CONFLICT",
                entity_key=entity_key,
                message="Conflicting duplicate records for the same natural key in one batch.",
            )
            all_issues.append(issue)
            quarantined.append(
                QuarantinedItem(
                    dataset_type=dataset_type,
                    entity_key=entity_key,
                    rule_codes=("CRIT_IN_BATCH_CONFLICT",),
                    raw_payload=dict(rec.raw_payload),
                )
            )
            continue

        rec_issues = record_validator(rec)
        all_issues.extend(rec_issues)

        critical_codes = tuple(
            i.rule_code for i in rec_issues if i.severity == ValidationSeverity.CRITICAL
        )
        if critical_codes:
            quarantined.append(
                QuarantinedItem(
                    dataset_type=dataset_type,
                    entity_key=entity_key,
                    rule_codes=critical_codes,
                    raw_payload=dict(rec.raw_payload),
                )
            )
        else:
            has_warnings = any(i.severity == ValidationSeverity.WARNING for i in rec_issues)
            accepted.append(ValidatedRecord(record=rec, has_warnings=has_warnings))

    all_issues.append(
        ValidationIssue(
            dataset_type=dataset_type,
            severity=ValidationSeverity.INFO,
            rule_code="INFO_BATCH_SUMMARY",
            entity_key="BATCH",
            message=(
                f"Validated {len(records)} rows: {len(accepted)} accepted, "
                f"{len(quarantined)} quarantined."
            ),
            observed_values={
                "input_rows": len(records),
                "accepted_rows": len(accepted),
                "quarantined_rows": len(quarantined),
            },
        )
    )

    return ValidationReport(
        dataset_type=dataset_type,
        accepted=tuple(accepted),
        quarantined=tuple(quarantined),
        issues=tuple(all_issues),
    )
