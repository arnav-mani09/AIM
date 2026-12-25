"""Run worker-route regressions without retaining application configuration."""

from tests.isolated_suite import isolated_cases


def load_tests(loader, tests, pattern):
    return isolated_cases('tests._isolated_coach_worker_composed')
