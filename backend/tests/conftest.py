"""Shared test fixtures for the MCE test suite."""

from __future__ import annotations

import pytest

from mce.generate import (
    AGGRESSIVE_CUT,
    INCONSISTENT,
    LEAN_BULK,
    MAINTENANCE,
    QUICK_CHECK,
    STEADY_CUT,
    GeneratorConfig,
    generate_synthetic_data,
)


@pytest.fixture()
def quick_check_data() -> list[dict]:
    return generate_synthetic_data(QUICK_CHECK)


@pytest.fixture()
def steady_cut_data() -> list[dict]:
    return generate_synthetic_data(STEADY_CUT)


@pytest.fixture()
def lean_bulk_data() -> list[dict]:
    return generate_synthetic_data(LEAN_BULK)


@pytest.fixture()
def maintenance_data() -> list[dict]:
    return generate_synthetic_data(MAINTENANCE)


@pytest.fixture()
def inconsistent_data() -> list[dict]:
    return generate_synthetic_data(INCONSISTENT)


@pytest.fixture()
def aggressive_cut_data() -> list[dict]:
    return generate_synthetic_data(AGGRESSIVE_CUT)
