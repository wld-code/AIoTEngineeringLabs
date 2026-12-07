import pandas as pd
import pytest

from aiot_motion import benchmark


def test_smallest_candidate_within_validation_budget():
    table = pd.DataFrame([
        {"architecture": "too-small", "int8_macro_f1": .80, "agreement": 1.0, "int8_bytes": 1000},
        {"architecture": "unstable", "int8_macro_f1": .95, "agreement": .95, "int8_bytes": 1500},
        {"architecture": "compact", "int8_macro_f1": .89, "agreement": 1.0, "int8_bytes": 2000},
        {"architecture": "larger", "int8_macro_f1": .90, "agreement": 1.0, "int8_bytes": 4000},
    ])
    assert benchmark.select_candidate(table).architecture == "compact"
    with pytest.raises(ValueError, match="validation agreement"):
        benchmark.select_candidate(table[table.agreement < .98])
