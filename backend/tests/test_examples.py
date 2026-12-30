"""The examples in the docstrings (the lines that start with >>>) must be true."""

import doctest

import pytest

from app.agent import built_in_rules, checkpoint_migration
from app.database import company_store
from app.documents import tender_details
from app.finance import cost_calculator
from app.tracing import privacy, trace_content


@pytest.mark.parametrize(
    "module",
    [built_in_rules, checkpoint_migration, company_store, tender_details, cost_calculator, privacy, trace_content],
)
def test_the_examples_are_true(module):
    result = doctest.testmod(module)
    assert result.attempted > 0 and result.failed == 0
