from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PostProcessorProfile:
    """Machine-scoped catalog entry; not an executable or approved post."""

    profile_id: str
    display_name: str
    manufacturer: str
    machine_family: str
    machine_type: str
    controller: str
    purpose: str
    axis_capability: str
    supported_operations: tuple[str, ...]
    autodesk_post_id: str
    source_url: str
    post_version: int
    minimum_engine_version: int
    output_extension: str
    compatibility_note: str
    status: str = "metadata_only"
    engine_execution_supported: bool = False
    production_ready: bool = False


POST_PROCESSOR_PROFILES: tuple[PostProcessorProfile, ...] = (
    PostProcessorProfile(
        profile_id="doosan_vmc_fanuc",
        display_name="DN Solutions / Doosan VMC — FANUC (3/5 осей)",
        manufacturer="DN Solutions (Doosan)",
        machine_family="Вертикальный обрабатывающий центр (VMC)",
        machine_type="mill",
        controller="FANUC",
        purpose="Фрезерование",
        axis_capability="VMC 3/5 осей; тип кинематики требует проверки",
        supported_operations=("milling",),
        autodesk_post_id="doosan_vmc_fanuc",
        source_url="https://cam.autodesk.com/hsmposts?p=doosan_vmc_fanuc",
        post_version=44242,
        minimum_engine_version=45917,
        output_extension="nc",
        compatibility_note=(
            "Карточка Autodesk описывает пост для Doosan 3/5-axis VMC с FANUC. "
            "Это не подтверждает одновременную 5-осевую обработку на любой модели."
        ),
    ),
    PostProcessorProfile(
        profile_id="doosan_mill_turn_fanuc",
        display_name="DN Solutions / Doosan Mill/Turn — FANUC 0i/31i",
        manufacturer="DN Solutions (Doosan)",
        machine_family="Токарно-фрезерные Lynx / Puma",
        machine_type="mill_turn",
        controller="FANUC 0i / 31i",
        purpose="Токарная и фрезерная обработка (Mill/Turn)",
        axis_capability="Mill/Turn; оси и компоновка зависят от модели",
        supported_operations=("turning", "milling", "mill_turn"),
        autodesk_post_id="doosan_mill-turn_fanuc",
        source_url="https://cam.autodesk.com/hsmposts?p=doosan_mill-turn_fanuc",
        post_version=44253,
        minimum_engine_version=45909,
        output_extension="nc",
        compatibility_note=(
            "Карточка Autodesk указывает FANUC 0i/31i и семейства Lynx/Puma. "
            "Нужна сверка точной модели, ревизии ЧПУ и установленных опций."
        ),
    ),
)


def profiles_for_machine(machine_type: str) -> tuple[PostProcessorProfile, ...]:
    """Return only profiles intended for the selected machine category."""
    return tuple(
        profile
        for profile in POST_PROCESSOR_PROFILES
        if profile.machine_type == machine_type
    )


def find_post_profile(profile_id: str | None) -> PostProcessorProfile | None:
    """Find a catalog entry by stable ID without guessing a fallback."""
    if not profile_id:
        return None
    return next(
        (
            profile
            for profile in POST_PROCESSOR_PROFILES
            if profile.profile_id == profile_id
        ),
        None,
    )
