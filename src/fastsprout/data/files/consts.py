"""Transfer buffer sizes and S3 link lifetimes."""

__all__ = [
    "COPY_LIMIT",
    "DEFAULT_URL_TTL",
    "FILE_PREFIX",
    "LOCK_KEY",
    "MAX_PARTS",
    "MAX_URL_TTL",
    "READ_CHUNK_SIZE",
    "S3_PART_SIZE",
]

READ_CHUNK_SIZE = 64 * 1024
S3_PART_SIZE = 5 * 1024 * 1024

DEFAULT_URL_TTL = 15 * 60
MAX_URL_TTL = 7 * 24 * 60 * 60


FILE_PREFIX = ".fastsprout-"
LOCK_KEY = FILE_PREFIX + "lock"
COPY_LIMIT = 5 * 1024**3
MAX_PARTS = 10_000
