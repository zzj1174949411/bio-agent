from uuid import uuid4

import pytest
from pydantic import ValidationError

from bioagent.workbench.harness.claims import FactReference, check_numeric_fact


def claim(**updates):
    fields = dict(
        chat_id=uuid4(),
        run_id=uuid4(),
        artifact="differential.csv",
        artifact_sha256="a" * 64,
        field="logFC",
        row_key="12759",
        value="-5.4428768841",
        unit="log2",
        comparison="BasalvsLP",
        numerator="Basal",
        denominator="LP",
        direction="lower",
    )
    return FactReference(**(fields | updates))


def authority(field="logFC"):
    return dict(
        value={"logFC": "-5.44287688411243", "FDR": "2.70387082175472e-06"}[field],
        unit="log2" if field == "logFC" else "probability",
        comparison="BasalvsLP",
        numerator="Basal",
        denominator="LP",
    )


def test_negative_fold_change_cannot_be_labelled_higher():
    result = check_numeric_fact(claim(direction="higher"), authoritative=authority())
    assert not result.ok
    assert "COMPARISON_DIRECTION_MISMATCH" in result.errors


@pytest.mark.parametrize("value", ["0.004", "8.85790690857849", "NaN", "Infinity"])
def test_fdr_cannot_use_graphics_absolute_tolerance_or_array_order(value):
    result = check_numeric_fact(
        claim(field="FDR", value=value, unit="probability", direction=None),
        authoritative=authority("FDR"),
    )
    assert not result.ok


def test_registered_display_rounding_and_authoritative_render_value():
    assert check_numeric_fact(claim(), authoritative=authority()).ok
    assert check_numeric_fact(
        claim(field="FDR", value="2.704e-6", unit="probability", direction=None),
        authoritative=authority("FDR"),
    ).ok


@pytest.mark.parametrize(
    "updates",
    [dict(checked=True), dict(field="clu[0]"), dict(unit="percent"), dict(tolerance=0.005)],
)
def test_model_cannot_select_expressions_or_self_certify(updates):
    with pytest.raises(ValidationError):
        claim(**updates)


def test_extreme_finite_decimal_is_rejected_without_overflow():
    result = check_numeric_fact(claim(value="1e9999999"), authoritative=authority())
    assert not result.ok
