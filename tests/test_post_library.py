import pytest

from zentrix_cam.post_library import (
    evaluate_post_engine_compatibility,
    inspect_cps_file,
)


def test_cps_inspection_reads_minimum_revision_without_executing_script(tmp_path):
    cps = tmp_path / "doosan_vmc.cps"
    cps.write_text(
        'description = "DN Solutions Doosan VMC FANUC";\n'
        'extension = "nc";\n'
        'minimumRevision = 45917;\n'
        'throw new Error("must not execute");\n',
        encoding="utf-8",
    )

    info = inspect_cps_file(cps)

    assert info.minimum_revision == 45917
    assert info.extension == "nc"
    assert info.name == "DN Solutions Doosan VMC FANUC"


def test_engine_revision_compatibility_uses_strictest_known_minimum():
    result = evaluate_post_engine_compatibility(
        profile_minimum_revision=45917,
        cps_minimum_revision=45920,
        observed_engine_revision=45920,
    )

    assert result.required_revision == 45920
    assert result.observed_revision == 45920
    assert result.status == "compatible"
    assert result.compatible is True


def test_engine_revision_is_incompatible_below_required_minimum():
    result = evaluate_post_engine_compatibility(45917, 45920, 45919)

    assert result.required_revision == 45920
    assert result.status == "outdated"
    assert result.compatible is False


def test_engine_revision_unknown_is_not_treated_as_compatible():
    result = evaluate_post_engine_compatibility(45917, None, None)

    assert result.required_revision == 45917
    assert result.observed_revision is None
    assert result.status == "unknown_engine_revision"
    assert result.compatible is False


def test_engine_revision_gate_fails_closed_when_requirement_is_unknown():
    result = evaluate_post_engine_compatibility(None, None, 50000)

    assert result.required_revision is None
    assert result.status == "unknown_requirement"
    assert result.compatible is False


@pytest.mark.parametrize(
    "values",
    [
        (True, None, 45917),
        (0, None, 45917),
        (-1, None, 45917),
        (45917, "45917", 45917),
        (45917, None, 0),
        (45917, None, True),
    ],
)
def test_engine_revision_gate_rejects_invalid_revision_values(values):
    with pytest.raises(ValueError):
        evaluate_post_engine_compatibility(*values)
