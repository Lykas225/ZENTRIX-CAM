from zentrix_cam.post_profiles import (
    POST_PROCESSOR_PROFILES,
    find_post_profile,
    profiles_for_machine,
)


def test_initial_post_catalog_contains_the_two_doosan_profiles():
    assert [profile.profile_id for profile in POST_PROCESSOR_PROFILES] == [
        "doosan_vmc_fanuc",
        "doosan_mill_turn_fanuc",
    ]


def test_doosan_vmc_profile_is_limited_to_milling_machines():
    profiles = profiles_for_machine("mill")
    assert len(profiles) == 1
    profile = profiles[0]
    assert profile.profile_id == "doosan_vmc_fanuc"
    assert profile.controller == "FANUC"
    assert profile.post_version == 44242
    assert profile.minimum_engine_version == 45917
    assert profile.supported_operations == ("milling",)


def test_doosan_mill_turn_profile_is_limited_to_mill_turn_machines():
    profiles = profiles_for_machine("mill_turn")
    assert len(profiles) == 1
    profile = profiles[0]
    assert profile.profile_id == "doosan_mill_turn_fanuc"
    assert profile.controller == "FANUC 0i / 31i"
    assert "Lynx" in profile.machine_family
    assert "Puma" in profile.machine_family
    assert set(profile.supported_operations) == {"turning", "milling", "mill_turn"}


def test_incompatible_machine_categories_do_not_show_doosan_profiles():
    assert profiles_for_machine("lathe") == ()
    assert profiles_for_machine("unknown") == ()


def test_catalog_profiles_are_not_misrepresented_as_production_posts():
    for profile in POST_PROCESSOR_PROFILES:
        assert profile.status == "metadata_only"
        assert profile.engine_execution_supported is False
        assert profile.production_ready is False
        assert profile.output_extension == "nc"


def test_post_profile_lookup_is_explicit_and_does_not_guess():
    assert find_post_profile("doosan_vmc_fanuc") == profiles_for_machine("mill")[0]
    assert find_post_profile("missing") is None
    assert find_post_profile(None) is None
