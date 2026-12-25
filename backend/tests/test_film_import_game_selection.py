"""Discover import selection tests without importing application configuration."""

from tests.isolated_suite import isolated_cases


def load_tests(loader, tests, pattern):
    return isolated_cases('tests._isolated_film_import_game_selection')
