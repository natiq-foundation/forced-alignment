"""Tests for S3 bucket environment variable resolution."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from s3_env import (  # noqa: E402
    S3_BUCKET_ENV,
    S3_BUCKET_ENV_FALLBACK,
    resolve_s3_bucket_name,
)


class ResolveS3BucketNameTest(unittest.TestCase):
    def test_prefers_canonical_aws_storage_bucket_name(self):
        environ = {
            S3_BUCKET_ENV: "nq-bucket",
            S3_BUCKET_ENV_FALLBACK: "legacy-bucket",
        }
        self.assertEqual(resolve_s3_bucket_name(environ), "nq-bucket")

    def test_falls_back_to_aws_s3_bucket_when_canonical_unset(self):
        environ = {S3_BUCKET_ENV_FALLBACK: "legacy-bucket"}
        self.assertEqual(resolve_s3_bucket_name(environ), "legacy-bucket")

    def test_falls_back_when_canonical_is_empty(self):
        environ = {
            S3_BUCKET_ENV: "  ",
            S3_BUCKET_ENV_FALLBACK: "legacy-bucket",
        }
        self.assertEqual(resolve_s3_bucket_name(environ), "legacy-bucket")

    def test_strips_whitespace_from_canonical_value(self):
        environ = {S3_BUCKET_ENV: "  nq-bucket  "}
        self.assertEqual(resolve_s3_bucket_name(environ), "nq-bucket")

    def test_raises_when_neither_variable_is_set(self):
        with self.assertRaises(KeyError) as ctx:
            resolve_s3_bucket_name({})
        self.assertIn(S3_BUCKET_ENV, str(ctx.exception))
        self.assertIn(S3_BUCKET_ENV_FALLBACK, str(ctx.exception))

    def test_reads_process_environment_by_default(self):
        with patch.dict("os.environ", {}, clear=False):
            os.environ.pop(S3_BUCKET_ENV, None)
            os.environ.pop(S3_BUCKET_ENV_FALLBACK, None)
            os.environ[S3_BUCKET_ENV] = "from-process-env"
            self.assertEqual(resolve_s3_bucket_name(), "from-process-env")


if __name__ == "__main__":
    unittest.main()
