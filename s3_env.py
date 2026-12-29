"""Resolve the S3 bucket name from environment variables.

The canonical name is AWS_STORAGE_BUCKET_NAME, matching the Natiq Quran API.
AWS_S3_BUCKET remains a fallback so existing deployments keep working during
a rolling update.
"""

from __future__ import annotations

import os
from collections.abc import Mapping

S3_BUCKET_ENV = "AWS_STORAGE_BUCKET_NAME"
S3_BUCKET_ENV_FALLBACK = "AWS_S3_BUCKET"


def resolve_s3_bucket_name(environ: Mapping[str, str] | None = None) -> str:
    """Return the S3 bucket name from the environment.

    Prefers AWS_STORAGE_BUCKET_NAME. Falls back to AWS_S3_BUCKET when the
    canonical variable is unset or empty.
    """
    env = os.environ if environ is None else environ
    for name in (S3_BUCKET_ENV, S3_BUCKET_ENV_FALLBACK):
        value = env.get(name)
        if value is None:
            continue
        bucket = value.strip()
        if bucket:
            return bucket
    raise KeyError(
        f"{S3_BUCKET_ENV} is required for RabbitMQ mode "
        f"({S3_BUCKET_ENV_FALLBACK} is accepted as a fallback)"
    )
