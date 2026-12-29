"""Turning insert and holder definitions with conservative geometry checks.

The model is descriptive only: it does not calculate nose-radius compensation,
tool orientation transforms, or machine-specific collision geometry.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import math


INSERT_SHAPES = {
    "CNMG": "Ромб 80°",
    "DNMG": "Ромб 55°",
    "VNMG": "Ромб 35°",
    "TNMG": "Треугольник 60°",
    "WNMG": "Тригон 80°",
    "SNMG": "Квадрат 90°",
    "CCMT": "Ромб 80° позитивная",
    "DCMT": "Ромб 55° позитивная",
    "VCMT": "Ромб 35° позитивная",
    "GROOVING": "Канавочная пластина",
    "PARTING": "Отрезная пластина",
    "THREADING": "Резьбовая пластина 60° (ISO metric)",
}
TOOL_HANDS = {"right", "left", "neutral"}


@dataclass(frozen=True)
class TurningToolDefinition:
    tool_id: str
    name: str
    insert_code: str
    insert_shape: str
    hand: str
    nose_radius_mm: float
    inscribed_circle_mm: float
    insert_thickness_mm: float
    clearance_angle_deg: float
    holder_width_mm: float
    holder_height_mm: float
    holder_length_mm: float
    orientation_code: int
    max_rpm: int
    max_feed_mm_min: float
    holder_model: str = ""
    cutting_width_mm: float = 0.0
    thread_pitch_mm: float = 0.0

    def validate(self) -> None:
        for field in ("tool_id", "name", "insert_code", "insert_shape"):
            if not isinstance(getattr(self, field), str) or not getattr(self, field).strip():
                raise ValueError(f"Поле {field} должно быть заполнено.")
        if self.hand not in TOOL_HANDS:
            raise ValueError("Направление резца должно быть right, left или neutral.")
        if self.insert_shape not in INSERT_SHAPES:
            raise ValueError("Неизвестная форма токарной пластины.")
        numeric = (
            self.nose_radius_mm,
            self.inscribed_circle_mm,
            self.insert_thickness_mm,
            self.clearance_angle_deg,
            self.holder_width_mm,
            self.holder_height_mm,
            self.holder_length_mm,
            self.max_feed_mm_min,
            self.cutting_width_mm,
            self.thread_pitch_mm,
        )
        if any(
            isinstance(value, bool) or not isinstance(value, (int, float))
            for value in numeric
        ):
            raise ValueError("Геометрия и ограничения резца должны быть числовыми значениями.")
        try:
            finite_values = tuple(float(value) for value in numeric)
        except (OverflowError, TypeError, ValueError):
            raise ValueError("Геометрия и ограничения резца должны быть конечными числами.") from None
        if not all(math.isfinite(value) for value in finite_values):
            raise ValueError("Геометрия и ограничения резца должны быть конечными числами.")
        if not isinstance(self.holder_model, str):
            raise ValueError("Модель державки должна быть текстом.")
        if self.nose_radius_mm <= 0:
            raise ValueError("Радиус вершины пластины должен быть больше нуля.")
        if self.inscribed_circle_mm <= 0 or self.insert_thickness_mm <= 0:
            raise ValueError("Размер и толщина пластины должны быть больше нуля.")
        if self.nose_radius_mm * 2 > self.inscribed_circle_mm:
            raise ValueError("Радиус вершины не может превышать половину вписанной окружности.")
        if not 0 <= self.clearance_angle_deg < 45:
            raise ValueError("Угол задней поверхности должен быть в диапазоне 0–45°.")
        if min(self.holder_width_mm, self.holder_height_mm, self.holder_length_mm) <= 0:
            raise ValueError("Габариты державки должны быть больше нуля.")
        if self.cutting_width_mm < 0:
            raise ValueError("Ширина режущей части не может быть отрицательной.")
        if self.thread_pitch_mm < 0:
            raise ValueError("Шаг резьбовой пластины не может быть отрицательным.")
        if self.insert_shape in {"GROOVING", "PARTING"} and self.cutting_width_mm <= 0:
            raise ValueError("Для канавочной или отрезной пластины укажите положительную режущую ширину.")
        if self.insert_shape not in {"GROOVING", "PARTING"} and self.cutting_width_mm > 0:
            raise ValueError("Режущая ширина допускается только для пластин GROOVING или PARTING.")
        if self.insert_shape != "THREADING" and self.thread_pitch_mm > 0:
            raise ValueError("Шаг резьбы допускается только для пластины THREADING.")
        if not isinstance(self.orientation_code, int) or isinstance(self.orientation_code, bool):
            raise ValueError("Код ориентации резца должен быть целым числом.")
        if not 1 <= self.orientation_code <= 9:
            raise ValueError("Код ориентации резца должен быть от 1 до 9.")
        if not isinstance(self.max_rpm, int) or isinstance(self.max_rpm, bool) or self.max_rpm < 1:
            raise ValueError("Максимальные обороты должны быть положительным целым числом.")
        if self.max_feed_mm_min <= 0:
            raise ValueError("Максимальная подача должна быть больше нуля.")

    @property
    def conservative_envelope_radius_mm(self) -> float:
        """Conservative local 2D envelope radius; not a collision test."""
        self.validate()
        reach = self.holder_length_mm + self.inscribed_circle_mm
        half_width = self.holder_width_mm / 2 + self.insert_thickness_mm
        return math.hypot(reach, half_width)

    @property
    def geometry_warnings(self) -> tuple[str, ...]:
        return (
            "Радиус вершины хранится как параметр; компенсация G41/G42 или геометрическая коррекция траектории не рассчитывается.",
            "Код ориентации 1–9 сохраняется, но преобразование в координаты конкретной револьверной головки не выполняется.",
            "Габарит державки представлен консервативной локальной оценкой, а не 3D-моделью.",
            "Проверка столкновений резца, державки, револьвера и заготовки пока не выполняется.",
        )


def turning_tool_to_record(tool: TurningToolDefinition) -> dict:
    """Serialize a validated turning tool definition."""
    tool.validate()
    return asdict(tool)


def turning_tool_from_record(record: dict) -> TurningToolDefinition:
    """Restore a turning tool record and validate all fields."""
    if not isinstance(record, dict):
        raise ValueError("Запись токарного инструмента должна быть объектом.")
    required = {
        "tool_id", "name", "insert_code", "insert_shape", "hand",
        "nose_radius_mm", "inscribed_circle_mm", "insert_thickness_mm",
        "clearance_angle_deg", "holder_width_mm", "holder_height_mm",
        "holder_length_mm", "orientation_code", "max_rpm",
        "max_feed_mm_min",
    }
    missing = required.difference(record)
    if missing:
        raise ValueError(f"В записи токарного инструмента отсутствуют поля: {', '.join(sorted(missing))}.")

    numeric_fields = (
        "nose_radius_mm",
        "inscribed_circle_mm",
        "insert_thickness_mm",
        "clearance_angle_deg",
        "holder_width_mm",
        "holder_height_mm",
        "holder_length_mm",
        "max_feed_mm_min",
        "cutting_width_mm",
        "thread_pitch_mm",
    )
    for field in numeric_fields:
        value = record.get(field, 0.0) if field in {"cutting_width_mm", "thread_pitch_mm"} else record[field]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(
                f"Поле токарного инструмента {field} должно быть числовым значением."
            )

    try:
        tool = TurningToolDefinition(
            tool_id=record["tool_id"],
            name=record["name"],
            insert_code=record["insert_code"],
            insert_shape=record["insert_shape"],
            hand=record["hand"],
            nose_radius_mm=float(record["nose_radius_mm"]),
            inscribed_circle_mm=float(record["inscribed_circle_mm"]),
            insert_thickness_mm=float(record["insert_thickness_mm"]),
            clearance_angle_deg=float(record["clearance_angle_deg"]),
            holder_width_mm=float(record["holder_width_mm"]),
            holder_height_mm=float(record["holder_height_mm"]),
            holder_length_mm=float(record["holder_length_mm"]),
            orientation_code=record["orientation_code"],
            max_rpm=record["max_rpm"],
            max_feed_mm_min=float(record["max_feed_mm_min"]),
            holder_model=record.get("holder_model", ""),
            cutting_width_mm=float(record.get("cutting_width_mm", 0.0)),
            thread_pitch_mm=float(record.get("thread_pitch_mm", 0.0)),
        )
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"Некорректная запись токарного инструмента: {exc}") from exc
    tool.validate()
    return tool


TURNING_TOOL_LIBRARY = {
    "turn_cnmg_right": TurningToolDefinition(
        tool_id="turn_cnmg_right",
        name="OD-резец CNMG · правый",
        insert_code="CNMG 120408",
        insert_shape="CNMG",
        hand="right",
        nose_radius_mm=0.8,
        inscribed_circle_mm=12.7,
        insert_thickness_mm=4.76,
        clearance_angle_deg=0.0,
        holder_width_mm=25.0,
        holder_height_mm=25.0,
        holder_length_mm=150.0,
        orientation_code=3,
        max_rpm=4000,
        max_feed_mm_min=3000.0,
        holder_model="PCLNR 2525",
    ),
    "turn_dnmg_right": TurningToolDefinition(
        tool_id="turn_dnmg_right",
        name="OD-резец DNMG · правый",
        insert_code="DNMG 150408",
        insert_shape="DNMG",
        hand="right",
        nose_radius_mm=0.8,
        inscribed_circle_mm=12.7,
        insert_thickness_mm=4.76,
        clearance_angle_deg=0.0,
        holder_width_mm=25.0,
        holder_height_mm=25.0,
        holder_length_mm=150.0,
        orientation_code=3,
        max_rpm=4000,
        max_feed_mm_min=3000.0,
        holder_model="PDJNR 2525",
    ),
    "turn_ccmt_boring_right": TurningToolDefinition(
        tool_id="turn_ccmt_boring_right",
        name="Расточная оправка CCMT · правая",
        insert_code="CCMT 060204",
        insert_shape="CCMT",
        hand="right",
        nose_radius_mm=0.4,
        inscribed_circle_mm=6.35,
        insert_thickness_mm=2.38,
        clearance_angle_deg=7.0,
        holder_width_mm=12.0,
        holder_height_mm=12.0,
        holder_length_mm=100.0,
        orientation_code=2,
        max_rpm=4000,
        max_feed_mm_min=1200.0,
        holder_model="SCLCR 1212 · generic",
    ),
    "turn_parting_2mm": TurningToolDefinition(
        tool_id="turn_parting_2mm",
        name="Отрезная пластина 2.0 мм · generic",
        insert_code="PARTING 2.0 mm",
        insert_shape="PARTING",
        hand="neutral",
        nose_radius_mm=0.1,
        inscribed_circle_mm=9.525,
        insert_thickness_mm=3.0,
        clearance_angle_deg=0.0,
        holder_width_mm=16.0,
        holder_height_mm=16.0,
        holder_length_mm=100.0,
        orientation_code=3,
        max_rpm=2500,
        max_feed_mm_min=800.0,
        holder_model="generic cut-off holder · preview preset",
        cutting_width_mm=2.0,
    ),
    "turn_thread_16er_1p5": TurningToolDefinition(
        tool_id="turn_thread_16er_1p5",
        name="Наружная резьбовая пластина 16ER 1.5 ISO",
        insert_code="16ER 1.5 ISO",
        insert_shape="THREADING",
        hand="right",
        nose_radius_mm=0.1,
        inscribed_circle_mm=9.525,
        insert_thickness_mm=3.18,
        clearance_angle_deg=0.0,
        holder_width_mm=16.0,
        holder_height_mm=16.0,
        holder_length_mm=100.0,
        orientation_code=3,
        max_rpm=3000,
        max_feed_mm_min=2500.0,
        holder_model="SER 1616H16 · generic",
        thread_pitch_mm=1.5,
    ),
}


def normalize_custom_turning_tools(records) -> dict[str, TurningToolDefinition]:
    """Restore project-owned turning tools and reject duplicate IDs or names."""
    if not isinstance(records, list):
        raise ValueError("Библиотека пользовательских токарных резцов должна быть списком.")
    restored = {}
    names = {tool.name.strip().casefold() for tool in TURNING_TOOL_LIBRARY.values()}
    for record in records:
        tool = turning_tool_from_record(record)
        if tool.tool_id in TURNING_TOOL_LIBRARY or tool.tool_id in restored:
            raise ValueError(f"Повторяется или зарезервирован ID токарного инструмента: {tool.tool_id}.")
        normalized = tool.name.strip().casefold()
        if normalized in names:
            raise ValueError(f"Название токарного инструмента «{tool.name}» уже используется.")
        names.add(normalized)
        restored[tool.tool_id] = tool
    return restored


def validate_custom_turning_tool_name(
    tool: TurningToolDefinition,
    existing_tools: dict[str, TurningToolDefinition],
    *,
    exclude_tool_id: str | None = None,
) -> TurningToolDefinition:
    """Validate a custom turning tool and enforce unique names across the catalog."""
    tool.validate()
    if tool.tool_id in TURNING_TOOL_LIBRARY:
        raise ValueError("ID встроенного токарного инструмента нельзя использовать для пользовательской записи.")
    name = tool.name.strip()
    if not name:
        raise ValueError("Укажите название токарного инструмента.")
    normalized = name.casefold()
    if any(
        key != exclude_tool_id and value.name.strip().casefold() == normalized
        for key, value in {**TURNING_TOOL_LIBRARY, **existing_tools}.items()
    ):
        raise ValueError(f"Токарный инструмент с названием «{name}» уже существует.")
    return tool


def validate_grooving_tool(
    tool: TurningToolDefinition,
    *,
    groove_width_mm: float,
) -> None:
    """Require an explicitly defined grooving insert matching the programmed band."""
    tool.validate()
    if tool.insert_shape != "GROOVING":
        raise ValueError(
            "Для наружной канавки выберите отдельный инструмент с формой GROOVING."
        )
    if isinstance(groove_width_mm, bool) or not isinstance(groove_width_mm, (int, float)):
        raise ValueError("Ширина канавки должна быть конечным положительным числом.")
    try:
        requested_width = float(groove_width_mm)
    except (OverflowError, TypeError, ValueError):
        raise ValueError("Ширина канавки должна быть конечным положительным числом.") from None
    if not math.isfinite(requested_width) or requested_width <= 0:
        raise ValueError("Ширина канавки должна быть конечным положительным числом.")
    if not math.isclose(tool.cutting_width_mm, requested_width, rel_tol=0.0, abs_tol=0.001):
        raise ValueError(
            f"Ширина канавки ({requested_width:.3f} мм) не совпадает с режущей шириной "
            f"инструмента ({tool.cutting_width_mm:.3f} мм)."
        )


def validate_parting_tool(
    tool: TurningToolDefinition,
    *,
    parting_width_mm: float | None = None,
) -> None:
    """Require a dedicated PARTING insert with a matching measured width."""
    tool.validate()
    if tool.insert_shape != "PARTING":
        raise ValueError("Для отрезки выберите отдельную отрезную пластину PARTING.")
    if tool.cutting_width_mm <= 0:
        raise ValueError("Для отрезной пластины задайте положительную режущую ширину.")
    if parting_width_mm is not None:
        if isinstance(parting_width_mm, bool) or not isinstance(parting_width_mm, (int, float)):
            raise ValueError("Ширина отрезки должна быть конечным положительным числом.")
        try:
            requested = float(parting_width_mm)
        except (OverflowError, TypeError, ValueError):
            raise ValueError("Ширина отрезки должна быть конечным положительным числом.") from None
        if not math.isfinite(requested) or requested <= 0:
            raise ValueError("Ширина отрезки должна быть конечным положительным числом.")
        if not math.isclose(tool.cutting_width_mm, requested, rel_tol=0.0, abs_tol=0.001):
            raise ValueError(
                f"Ширина отрезной пластины ({tool.cutting_width_mm:.3f} мм) "
                f"не совпадает с шириной операции ({requested:.3f} мм)."
            )


def validate_threading_tool(
    tool: TurningToolDefinition,
    *,
    thread_pitch_mm: float | None = None,
) -> None:
    """Require a dedicated metric threading insert with a matching pitch."""
    tool.validate()
    if tool.insert_shape != "THREADING":
        raise ValueError("Для наружной резьбы выберите отдельную резьбовую пластину THREADING.")
    if tool.thread_pitch_mm <= 0:
        raise ValueError("Для резьбовой пластины задайте её номинальный шаг в библиотеке инструментов.")
    if thread_pitch_mm is not None:
        if isinstance(thread_pitch_mm, bool) or not isinstance(thread_pitch_mm, (int, float)):
            raise ValueError("Шаг резьбы должен быть конечным положительным числом.")
        try:
            requested = float(thread_pitch_mm)
        except (OverflowError, TypeError, ValueError):
            raise ValueError("Шаг резьбы должен быть конечным положительным числом.") from None
        if not math.isfinite(requested) or requested <= 0:
            raise ValueError("Шаг резьбы должен быть конечным положительным числом.")
        if not math.isclose(tool.thread_pitch_mm, requested, rel_tol=0.0, abs_tol=0.001):
            raise ValueError(
                f"Шаг резьбовой пластины ({tool.thread_pitch_mm:.3f} мм) "
                f"не совпадает с шагом операции ({requested:.3f} мм)."
            )


def validate_turning_tool_limits(
    tool: TurningToolDefinition,
    *,
    spindle_rpm: int,
    feed_rate_mm_min: float,
) -> None:
    """Reject an operation that exceeds the selected insert/holder limits."""
    tool.validate()
    if not isinstance(spindle_rpm, int) or isinstance(spindle_rpm, bool):
        raise ValueError("Обороты токарного инструмента должны быть целым числом.")
    if spindle_rpm < 1 or spindle_rpm > tool.max_rpm:
        raise ValueError(
            f"Обороты превышают ограничение выбранного резца ({tool.max_rpm} об/мин)."
        )
    if isinstance(feed_rate_mm_min, bool) or not isinstance(feed_rate_mm_min, (int, float)):
        raise ValueError("Подача токарного инструмента должна быть числом.")
    try:
        feed = float(feed_rate_mm_min)
    except (OverflowError, TypeError, ValueError):
        raise ValueError("Подача токарного инструмента должна быть конечным положительным числом.") from None
    if not math.isfinite(feed) or feed <= 0:
        raise ValueError("Подача токарного инструмента должна быть положительным числом.")
    if feed_rate_mm_min > tool.max_feed_mm_min:
        raise ValueError(
            f"Подача превышает ограничение выбранного резца "
            f"({tool.max_feed_mm_min:g} мм/мин)."
        )
