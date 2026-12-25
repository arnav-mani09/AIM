"""Run chat regressions in fresh processes, without collection-time app imports."""

from tests.isolated_suite import isolated_cases


def load_tests(loader, tests, pattern):
    return isolated_cases('tests._isolated_chat')
