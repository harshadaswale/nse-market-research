"""Unit tests for domain exception hierarchy and retryability metadata."""

from __future__ import annotations

import unittest

from nse_platform.common.exceptions import (
    PlatformError,
    SourceConnectionError,
    SourceError,
    SourceRateLimitError,
    SourceSchemaDriftError,
    SourceTimeoutError,
)


class TestExceptions(unittest.TestCase):
    """Verify exception inheritance and retryability flags."""

    def test_retryable_source_errors(self) -> None:
        self.assertTrue(SourceConnectionError("dropped").is_retryable)
        self.assertTrue(SourceTimeoutError("timed out").is_retryable)
        rate_err = SourceRateLimitError("429", retry_after_seconds=5.0)
        self.assertTrue(rate_err.is_retryable)
        self.assertEqual(rate_err.retry_after_seconds, 5.0)

    def test_non_retryable_schema_drift(self) -> None:
        err = SourceSchemaDriftError("missing close field")
        self.assertIsInstance(err, SourceError)
        self.assertIsInstance(err, PlatformError)
        self.assertFalse(err.is_retryable)


if __name__ == "__main__":
    unittest.main()
