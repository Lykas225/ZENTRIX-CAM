from dataclasses import dataclass
import math


@dataclass(frozen=True)
class ToolDefinition:
    tool_id: str
    name: str
    kind: str
    diameter_mm: float
    flute_count: int
    max_rpm: int
    max_feed_mm_min: float
    stickout_mm: float
    holder: str
    description: str
    center_cutting: bool

    def validate(self) -> None:
        numeric = (
            float(self.diameter_mm),
            float(self.max_rpm),
            float(self.max_feed_mm_min),
            float(self.stickout_mm),
        )
        if not all(math.isfinite(value) for value in numeric):
            raise ValueError("Размеры и ограничения инструмента должны быть конечными числами.")
        if self.diameter_mm <= 0:
            raise ValueError("Диаметр инструмента должен быть больше нуля.")
        if self.flute_count < 1:
            raise ValueError("Количество зубьев должно быть не меньше одного.")
        if self.max_rpm < 1 or self.max_feed_mm_min <= 0:
            raise ValueError("Пределы инструмента должны быть положительными.")
        if self.stickout_mm <= 0:
            raise ValueError("Вылет инструмента должен быть больше нуля.")


@dataclass(frozen=True)
class MaterialPreset:
    material_id: str
    name: str
    cutting_speed_m_min: float
    chipload_factor: float
    note: str


@dataclass(frozen=True)
class MachinePreset:
    machine_id: str
    name: str
    max_spindle_rpm: int
    max_feed_mm_min: float
    rapid_rate_mm_min: float


@dataclass(frozen=True)
class CuttingData:
    spindle_rpm: int
    feed_rate_mm_min: float
    cutting_speed_m_min: float
    chipload_mm_tooth: float
    limited_by_machine: bool


TOOL_LIBRARY = {
    "em10": ToolDefinition(
        "em10", "Концевая фреза Ø10, 4 зуба", "end_mill",
        10.0, 4, 12000, 3500.0, 30.0, "BT40 ER32",
        "Универсальная твердосплавная концевая фреза. Геометрия условная — уточнить по реальному инструменту.",
        True,
    ),
    "em6": ToolDefinition(
        "em6", "Концевая фреза Ø6, 4 зуба", "end_mill",
        6.0, 4, 16000, 2500.0, 22.0, "BT40 ER25",
        "Малая концевая фреза для контуров и пазов.",
        True,
    ),
    "face32": ToolDefinition(
        "face32", "Торцевая фреза Ø32, 5 зубьев", "face_mill",
        32.0, 5, 8000, 4500.0, 45.0, "BT40 face mill",
        "Торцевая фреза для плоского фрезерования.",
        False,
    ),
    "ball6": ToolDefinition(
        "ball6", "Сферическая фреза Ø6, 2 зуба", "ball_end_mill",
        6.0, 2, 16000, 1800.0, 25.0, "BT40 ER25",
        "Сферическая фреза для 3D-чистовой обработки.",
        True,
    ),
    "drill8": ToolDefinition(
        "drill8", "Сверло Ø8", "drill",
        8.0, 2, 6000, 1200.0, 35.0, "BT40 Weldon",
        "Спиральное сверло. Цикл сверления будет добавлен отдельным модулем.",
        True,
    ),
}

MATERIAL_LIBRARY = {
    "steel": MaterialPreset(
        "steel", "Конструкционная сталь", 120.0, 0.0030,
        "Ориентировочная отправная точка для твердосплавного инструмента.",
    ),
    "stainless": MaterialPreset(
        "stainless", "Нержавеющая сталь", 70.0, 0.0022,
        "Требует проверки марки стали, покрытия и жёсткости системы.",
    ),
    "aluminum": MaterialPreset(
        "aluminum", "Алюминий", 250.0, 0.0050,
        "Ориентировочное значение; учитывать сплав и геометрию канавки.",
    ),
    "brass": MaterialPreset(
        "brass", "Латунь", 180.0, 0.0040,
        "Проверить склонность конкретной латуни к образованию стружки.",
    ),
    "titanium": MaterialPreset(
        "titanium", "Титан", 40.0, 0.0015,
        "Низкие стартовые значения; необходима проверка производителя инструмента.",
    ),
    "plastic": MaterialPreset(
        "plastic", "Пластик", 180.0, 0.0040,
        "Сильно зависит от полимера, теплоотвода и стружкоотвода.",
    ),
    "other": MaterialPreset(
        "other", "Другое", 80.0, 0.0020,
        "Консервативная заглушка. Заменить данными конкретного материала.",
    ),
}

MACHINE_LIBRARY = {
    "mill": MachinePreset("mill", "Фрезерный станок FANUC", 8000, 5000.0, 8000.0),
    "lathe": MachinePreset("lathe", "Токарный станок FANUC", 4000, 3000.0, 6000.0),
    "mill_turn": MachinePreset("mill_turn", "Токарно-фрезерный FANUC", 6000, 4000.0, 7000.0),
}


def calculate_cutting_data(
    tool: ToolDefinition,
    material: MaterialPreset,
    machine: MachinePreset,
) -> CuttingData:
    """Calculate an initial estimate; it is not a validated cutting recipe."""
    tool.validate()
    if material.cutting_speed_m_min <= 0 or material.chipload_factor <= 0:
        raise ValueError("Параметры материала должны быть положительными.")

    theoretical_rpm = (
        material.cutting_speed_m_min * 1000.0
        / (math.pi * tool.diameter_mm)
    )
    rpm_limit = min(tool.max_rpm, machine.max_spindle_rpm)
    rpm = max(1, min(int(round(theoretical_rpm)), rpm_limit))

    chipload = tool.diameter_mm * material.chipload_factor
    theoretical_feed = rpm * tool.flute_count * chipload
    feed = min(theoretical_feed, tool.max_feed_mm_min, machine.max_feed_mm_min)

    return CuttingData(
        spindle_rpm=rpm,
        feed_rate_mm_min=round(feed, 1),
        cutting_speed_m_min=round(math.pi * tool.diameter_mm * rpm / 1000.0, 1),
        chipload_mm_tooth=round(chipload, 4),
        limited_by_machine=theoretical_rpm > rpm_limit or theoretical_feed > feed,
    )
