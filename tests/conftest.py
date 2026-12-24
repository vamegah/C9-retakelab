"""Suite-wide test configuration. Every test runs offline against local files."""

from hypothesis import settings

settings.register_profile(
    "retakelab", deadline=None, derandomize=True, max_examples=100, database=None
)
settings.load_profile("retakelab")
