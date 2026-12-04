"""Tests for the WorkloadFederationError codes."""
from typing import get_args

from auth0_ai.workload_federation import WorkloadFederationError
from auth0_ai.workload_federation.errors import ErrorCode


def test_error_code_type_lists_every_code_constant():
    constants = {
        value for name, value in vars(WorkloadFederationError).items()
        if name.isupper() and isinstance(value, str)
    }

    assert set(get_args(ErrorCode)) == constants
