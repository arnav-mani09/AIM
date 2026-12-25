"""Discover segment request regressions without loading application settings."""

from tests.isolated_suite import isolated_cases


def load_tests(loader, tests, pattern):
    return isolated_cases("tests._isolated_film_segment_requests")
