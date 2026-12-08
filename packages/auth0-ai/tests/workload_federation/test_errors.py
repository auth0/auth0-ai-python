"""Tests for the WorkloadFederationError codes."""
import copy
import pickle
from typing import get_args

import pytest

from auth0_ai.workload_federation import WorkloadFederationError
from auth0_ai.workload_federation.errors import ErrorCode


def test_error_code_type_lists_every_code_constant():
    constants = {
        value for name, value in vars(WorkloadFederationError).items()
        if name.isupper() and isinstance(value, str)
    }

    assert set(get_args(ErrorCode)) == constants


@pytest.mark.parametrize("duplicate", [
    lambda err: pickle.loads(pickle.dumps(err)),  # noqa: S301
    copy.copy,
    copy.deepcopy,
])
def test_error_survives_pickling_and_copying(duplicate):
    cause = ValueError("boom")
    original = WorkloadFederationError(WorkloadFederationError.NETWORK, "it failed", cause)

    result = duplicate(original)

    assert type(result) is WorkloadFederationError
    assert (result.code, str(result)) == ("NETWORK", "it failed")
    assert isinstance(result.cause, ValueError) and str(result.cause) == "boom"
    assert result.__cause__ is result.cause
