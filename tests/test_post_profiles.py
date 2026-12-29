from zentrix_cam.post_profiles import (
    AUTODESK_POST_REFERENCE_URL,
    POST_PROCESSOR_PROFILES,
    find_post_profile,
    profiles_for_machine,
)


def test_catalog_contains_initial_doosan_profiles_and_other_families():
    ids = {profile.profile_id for profile in POST_PROCESSOR_PROFILES}
    assert {
        "doosan_vmc_fanuc",
        "doosan_mill_turn_fanuc",
        "fanuc_milling",
        "fanuc_turning",
        "doosan_turning",
        "siemens_840d_milling",
        "okuma_lb3000_mill_turn",
        "mazak_turning",
    } <= ids


def test_catalog_profile_ids_are_unique_and_have_valid_machine_types():
    ids = [profile.profile_id for profile in POST_PROCESSOR_PROFILES]
    assert len(ids) == len(set(ids))
    assert {profile.machine_type for profile in POST_PROCESSOR_PROFILES} == {
        "mill", "lathe", "mill_turn"
    }


def test_doosan_vmc_profile_is_limited_to_milling_machines():
    profile = find_post_profile("doosan_vmc_fanuc")
    assert profile is not None
    assert profile in profiles_for_machine("mill")
    assert profile not in profiles_for_machine("lathe")
    assert profile.controller == "FANUC"
    assert profile.post_version == 44242
    assert profile.minimum_engine_version == 45917
    assert profile.supported_operations == ("milling",)


def test_doosan_mill_turn_profile_is_limited_to_mill_turn_machines():
    profile = find_post_profile("doosan_mill_turn_fanuc")
    assert profile is not None
    assert profile in profiles_for_machine("mill_turn")
    assert profile not in profiles_for_machine("mill")
    assert profile.controller == "FANUC 0i / 31i"
    assert "Lynx" in profile.machine_family
    assert "Puma" in profile.machine_family
    assert profile.post_version == 44253
    assert profile.minimum_engine_version == 45909
    assert set(profile.supported_operations) == {"turning", "milling", "mill_turn"}


def test_turning_profiles_are_separate_from_milling_profiles():
    ids = {profile.profile_id for profile in profiles_for_machine("lathe")}
    assert "fanuc_turning" in ids
    assert "mazak_turning" in ids
    assert "okuma_turning" in ids
    assert "doosan_turning" in ids
    assert "doosan_vmc_fanuc" not in ids
    assert "fanuc_milling" not in ids


def test_mill_turn_profiles_include_distinct_machine_families():
    ids = {profile.profile_id for profile in profiles_for_machine("mill_turn")}
    assert {
        "doosan_mill_turn_fanuc",
        "siemens_mill_turn",
        "okuma_lb3000_mill_turn",
        "tsugami_mo8sy_mill_turn_fanuc",
        "dmg_mori_nlx_mill_turn",
    } <= ids


def test_doosan_turning_links_to_verified_autodesk_card_without_guessing_version():
    profile = find_post_profile("doosan_turning")
    assert profile is not None
    assert profile.machine_type == "lathe"
    assert profile.controller == "FANUC"
    assert profile.supported_operations == ("turning",)
    assert profile.autodesk_post_id == "doosan_turning"
    assert profile.source_url == "https://cam.autodesk.com/hsmposts?p=doosan_turning"
    assert profile.post_version is None
    assert profile.minimum_engine_version is None
    assert profile.output_extension is None
    assert profile.status == "metadata_only"
    assert profile.engine_execution_supported is False
    assert profile.production_ready is False


def test_catalog_profiles_are_not_misrepresented_as_production_posts():
    for profile in POST_PROCESSOR_PROFILES:
        assert profile.status == "metadata_only"
        assert profile.engine_execution_supported is False
        assert profile.production_ready is False
        assert profile.source_url.startswith("https://")


def test_doosan_mill_turn_is_catalog_only_until_a_machine_adapter_exists():
    vmc = find_post_profile("doosan_vmc_fanuc")
    mill_turn = find_post_profile("doosan_mill_turn_fanuc")

    assert vmc is not None
    assert mill_turn is not None
    assert vmc.machine_type == "mill"
    assert vmc.supported_operations == ("milling",)
    assert mill_turn.machine_type == "mill_turn"
    assert set(mill_turn.supported_operations) == {"turning", "milling", "mill_turn"}
    assert mill_turn.status == "metadata_only"
    assert mill_turn.engine_execution_supported is False
    assert mill_turn.production_ready is False


def test_post_profile_lookup_is_explicit_and_does_not_guess():
    assert find_post_profile("doosan_vmc_fanuc") == profiles_for_machine("mill")[0]
    assert find_post_profile("missing") is None
    assert find_post_profile(None) is None
