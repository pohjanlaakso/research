"""pytest configuration shared by all tests.

Hypothesis runs derandomized (examples derived from each test's source), so CI and a
local run draw the same examples and a failure reproduces exactly (docs/testing.md).
"""
from hypothesis import settings

settings.register_profile("repo", derandomize=True, deadline=None, print_blob=True)
settings.load_profile("repo")
