from __future__ import annotations

from dataclasses import dataclass


AUTODESK_POST_REFERENCE_URL = (
    "https://help.autodesk.com/cloudhelp/ENU/Fusion-CAM/files/"
    "MFG-POST-PROCESSOR-LIBRARY-REF.htm"
)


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
    autodesk_post_id: str | None
    source_url: str
    post_version: int | None
    minimum_engine_version: int | None
    output_extension: str | None
    compatibility_note: str
    status: str = "metadata_only"
    engine_execution_supported: bool = False
    production_ready: bool = False


def _profile(
    profile_id: str,
    display_name: str,
    manufacturer: str,
    machine_family: str,
    machine_type: str,
    controller: str,
    purpose: str,
    axis_capability: str,
    supported_operations: tuple[str, ...],
    compatibility_note: str,
    *,
    autodesk_post_id: str | None = None,
    post_version: int | None = None,
    minimum_engine_version: int | None = None,
    output_extension: str | None = None,
) -> PostProcessorProfile:
    source_url = (
        f"https://cam.autodesk.com/hsmposts?p={autodesk_post_id}"
        if autodesk_post_id
        else AUTODESK_POST_REFERENCE_URL
    )
    return PostProcessorProfile(
        profile_id=profile_id,
        display_name=display_name,
        manufacturer=manufacturer,
        machine_family=machine_family,
        machine_type=machine_type,
        controller=controller,
        purpose=purpose,
        axis_capability=axis_capability,
        supported_operations=supported_operations,
        autodesk_post_id=autodesk_post_id,
        source_url=source_url,
        post_version=post_version,
        minimum_engine_version=minimum_engine_version,
        output_extension=output_extension,
        compatibility_note=compatibility_note,
    )


# A direct card has a verified post ID/version/engine/extension. Entries
# documented only in Autodesk's reference keep unknown fields as None.
POST_PROCESSOR_PROFILES: tuple[PostProcessorProfile, ...] = (
    # Milling
    _profile(
        "doosan_vmc_fanuc",
        "DN Solutions / Doosan VMC — FANUC (3/5 осей)",
        "DN Solutions (Doosan)",
        "Вертикальный обрабатывающий центр (VMC)",
        "mill",
        "FANUC",
        "Фрезерование",
        "VMC 3/5 осей; тип кинематики требует проверки",
        ("milling",),
        "Карточка Autodesk описывает Doosan 3/5-axis VMC с FANUC. "
        "Это не подтверждает одновременную 5-осевую обработку на любой модели.",
        autodesk_post_id="doosan_vmc_fanuc",
        post_version=44242,
        minimum_engine_version=45917,
        output_extension="nc",
    ),
    _profile(
        "fanuc_milling",
        "FANUC — фрезерование",
        "Fanuc",
        "Фрезерный станок",
        "mill",
        "FANUC",
        "Фрезерование",
        "3 оси; дополнительные оси требуют проверки",
        ("milling",),
        "Универсальная карточка FANUC; не заменяет проверку параметров конкретного станка.",
        autodesk_post_id="fanuc",
        post_version=44242,
        minimum_engine_version=45917,
        output_extension="nc",
    ),
    _profile(
        "fanuc_incremental",
        "FANUC — инкрементный режим G91",
        "Fanuc",
        "Фрезерный станок",
        "mill",
        "FANUC",
        "Фрезерование",
        "3 оси; формат координат G91",
        ("milling",),
        "Вариант с инкрементными координатами G91. Выбор требует согласования "
        "с настройками ЧПУ и принятой системой координат.",
        autodesk_post_id="fanuc_incremental",
        post_version=44253,
        minimum_engine_version=45917,
        output_extension="nc",
    ),
    _profile(
        "fanuc_inspection",
        "FANUC — Inspection",
        "Fanuc",
        "Фрезерный станок",
        "mill",
        "FANUC",
        "Фрезерование и измерение",
        "Фрезерование; функции измерения зависят от опций ЧПУ",
        ("milling", "inspection"),
        "Inspection-вариант требует совместимых измерительных циклов и опций контроллера.",
        autodesk_post_id="fanuc_inspection",
        post_version=44242,
        minimum_engine_version=45917,
        output_extension="nc",
    ),
    _profile(
        "haas_next_generation",
        "HAAS — Next Generation Control",
        "Haas Automation",
        "Фрезерные центры HAAS",
        "mill",
        "HAAS NGC",
        "Фрезерование",
        "3/4/5 осей в пределах поддерживаемой конфигурации",
        ("milling",),
        "Autodesk указывает поддержку индексной и одновременной многоосевой обработки "
        "и ряд преднастроенных моделей UMC. Кинематику сверять с конкретной машиной.",
        autodesk_post_id="haas_next_generation",
        post_version=44253,
        minimum_engine_version=45917,
        output_extension="nc",
    ),
    _profile(
        "siemens_840d_milling",
        "Siemens SINUMERIK 840D",
        "Siemens",
        "Фрезерный станок",
        "mill",
        "SINUMERIK 840D",
        "Фрезерование",
        "3 оси и дополнительные оси по конфигурации",
        ("milling",),
        "В документации Autodesk отдельно указано применение D1 для коррекции длины инструмента.",
        autodesk_post_id="siemens-840d",
        post_version=44253,
        minimum_engine_version=45917,
        output_extension="mpf",
    ),
    _profile(
        "mazak_milling",
        "Mazak — фрезерование",
        "Mazak",
        "Фрезерный обрабатывающий центр",
        "mill",
        "Mazak CNC",
        "Фрезерование",
        "3 оси; дополнительные конфигурации проверяются отдельно",
        ("milling",),
        "Общий milling-пост Mazak; не является универсальным для всех поколений Matrix/Smooth.",
        autodesk_post_id="mazak",
        post_version=44253,
        minimum_engine_version=45917,
        output_extension="eia",
    ),
    _profile(
        "okuma_milling",
        "OKUMA — фрезерование",
        "OKUMA",
        "Фрезерный обрабатывающий центр",
        "mill",
        "OSP",
        "Фрезерование",
        "3 оси и 3+2 при нужных опциях/настройках",
        ("milling",),
        "Для 3+2 Autodesk описывает отдельную настройку Tilted work plane (CALL OO88, G605).",
        autodesk_post_id="okuma",
        post_version=44253,
        minimum_engine_version=45991,
        output_extension="MIN",
    ),
    _profile(
        "dmg_mori_cmx_fanuc",
        "DMG MORI CMX — FANUC",
        "DMG MORI",
        "CMX horizontal machining center",
        "mill",
        "FANUC",
        "Фрезерование",
        "Горизонтальный центр; опциональный поворотный стол",
        ("milling",),
        "Карточка Autodesk описывает CMX с опциональным поворотным столом; "
        "его наличие и кинематику необходимо подтвердить.",
        autodesk_post_id="dmg_mori_cmx_fanuc",
        post_version=44242,
        minimum_engine_version=45917,
        output_extension="nc",
    ),
    _profile(
        "robodrill_fanuc",
        "FANUC ROBODRILL",
        "Fanuc",
        "ROBODRILL Alpha D21SiA5 / D21MiA5 / D21LiA5",
        "mill",
        "FANUC",
        "Фрезерование",
        "Вертикальный компактный центр; конфигурация осей зависит от модели",
        ("milling",),
        "Карточка Autodesk перечисляет серии Alpha D21; конкретные оси и опции сверить по шильдику.",
        autodesk_post_id="robodrill",
        post_version=44242,
        minimum_engine_version=45917,
        output_extension="nc",
    ),
    _profile(
        "matsuura_fanuc",
        "Matsuura — FANUC, 5-axis base post",
        "Matsuura",
        "Фрезерный центр Matsuura",
        "mill",
        "FANUC",
        "Фрезерование",
        "5-осевая базовая конфигурация; кинематика машины обязательна",
        ("milling",),
        "Autodesk называет этот пост базовым 5-axis для Matsuura с FANUC; "
        "это не подтверждает любую кинематику/модель Matsuura.",
        autodesk_post_id="matsuura",
        post_version=44242,
        minimum_engine_version=45917,
        output_extension="nc",
    ),
    _profile(
        "heidenhain_milling",
        "Heidenhain — milling family",
        "Heidenhain",
        "Фрезерный станок",
        "mill",
        "TNC / iTNC",
        "Фрезерование",
        "3 оси и индексная многоосевая обработка по конфигурации",
        ("milling",),
        "В каталоге перечислены iTNC 530, TNC 620/640/7 и отдельные старые семейства. "
        "Точная модель управления должна совпадать.",
    ),
    _profile(
        "hurco_milling",
        "HURCO — milling",
        "HURCO",
        "Фрезерный станок",
        "mill",
        "WinMax / ISNC / BNC",
        "Фрезерование",
        "3 оси и многоосевая обработка с машинной конфигурацией",
        ("milling",),
        "Autodesk указывает режимы ISNC/BNC и предупреждает о необходимости machine definition "
        "для безопасных многоосевых перемещений.",
    ),
    _profile(
        "mitsubishi_milling",
        "Mitsubishi — milling",
        "Mitsubishi",
        "Фрезерный станок",
        "mill",
        "Mitsubishi CNC",
        "Фрезерование",
        "По конфигурации станка",
        ("milling",),
        "В официальном справочнике Autodesk перечислен generic milling-пост Mitsubishi; "
        "конкретное семейство ЧПУ не уточнено.",
    ),
    _profile(
        "syntec_milling",
        "SYNTEC — milling",
        "SYNTEC",
        "Фрезерный станок",
        "mill",
        "SYNTEC",
        "Фрезерование",
        "По конфигурации станка",
        ("milling",),
        "Autodesk отдельно предупреждает о предварительной настройке HSHP параметров "
        "для High Precision режимов.",
    ),
    _profile(
        "fagor_milling",
        "FAGOR 8037/8055/8060 family",
        "FAGOR",
        "Фрезерный станок",
        "mill",
        "FAGOR",
        "Фрезерование",
        "3 оси и опциональная поворотная ось",
        ("milling",),
        "В справочнике есть отдельные варианты 8037/8055 и 8058/8060/8065/8070. "
        "Номер серии и опции нельзя подменять друг другом.",
    ),

    # Turning
    _profile(
        "fanuc_turning",
        "FANUC — Turning",
        "Fanuc",
        "Токарный станок",
        "lathe",
        "FANUC",
        "Точение",
        "Токарная кинематика; варианты управления A/B/C",
        ("turning",),
        "Autodesk описывает режимы FANUC A/B/C и варианты револьверной головки/QCTP. "
        "Настройки инструмента и револьвера критичны.",
        autodesk_post_id="fanuc_turning",
        post_version=44253,
        minimum_engine_version=45909,
        output_extension="nc",
    ),
    _profile(
        "doosan_turning",
        "DN Solutions / Doosan — Turning",
        "DN Solutions (Doosan)",
        "Токарный станок",
        "lathe",
        "FANUC",
        "Точение",
        "Токарная кинематика; FANUC modes A/B/C; позиционный револьвер, QCTP или gang tooling",
        ("turning",),
        "Отдельный токарный пост Autodesk: свойство type выбирает FANUC mode A/B/C; "
        "Turret 0 — позиционный револьвер, 101/102 — QCTP X-/X+, 103/104 — gang tooling X-/X+. "
        "Не является Mill/Turn-постом; версия, engine minimum и расширение не подтверждены.",
        autodesk_post_id="doosan_turning",
    ),
    _profile(
        "mazak_turning",
        "Mazak — Turning",
        "Mazak",
        "Токарный станок",
        "lathe",
        "Mazak Matrix / Smooth",
        "Точение",
        "Токарная кинематика; тип револьвера настраивается",
        ("turning",),
        "Общий пост для Matrix/Smooth из каталога Autodesk; проверить поколение управления, "
        "револьвер и формат инструмента.",
        autodesk_post_id="mazak_turning",
        post_version=44253,
        minimum_engine_version=45845,
        output_extension="eia",
    ),
    _profile(
        "okuma_turning",
        "OKUMA — Turning",
        "OKUMA",
        "Токарный станок",
        "lathe",
        "OSP",
        "Точение",
        "Токарная кинематика; варианты револьвера",
        ("turning",),
        "В карточке Autodesk указаны MIN-файл и отдельные типы револьверов; "
        "точная модель OSP и станка требует проверки.",
        autodesk_post_id="okuma_turning",
        post_version=44226,
        minimum_engine_version=45702,
        output_extension="MIN",
    ),
    _profile(
        "haas_turning",
        "HAAS — Turning",
        "Haas Automation",
        "Токарный станок",
        "lathe",
        "HAAS CNC",
        "Точение",
        "Токарная кинематика; параметры инструмента/револьвера",
        ("turning",),
        "В официальном справочнике Autodesk присутствует отдельный HAAS turning-пост; "
        "точную ревизию и модель нужно подтвердить.",
    ),
    _profile(
        "siemens_turning",
        "Siemens — Turning",
        "Siemens",
        "Токарный станок",
        "lathe",
        "SINUMERIK",
        "Точение",
        "Токарная кинематика; зависит от модели ЧПУ и станка",
        ("turning",),
        "В справочнике Autodesk указаны отдельные Siemens Turning и 840C Turning. "
        "Эти профили нельзя считать взаимозаменяемыми.",
    ),
    _profile(
        "hurco_turning",
        "HURCO — Turning",
        "HURCO",
        "Токарный станок",
        "lathe",
        "WinMax",
        "Точение",
        "Токарная кинематика; режим ISNC/BNC",
        ("turning",),
        "Autodesk указывает режим ISNC/BNC и варианты turret/tool post. "
        "Нужно проверить конкретную конфигурацию.",
    ),
    _profile(
        "gsk_turning",
        "GSK 988T — Turning",
        "GSK",
        "Токарный станок",
        "lathe",
        "GSK 988T",
        "Точение",
        "Токарная кинематика",
        ("turning",),
        "В справочнике Autodesk указан generic turning-пост для GSK988T; "
        "версия и формат поста не подтверждены карточкой.",
    ),

    # Mill-turn / turn-mill
    _profile(
        "doosan_mill_turn_fanuc",
        "DN Solutions / Doosan Mill/Turn — FANUC 0i/31i",
        "DN Solutions (Doosan)",
        "Токарно-фрезерные Lynx / Puma",
        "mill_turn",
        "FANUC 0i / 31i",
        "Токарная и фрезерная обработка (Mill/Turn)",
        "Mill/Turn; оси и компоновка зависят от модели",
        ("turning", "milling", "mill_turn"),
        "Карточка Autodesk указывает FANUC 0i/31i и семейства Lynx/Puma. "
        "Нужна сверка точной модели, ревизии ЧПУ и установленных опций.",
        autodesk_post_id="doosan_mill-turn_fanuc",
        post_version=44253,
        minimum_engine_version=45909,
        output_extension="nc",
    ),
    _profile(
        "siemens_mill_turn",
        "Siemens — Mill-Turn",
        "Siemens",
        "Токарно-фрезерный станок",
        "mill_turn",
        "SINUMERIK",
        "Mill/Turn",
        "Mill/Turn; кинематика и опции настраиваются отдельно",
        ("turning", "milling", "mill_turn"),
        "Autodesk прямо предупреждает: generic-пост нужно настраивать под возможности "
        "конкретного токарного станка и тщательно тестировать.",
        autodesk_post_id="siemens_mill-turn",
        post_version=44253,
        minimum_engine_version=45909,
        output_extension="mpf",
    ),
    _profile(
        "okuma_lb3000_mill_turn",
        "OKUMA LB3000 — OSP-300",
        "OKUMA",
        "LB3000",
        "mill_turn",
        "OSP-300",
        "Mill/Turn",
        "Модельно-ориентированная токарно-фрезерная конфигурация",
        ("turning", "milling", "mill_turn"),
        "Пост ориентирован на LB3000/OSP-300; проверять наличие второй шпиндельной бабки, "
        "ось C, револьвер и M-коды.",
        autodesk_post_id="okuma_lb3000_mill-turn",
        post_version=44243,
        minimum_engine_version=45909,
        output_extension="min",
    ),
    _profile(
        "tsugami_mo8sy_mill_turn_fanuc",
        "Tsugami MO8SY/MO6SY — FANUC 0i",
        "Tsugami",
        "MO8SY / MO6SY",
        "mill_turn",
        "FANUC 0i",
        "Mill/Turn",
        "Модельно-ориентированная токарно-фрезерная конфигурация",
        ("turning", "milling", "mill_turn"),
        "Пост для MO8SY/MO6SY с FANUC 0i; нельзя распространять на другие модели Tsugami.",
        autodesk_post_id="tsugami_mo8sy_mill-turn_fanuc",
        post_version=44243,
        minimum_engine_version=45909,
        output_extension="nc",
    ),
    _profile(
        "brother_speedio_m_series",
        "Brother Speedio M Series",
        "Brother",
        "Speedio M140 / M200 / M300",
        "mill_turn",
        "Brother control",
        "Mill/Turn",
        "Многофункциональный станок; ориентация осей/револьвера критична",
        ("turning", "milling", "mill_turn"),
        "Autodesk описывает отдельные положения turret для разных направлений оси X/Y и A90. "
        "Требуется полное совпадение компоновки.",
    ),
    _profile(
        "dmg_mori_nlx_mill_turn",
        "DMG MORI NLX — Mill/Turn",
        "DMG MORI",
        "NLX",
        "mill_turn",
        "CELOS / MAPPS",
        "Mill/Turn",
        "Многоосевая токарно-фрезерная конфигурация",
        ("turning", "milling", "mill_turn"),
        "В справочнике Autodesk указан NLX с CELOS/MAPPS; модель и опции станка обязательны.",
    ),
    _profile(
        "nakamura_mill_turn_fanuc",
        "Nakamura — Mill/Turn FANUC",
        "Nakamura",
        "Токарно-фрезерный станок Nakamura",
        "mill_turn",
        "FANUC",
        "Mill/Turn",
        "Многоосевая токарно-фрезерная конфигурация",
        ("turning", "milling", "mill_turn"),
        "В справочнике Autodesk указан отдельный пост Nakamura с FANUC; "
        "модель, оси и револьвер должны совпадать.",
    ),
    _profile(
        "mazak_integrex_i200",
        "Mazak INTEGREX i-200",
        "Mazak",
        "INTEGREX i-200",
        "mill_turn",
        "Mazak Smooth / Matrix",
        "Mill/Turn",
        "Многоосевая токарно-фрезерная конфигурация",
        ("turning", "milling", "mill_turn"),
        "Модельный пост из семейства INTEGREX; версия управления, оси и инструментальная "
        "компоновка требуют сверки.",
    ),
    _profile(
        "hwacheon_hitech_230al_fanuc",
        "Hwacheon Hi-TECH 230AL — FANUC",
        "Hwacheon",
        "Hi-TECH 230AL",
        "mill_turn",
        "FANUC",
        "Mill/Turn",
        "Модельно-ориентированная токарно-фрезерная конфигурация",
        ("turning", "milling", "mill_turn"),
        "Autodesk перечисляет пост для Hi-TECH 230AL с FANUC; проверять ревизию и опции.",
    ),
    _profile(
        "takisawa_ts4000ys_fanuc",
        "Takisawa TS-4000YS — FANUC",
        "Takisawa",
        "TS-4000YS",
        "mill_turn",
        "FANUC",
        "Mill/Turn",
        "Модельно-ориентированная Y-ось Mill/Turn",
        ("turning", "milling", "mill_turn"),
        "В справочнике Autodesk указан этот модельный вариант; не распространять на другие Takisawa.",
    ),
    _profile(
        "samsung_mill_turn_fanuc",
        "Samsung — Mill/Turn FANUC",
        "Samsung",
        "Токарно-фрезерный станок Samsung",
        "mill_turn",
        "FANUC",
        "Mill/Turn",
        "Многоосевая токарно-фрезерная конфигурация",
        ("turning", "milling", "mill_turn"),
        "В справочнике Autodesk указан отдельный Samsung Mill/Turn; точная модель не указана.",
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
