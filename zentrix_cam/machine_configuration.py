from __future__ import annotations

from dataclasses import dataclass
import math
import re
from typing import Any


_SUPPORTED_CONTROLLERS = {"FANUC 0i", "FANUC 31i"}
_LINEAR_AXIS_LETTERS = {"X", "Y", "Z", "U", "V", "W"}
_ROTARY_AXIS_LETTERS = {"A", "B", "C"}
_ID_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,31}$")


def _text(value: Any, label: str, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string.")
    normalized = value.strip()
    if not normalized and not allow_empty:
        raise ValueError(f"{label} must not be empty.")
    return normalized


def _optional_bool(value: Any, label: str) -> None:
    if value is not None and not isinstance(value, bool):
        raise ValueError(f"{label} must be true, false, or unknown.")


def _finite_number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a number.")
    try:
        number = float(value)
    except (OverflowError, TypeError, ValueError):
        raise ValueError(f"{label} must be finite.") from None
    if not math.isfinite(number):
        raise ValueError(f"{label} must be finite.")
    return number


def _vector(
    value: Any,
    label: str,
    *,
    unit_length: bool,
) -> tuple[float, float, float] | None:
    if value is None:
        return None
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise ValueError(f"{label} must contain exactly three coordinates.")
    result = tuple(_finite_number(part, label) for part in value)
    if unit_length:
        magnitude = math.sqrt(sum(part * part for part in result))
        if not math.isclose(magnitude, 1.0, rel_tol=1e-5, abs_tol=1e-5):
            raise ValueError(f"{label} must be a unit direction vector.")
    return result


@dataclass(frozen=True)
class AxisDefinition:
    axis_id: str
    axis_letter: str
    kind: str
    direction_vector: tuple[float, float, float] | None = None
    minimum: float | None = None
    maximum: float | None = None
    installed: bool | None = None
    enabled: bool | None = None
    rotary_center_mm: tuple[float, float, float] | None = None

    def validate(self) -> None:
        axis_id = _text(self.axis_id, "Axis ID")
        if not _ID_PATTERN.fullmatch(axis_id):
            raise ValueError("Axis ID contains unsupported characters.")
        letter = _text(self.axis_letter, "Axis letter").upper()
        if letter not in _LINEAR_AXIS_LETTERS | _ROTARY_AXIS_LETTERS:
            raise ValueError(f"Unsupported machine axis letter: {letter}.")
        expected_kind = (
            "linear" if letter in _LINEAR_AXIS_LETTERS else "rotary"
        )
        if self.kind != expected_kind:
            raise ValueError(
                f"Axis {letter} must be declared as {expected_kind}."
            )

        _vector(self.direction_vector, f"Axis {letter} direction", unit_length=True)
        if (self.minimum is None) != (self.maximum is None):
            raise ValueError(f"Axis {letter} must define both limits or neither.")
        if self.minimum is not None:
            minimum = _finite_number(self.minimum, f"Axis {letter} minimum")
            maximum = _finite_number(self.maximum, f"Axis {letter} maximum")
            if minimum >= maximum:
                raise ValueError(f"Axis {letter} minimum must be below maximum.")

        _optional_bool(self.installed, f"Axis {letter} installed state")
        _optional_bool(self.enabled, f"Axis {letter} enabled state")
        if self.installed is False and self.enabled is True:
            raise ValueError(f"Axis {letter} cannot be enabled when not installed.")

        if self.rotary_center_mm is not None:
            if self.kind != "rotary":
                raise ValueError("Only rotary axes may define a rotary center.")
            _vector(
                self.rotary_center_mm,
                f"Axis {letter} rotary center",
                unit_length=False,
            )


@dataclass(frozen=True)
class SpindleDefinition:
    spindle_id: str
    role: str
    present: bool | None = None
    orientation_vector: tuple[float, float, float] | None = None
    minimum_rpm: int | None = None
    maximum_rpm: int | None = None
    synchronization_supported: bool | None = None

    def validate(self) -> None:
        spindle_id = _text(self.spindle_id, "Spindle ID")
        if not _ID_PATTERN.fullmatch(spindle_id):
            raise ValueError("Spindle ID contains unsupported characters.")
        if self.role not in {"main", "sub", "milling"}:
            raise ValueError(f"Unsupported spindle role: {self.role!r}.")
        _optional_bool(self.present, f"Spindle {spindle_id} present state")
        _optional_bool(
            self.synchronization_supported,
            f"Spindle {spindle_id} synchronization state",
        )
        _vector(
            self.orientation_vector,
            f"Spindle {spindle_id} orientation",
            unit_length=True,
        )
        if (self.minimum_rpm is None) != (self.maximum_rpm is None):
            raise ValueError(
                f"Spindle {spindle_id} must define both RPM limits or neither."
            )
        if self.minimum_rpm is not None:
            for value, label in (
                (self.minimum_rpm, "minimum"),
                (self.maximum_rpm, "maximum"),
            ):
                if isinstance(value, bool) or not isinstance(value, int):
                    raise ValueError(
                        f"Spindle {spindle_id} {label} RPM must be an integer."
                    )
            if self.minimum_rpm < 0 or self.maximum_rpm <= self.minimum_rpm:
                raise ValueError(f"Spindle {spindle_id} RPM limits are invalid.")


@dataclass(frozen=True)
class TurretDefinition:
    turret_id: str
    turret_type: str = ""
    present: bool | None = None
    station_count: int | None = None
    orientation_vector: tuple[float, float, float] | None = None
    driven_tool_supported: bool | None = None
    indexing_axis_id: str | None = None

    def validate(self) -> None:
        turret_id = _text(self.turret_id, "Turret ID")
        if not _ID_PATTERN.fullmatch(turret_id):
            raise ValueError("Turret ID contains unsupported characters.")
        _text(self.turret_type, f"Turret {turret_id} type", allow_empty=True)
        _optional_bool(self.present, f"Turret {turret_id} present state")
        _optional_bool(
            self.driven_tool_supported,
            f"Turret {turret_id} driven-tool state",
        )
        if self.station_count is not None:
            if (
                isinstance(self.station_count, bool)
                or not isinstance(self.station_count, int)
                or self.station_count < 1
            ):
                raise ValueError(
                    f"Turret {turret_id} station count must be a positive integer."
                )
        _vector(
            self.orientation_vector,
            f"Turret {turret_id} orientation",
            unit_length=True,
        )
        if self.indexing_axis_id is not None:
            _text(self.indexing_axis_id, f"Turret {turret_id} indexing axis ID")


@dataclass(frozen=True)
class MachineConfiguration:
    machine_id: str
    manufacturer: str = ""
    family: str = ""
    model: str = ""
    model_variant: str = ""
    controller_family: str = ""
    controller_revision: str = ""
    installed_options: tuple[str, ...] = ()
    axes: tuple[AxisDefinition, ...] = ()
    spindles: tuple[SpindleDefinition, ...] = ()
    turrets: tuple[TurretDefinition, ...] = ()
    axis_inventory_confirmed: bool | None = None
    spindle_inventory_confirmed: bool | None = None
    turret_inventory_confirmed: bool | None = None
    options_inventory_confirmed: bool | None = None
    reference_notes: str = ""

    def validate(self) -> None:
        machine_id = _text(self.machine_id, "Machine configuration ID")
        if not _ID_PATTERN.fullmatch(machine_id):
            raise ValueError("Machine configuration ID contains unsupported characters.")

        for value, label in (
            (self.manufacturer, "Manufacturer"),
            (self.family, "Machine family"),
            (self.model, "Machine model"),
            (self.model_variant, "Machine variant"),
            (self.controller_family, "Controller family"),
            (self.controller_revision, "Controller revision"),
            (self.reference_notes, "Reference notes"),
        ):
            _text(value, label, allow_empty=True)

        for value, label in (
            (self.axis_inventory_confirmed, "Axis inventory confirmation"),
            (self.spindle_inventory_confirmed, "Spindle inventory confirmation"),
            (self.turret_inventory_confirmed, "Turret inventory confirmation"),
            (self.options_inventory_confirmed, "Options inventory confirmation"),
        ):
            _optional_bool(value, label)

        if not isinstance(self.installed_options, (list, tuple)):
            raise ValueError("Installed options must be a list of strings.")
        for option in self.installed_options:
            _text(option, "Installed option")

        for collection, label in (
            (self.axes, "axes"),
            (self.spindles, "spindles"),
            (self.turrets, "turrets"),
        ):
            if not isinstance(collection, (list, tuple)):
                raise ValueError(f"Machine {label} must be a list.")
            ids = []
            for item in collection:
                if not isinstance(item, {
                    "axes": AxisDefinition,
                    "spindles": SpindleDefinition,
                    "turrets": TurretDefinition,
                }[label]):
                    raise ValueError(f"Machine {label} contains an invalid record.")
                item.validate()
                ids.append(item.axis_id if label == "axes" else (
                    item.spindle_id if label == "spindles" else item.turret_id
                ))
            if len(ids) != len(set(ids)):
                raise ValueError(f"Machine contains duplicate {label} IDs.")

        axes_by_id = {axis.axis_id: axis for axis in self.axes}
        for turret in self.turrets:
            indexing_axis_id = turret.indexing_axis_id
            if indexing_axis_id is None:
                continue
            indexing_axis = axes_by_id.get(indexing_axis_id)
            if indexing_axis is None:
                raise ValueError(
                    f"Turret {turret.turret_id} references unknown indexing axis "
                    f"{indexing_axis_id!r}."
                )
            if indexing_axis.kind != "rotary":
                raise ValueError(
                    f"Turret {turret.turret_id} indexing axis must reference a rotary machine axis."
                )

    def evaluate_readiness(self) -> "ReadinessAssessment":
        self.validate()
        blockers: list[str] = []

        identity = (
            (self.manufacturer, "Укажите производителя станка."),
            (self.family, "Укажите семейство станка."),
            (self.model, "Укажите точную модель станка."),
            (self.model_variant, "Укажите исполнение или вариант модели."),
            (self.controller_family, "Укажите семейство ЧПУ."),
            (self.controller_revision, "Укажите ревизию/версию ЧПУ."),
        )
        blockers.extend(message for value, message in identity if not value.strip())
        if self.controller_family and self.controller_family not in _SUPPORTED_CONTROLLERS:
            blockers.append("Для этого профиля допустим FANUC 0i или FANUC 31i.")

        if self.axis_inventory_confirmed is not True:
            blockers.append("Подтвердите полный состав осей по документации станка.")
        if not self.axes:
            blockers.append("Добавьте оси станка.")
        else:
            installed = [axis for axis in self.axes if axis.installed is True]
            enabled = [axis for axis in installed if axis.enabled is True]
            if not any(axis.kind == "linear" for axis in enabled):
                blockers.append("Не описана ни одна включённая линейная ось.")
            if not any(axis.kind == "rotary" for axis in enabled):
                blockers.append("Не описана ни одна включённая круговая ось.")
            for axis in installed:
                if axis.enabled is None:
                    blockers.append(
                        f"Не подтверждено включение оси {axis.axis_letter}."
                    )
                if axis.direction_vector is None:
                    blockers.append(f"Не задано направление оси {axis.axis_letter}.")
                if axis.minimum is None or axis.maximum is None:
                    blockers.append(f"Не заданы пределы оси {axis.axis_letter}.")
                if axis.kind == "rotary" and axis.rotary_center_mm is None:
                    blockers.append(
                        f"Не задан центр вращения оси {axis.axis_letter}."
                    )
            for axis in self.axes:
                if axis.installed is None:
                    blockers.append(
                        f"Не подтверждено наличие оси {axis.axis_letter}."
                    )

        if self.spindle_inventory_confirmed is not True:
            blockers.append("Подтвердите состав шпинделей станка.")
        main_spindles = [
            spindle for spindle in self.spindles
            if spindle.role == "main" and spindle.present is True
        ]
        sub_spindles = [
            spindle for spindle in self.spindles
            if spindle.role == "sub" and spindle.present is True
        ]
        driven_tool_turrets = [
            turret for turret in self.turrets
            if turret.present is True and turret.driven_tool_supported is True
        ]
        milling_spindles = [
            spindle for spindle in self.spindles
            if spindle.role == "milling" and spindle.present is True
        ]
        if driven_tool_turrets and not milling_spindles:
            blockers.append(
                "Не описан установленный шпиндель приводного инструмента."
            )
        if not main_spindles:
            blockers.append("Не описан главный шпиндель.")
        for spindle in self.spindles:
            if spindle.present is None:
                blockers.append(f"Не подтверждено наличие шпинделя {spindle.spindle_id}.")
            if spindle.present is True:
                if spindle.orientation_vector is None:
                    blockers.append(
                        f"Не задано направление шпинделя {spindle.spindle_id}."
                    )
                if spindle.minimum_rpm is None or spindle.maximum_rpm is None:
                    blockers.append(
                        f"Не заданы пределы оборотов шпинделя {spindle.spindle_id}."
                    )
        if main_spindles and sub_spindles:
            for spindle in (*main_spindles, *sub_spindles):
                if spindle.synchronization_supported is None:
                    blockers.append(
                        f"Не подтверждена возможность синхронизации шпинделя "
                        f"{spindle.spindle_id}."
                    )

        if self.turret_inventory_confirmed is not True:
            blockers.append("Подтвердите состав револьверных головок.")
        present_turrets = [turret for turret in self.turrets if turret.present is True]
        if not present_turrets:
            blockers.append("Не описана установленная револьверная головка.")
        for turret in self.turrets:
            if turret.present is None:
                blockers.append(f"Не подтверждено наличие револьвера {turret.turret_id}.")
            if turret.present is True:
                if turret.station_count is None:
                    blockers.append(
                        f"Не указано число позиций револьвера {turret.turret_id}."
                    )
                if turret.orientation_vector is None:
                    blockers.append(
                        f"Не задана ориентация револьвера {turret.turret_id}."
                    )
                if turret.driven_tool_supported is None:
                    blockers.append(
                        f"Не подтверждена поддержка приводного инструмента "
                        f"револьвером {turret.turret_id}."
                    )

        if self.options_inventory_confirmed is not True:
            blockers.append("Подтвердите список установленных опций станка.")

        status = "incomplete" if blockers else "configured_not_verified"
        return ReadinessAssessment(
            status=status,
            blocking_reasons=tuple(blockers),
            nc_export_allowed=False,
        )

    def to_record(self) -> dict[str, Any]:
        self.validate()
        return {
            "machine_id": self.machine_id,
            "manufacturer": self.manufacturer,
            "family": self.family,
            "model": self.model,
            "model_variant": self.model_variant,
            "controller_family": self.controller_family,
            "controller_revision": self.controller_revision,
            "installed_options": list(self.installed_options),
            "axes": [
                {
                    "axis_id": axis.axis_id,
                    "axis_letter": axis.axis_letter,
                    "kind": axis.kind,
                    "direction_vector": list(axis.direction_vector) if axis.direction_vector is not None else None,
                    "minimum": axis.minimum,
                    "maximum": axis.maximum,
                    "installed": axis.installed,
                    "enabled": axis.enabled,
                    "rotary_center_mm": list(axis.rotary_center_mm) if axis.rotary_center_mm is not None else None,
                }
                for axis in self.axes
            ],
            "spindles": [
                {
                    "spindle_id": spindle.spindle_id,
                    "role": spindle.role,
                    "present": spindle.present,
                    "orientation_vector": list(spindle.orientation_vector) if spindle.orientation_vector is not None else None,
                    "minimum_rpm": spindle.minimum_rpm,
                    "maximum_rpm": spindle.maximum_rpm,
                    "synchronization_supported": spindle.synchronization_supported,
                }
                for spindle in self.spindles
            ],
            "turrets": [
                {
                    "turret_id": turret.turret_id,
                    "turret_type": turret.turret_type,
                    "present": turret.present,
                    "station_count": turret.station_count,
                    "orientation_vector": list(turret.orientation_vector) if turret.orientation_vector is not None else None,
                    "driven_tool_supported": turret.driven_tool_supported,
                    "indexing_axis_id": turret.indexing_axis_id,
                }
                for turret in self.turrets
            ],
            "axis_inventory_confirmed": self.axis_inventory_confirmed,
            "spindle_inventory_confirmed": self.spindle_inventory_confirmed,
            "turret_inventory_confirmed": self.turret_inventory_confirmed,
            "options_inventory_confirmed": self.options_inventory_confirmed,
            "reference_notes": self.reference_notes,
        }

    @classmethod
    def from_record(cls, record: Any) -> "MachineConfiguration":
        if not isinstance(record, dict):
            raise ValueError("Machine configuration record must be an object.")
        try:
            axes = tuple(
                AxisDefinition(
                    axis_id=item["axis_id"],
                    axis_letter=item["axis_letter"],
                    kind=item["kind"],
                    direction_vector=tuple(item["direction_vector"]) if item.get("direction_vector") is not None else None,
                    minimum=item.get("minimum"),
                    maximum=item.get("maximum"),
                    installed=item.get("installed"),
                    enabled=item.get("enabled"),
                    rotary_center_mm=tuple(item["rotary_center_mm"]) if item.get("rotary_center_mm") is not None else None,
                )
                for item in record.get("axes", [])
            )
            spindles = tuple(
                SpindleDefinition(
                    spindle_id=item["spindle_id"],
                    role=item["role"],
                    present=item.get("present"),
                    orientation_vector=tuple(item["orientation_vector"]) if item.get("orientation_vector") is not None else None,
                    minimum_rpm=item.get("minimum_rpm"),
                    maximum_rpm=item.get("maximum_rpm"),
                    synchronization_supported=item.get("synchronization_supported"),
                )
                for item in record.get("spindles", [])
            )
            turrets = tuple(
                TurretDefinition(
                    turret_id=item["turret_id"],
                    turret_type=item.get("turret_type", ""),
                    present=item.get("present"),
                    station_count=item.get("station_count"),
                    orientation_vector=tuple(item["orientation_vector"]) if item.get("orientation_vector") is not None else None,
                    driven_tool_supported=item.get("driven_tool_supported"),
                    indexing_axis_id=item.get("indexing_axis_id"),
                )
                for item in record.get("turrets", [])
            )
            result = cls(
                machine_id=record["machine_id"],
                manufacturer=record.get("manufacturer", ""),
                family=record.get("family", ""),
                model=record.get("model", ""),
                model_variant=record.get("model_variant", ""),
                controller_family=record.get("controller_family", ""),
                controller_revision=record.get("controller_revision", ""),
                installed_options=tuple(record.get("installed_options", [])),
                axes=axes,
                spindles=spindles,
                turrets=turrets,
                axis_inventory_confirmed=record.get("axis_inventory_confirmed"),
                spindle_inventory_confirmed=record.get("spindle_inventory_confirmed"),
                turret_inventory_confirmed=record.get("turret_inventory_confirmed"),
                options_inventory_confirmed=record.get("options_inventory_confirmed"),
                reference_notes=record.get("reference_notes", ""),
            )
        except (KeyError, TypeError) as exc:
            raise ValueError(f"Machine configuration record is incomplete: {exc}") from exc
        result.validate()
        return result


@dataclass(frozen=True)
class ReadinessAssessment:
    status: str
    blocking_reasons: tuple[str, ...]
    nc_export_allowed: bool = False

    @property
    def is_complete(self) -> bool:
        return self.status == "configured_not_verified"
