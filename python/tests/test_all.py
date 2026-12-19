import pytest
import reactor


def test_sum_as_string():
    assert reactor.sum_as_string(1, 1) == "2"
