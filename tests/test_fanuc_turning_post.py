from dataclasses import replace
from types import SimpleNamespace

import pytest

from zentrix_cam.cam_library import MACHINE_LIBRARY
from zentrix_cam.cam_setup import create_stock, get_wcs_origin
from zentrix_cam.turning_operations import (
    generate_od_roughing_preview, generate_facing_turning_preview,
    generate_id_boring_preview,
    generate_od_grooving_preview, generate_od_threading_preview, generate_od_taper_preview, generate_od_parting_preview,
)
from zentrix_cam.fanuc_turning_post import (
    FanucTurningPostConfig,
    generate_fanuc_turning_program,
)


def sample_turning():
    model = SimpleNamespace(
        n_points=8,
        bounds=(-10.0, 10.0, -10.0, 10.0, 0.0, 40.0),
    )
    stock = create_stock(model, kind="cylinder", allowance=2.0)
    path = generate_od_roughing_preview(
        stock,
        target_diameter_mm=30.0,
        radial_depth_per_pass_mm=0.5,
        feed_rate_mm_min=180.0,
        rapid_rate_mm_min=6000.0,
        safe_clearance_mm=5.0,
        max_feed_mm_min=3000.0,
        spindle_rpm=900,
        max_spindle_rpm=4000,
    )
    origin = get_wcs_origin(stock, mode="bottom_center")
    return path, stock, origin


def make_program(config=FanucTurningPostConfig(), *, machine=None, origin=None, path=None, stock=None):
    sample_path, sample_stock, sample_origin = sample_turning()
    return generate_fanuc_turning_program(
        path or sample_path,
        machine or MACHINE_LIBRARY["lathe"],
        stock or sample_stock,
        origin if origin is not None else sample_origin,
        config,
    )


def test_turning_post_outputs_diameter_x_and_fanuc_lathe_modes():
    program = make_program()
    assert program.startswith("%\nO1000\n")
    assert "G21 G18 G90 G40 G80 G98\nG54\n" in program
    assert "G50 S4000" in program
    assert "T0101" in program
    assert "G97 S1000 M03" in program
    assert "G01 Z" in program and "F180" in program
    assert "X30" in program
    assert "(X OUTPUT IS DIAMETER; Z IS RELATIVE TO G54)" in program
    assert "M00" in program
    assert program.endswith("M05\nM30\n%\n")
    assert "G43" not in program and "G17" not in program and "G94" not in program


def test_turning_post_uses_operation_rpm_and_configured_tool_offset():
    program = make_program(
        FanucTurningPostConfig(
            program_number=4321,
            tool_number=7,
            geometry_offset_number=8,
            spindle_rpm=1250,
        )
    )
    assert "O4321" in program
    assert "T0708" in program
    assert "G97 S1250 M03" in program


@pytest.mark.parametrize(
    "config",
    [
        FanucTurningPostConfig(program_number=0),
        FanucTurningPostConfig(program_number=10000),
        FanucTurningPostConfig(tool_number=0),
        FanucTurningPostConfig(geometry_offset_number=100),
        FanucTurningPostConfig(spindle_rpm=5000),
        FanucTurningPostConfig(work_offset="G55"),
    ],
)
def test_turning_post_rejects_invalid_post_configuration(config):
    with pytest.raises(ValueError):
        make_program(config)


def test_turning_post_rejects_wrong_machine_and_stock():
    path, stock, origin = sample_turning()
    with pytest.raises(ValueError, match="токарного станка"):
        make_program(machine=MACHINE_LIBRARY["mill"])
    block = create_stock(
        SimpleNamespace(n_points=8, bounds=(-10, 10, -10, 10, 0, 40)),
        kind="block",
        allowance=2.0,
    )
    with pytest.raises(ValueError, match="цилиндрическая"):
        make_program(stock=block)


def test_turning_post_requires_spindle_centre_wcs():
    path, stock, origin = sample_turning()
    with pytest.raises(ValueError, match="осью шпинделя"):
        make_program(origin=(origin[0] + 1.0, origin[1], origin[2]))


def test_turning_post_rejects_diagonal_rapid_and_disconnected_paths():
    path, stock, origin = sample_turning()
    first = path.moves[0]
    diagonal = replace(first, end=(first.end[0] + 1.0, first.end[1], first.end[2] + 1.0))
    broken = replace(path, moves=(diagonal, *path.moves[1:]))
    with pytest.raises(ValueError, match="отдельные осевые"):
        make_program(path=broken)

    disconnected = replace(
        path,
        moves=(path.moves[0], replace(path.moves[1], start=(999.0, 0.0, 999.0)), *path.moves[2:]),
    )
    with pytest.raises(ValueError, match="разрыв"):
        make_program(path=disconnected)


def test_turning_post_rejects_feed_above_machine_limit():
    path, stock, origin = sample_turning()
    first_cut_index = next(i for i, move in enumerate(path.moves) if move.motion == "cut")
    moves = list(path.moves)
    moves[first_cut_index] = replace(moves[first_cut_index], feed_rate_mm_min=99999.0)
    bad_path = replace(path, moves=tuple(moves))
    with pytest.raises(ValueError, match="ограничение токарного станка"):
        make_program(path=bad_path)


@pytest.mark.parametrize("invalid_coordinate", [10**400])
def test_turning_post_rejects_coordinate_overflow(invalid_coordinate):
    path, _stock, _origin = sample_turning()
    moves = list(path.moves)
    moves[0] = replace(
        moves[0],
        start=(invalid_coordinate, moves[0].start[1], moves[0].start[2]),
    )
    bad_path = replace(path, moves=tuple(moves))
    with pytest.raises(ValueError, match="координаты должны быть числовыми"):
        make_program(path=bad_path)


def test_turning_post_rejects_feed_overflow():
    path, _stock, _origin = sample_turning()
    moves = list(path.moves)
    cut_index = next(i for i, move in enumerate(moves) if move.motion == "cut")
    moves[cut_index] = replace(moves[cut_index], feed_rate_mm_min=10**400)
    bad_path = replace(path, moves=tuple(moves))
    with pytest.raises(ValueError, match="Подача траектории"):
        make_program(path=bad_path)


def sample_facing(face="front", allowance=2.0):
    model = SimpleNamespace(n_points=8, bounds=(-10.0, 10.0, -10.0, 10.0, 0.0, 40.0))
    stock = create_stock(model, kind="cylinder", allowance=allowance)
    path = generate_facing_turning_preview(
        stock, face=face, feed_rate_mm_min=180.0, rapid_rate_mm_min=6000.0,
        safe_clearance_mm=5.0, max_feed_mm_min=3000.0,
        spindle_rpm=900, max_spindle_rpm=4000,
    )
    return path, stock, get_wcs_origin(stock, mode="bottom_center")


def test_facing_preview_creates_radial_cut_at_selected_cad_face():
    for face, expected_z in (("front", 0.0), ("back", 40.0)):
        path, stock, _origin = sample_facing(face)
        cut = [move for move in path.moves if move.motion == "cut"]
        assert len(cut) == 1
        assert cut[0].start[2] == pytest.approx(expected_z)
        assert cut[0].end[2] == pytest.approx(expected_z)
        assert cut[0].end[0] < cut[0].start[0]
        assert cut[0].end[0] > stock.center[0]
        assert path.estimated_time_seconds > 0


def test_facing_preview_rejects_invalid_face_and_tool_limits():
    path, stock, _origin = sample_facing()
    with pytest.raises(ValueError, match="front или back"):
        generate_facing_turning_preview(
            stock, face="side", feed_rate_mm_min=180.0, rapid_rate_mm_min=6000.0,
            safe_clearance_mm=5.0, max_feed_mm_min=3000.0,
            spindle_rpm=900, max_spindle_rpm=4000,
        )
    with pytest.raises(ValueError, match="ограничение станка"):
        generate_facing_turning_preview(
            stock, feed_rate_mm_min=3001.0, rapid_rate_mm_min=6000.0,
            safe_clearance_mm=5.0, max_feed_mm_min=3000.0,
            spindle_rpm=900, max_spindle_rpm=4000,
        )


def test_turning_post_outputs_facing_x_feed_for_front_and_back_faces():
    for face in ("front", "back"):
        path, stock, origin = sample_facing(face)
        program = generate_fanuc_turning_program(
            path, MACHINE_LIBRARY["lathe"], stock, origin,
            FanucTurningPostConfig(operation_mode="turning_facing", spindle_rpm=900),
        )
        assert "G01 X" in program
        assert "G01 Z" not in program
        assert "F180" in program


def test_turning_post_rejects_facing_path_in_od_mode():
    path, stock, origin = sample_facing()
    with pytest.raises(ValueError, match="OD-резание"):
        generate_fanuc_turning_program(
            path, MACHINE_LIBRARY["lathe"], stock, origin,
            FanucTurningPostConfig(operation_mode="turning_od", spindle_rpm=900),
        )


def test_turning_post_rejects_facing_cut_inside_stock_or_wrong_face_plane():
    path, stock, origin = sample_facing()
    moves = list(path.moves)
    cut_index = next(i for i, move in enumerate(moves) if move.motion == "cut")
    cut = moves[cut_index]
    inside_start = (
        stock.center[0] + stock.dimensions[0] / 2 - 0.1,
        cut.start[1],
        cut.start[2],
    )
    radial_entry = replace(moves[0], start=moves[0].end, end=inside_start)
    moves = (moves[0], radial_entry, replace(cut, start=inside_start), *moves[cut_index + 1:])
    inside = replace(path, moves=tuple(moves))
    with pytest.raises(ValueError, match="снаружи радиального габарита"):
        generate_fanuc_turning_program(
            inside, MACHINE_LIBRARY["lathe"], stock, origin,
            FanucTurningPostConfig(operation_mode="turning_facing", spindle_rpm=900),
        )

    wrong_face_moves = tuple(
        replace(
            move,
            start=(move.start[0], move.start[1], move.start[2] + 10.0),
            end=(move.end[0], move.end[1], move.end[2] + 10.0),
        )
        for move in path.moves
    )
    wrong_face = replace(path, moves=wrong_face_moves)
    with pytest.raises(ValueError, match="(?i)плоскость торцевания"):
        generate_fanuc_turning_program(
            wrong_face, MACHINE_LIBRARY["lathe"], stock, origin,
            FanucTurningPostConfig(operation_mode="turning_facing", spindle_rpm=900),
        )


def sample_id_boring(**overrides):
    model = SimpleNamespace(n_points=8, bounds=(-10.0, 10.0, -10.0, 10.0, 0.0, 40.0))
    stock = create_stock(model, kind="cylinder", allowance=2.0)
    parameters = dict(
        initial_bore_diameter_mm=8.0, target_bore_diameter_mm=12.0,
        bore_depth_mm=30.0, boring_bar_width_mm=6.0, feed_rate_mm_min=180.0,
        rapid_rate_mm_min=6000.0, safe_clearance_mm=5.0, max_feed_mm_min=3000.0,
        spindle_rpm=900, max_spindle_rpm=4000,
    )
    parameters.update(overrides)
    path = generate_id_boring_preview(stock, **parameters)
    return path, stock, get_wcs_origin(stock, mode="bottom_center")


def test_turning_post_outputs_id_boring_and_requires_initial_bore():
    path, stock, origin = sample_id_boring()
    with pytest.raises(ValueError, match="(?i)исходный диаметр"):
        generate_fanuc_turning_program(path, MACHINE_LIBRARY["lathe"], stock, origin,
            FanucTurningPostConfig(operation_mode="turning_id", spindle_rpm=900))
    program = generate_fanuc_turning_program(path, MACHINE_LIBRARY["lathe"], stock, origin,
        FanucTurningPostConfig(operation_mode="turning_id", spindle_rpm=900,
            initial_bore_diameter_mm=8.0))
    # G54 is placed at the stock-envelope bottom (Z=-2), so the CAD
    # front face at Z=0 is output as Z2 and the 30 mm cut ends at Z32.
    assert "G01 X12 F180" in program
    assert "G01 Z32 F180" in program
    assert "X12" in program


def test_turning_post_outputs_separate_id_finish_feed():
    path, stock, origin = sample_id_boring(
        finish_allowance_mm=0.25,
        finish_feed_rate_mm_min=90.0,
    )
    program = generate_fanuc_turning_program(
        path, MACHINE_LIBRARY["lathe"], stock, origin,
        FanucTurningPostConfig(
            operation_mode="turning_id",
            spindle_rpm=900,
            initial_bore_diameter_mm=8.0,
        ),
    )
    assert "G01 X12 F90" in program
    assert "G01 Z32 F90" in program
    assert "G01 X11.5 F180" in program
    assert "G01 Z32 F90" in program


@pytest.mark.parametrize("invalid_diameter", [True, False, 0, -1.0, float("nan"), float("inf"), "8", 10**400])
def test_turning_post_rejects_invalid_initial_bore_diameter(invalid_diameter):
    path, stock, origin = sample_id_boring()
    with pytest.raises(ValueError, match="положительным конечным числом"):
        generate_fanuc_turning_program(
            path, MACHINE_LIBRARY["lathe"], stock, origin,
            FanucTurningPostConfig(
                operation_mode="turning_id",
                spindle_rpm=900,
                initial_bore_diameter_mm=invalid_diameter,
            ),
        )


def test_turning_post_rejects_id_rapid_entry_at_cut_radius():
    path, stock, origin = sample_id_boring()
    moves = list(path.moves)
    # A rapid radial move toward the enlarged cutting radius before feeding
    # would carry the boring bar through uncut material.
    unsafe_entry = (moves[1].end[0], moves[0].start[1], moves[0].start[2])
    moves[0] = replace(moves[0], end=unsafe_entry)
    moves[1] = replace(moves[1], start=unsafe_entry)
    bad_path = replace(path, moves=tuple(moves))
    with pytest.raises(ValueError, match="ID-быстрый радиальный отвод"):
        generate_fanuc_turning_program(
            bad_path, MACHINE_LIBRARY["lathe"], stock, origin,
            FanucTurningPostConfig(
                operation_mode="turning_id", spindle_rpm=900,
                initial_bore_diameter_mm=8.0,
            ),
        )


def test_turning_post_rejects_id_cut_inside_initial_bore():
    path, stock, origin = sample_id_boring()
    with pytest.raises(ValueError, match="выходить из существующего отверстия"):
        generate_fanuc_turning_program(
            path, MACHINE_LIBRARY["lathe"], stock, origin,
            FanucTurningPostConfig(
                operation_mode="turning_id", spindle_rpm=900,
                initial_bore_diameter_mm=14.0,
            ),
        )


def test_turning_sequence_combines_same_tool_operations_with_safe_retracts():
    from zentrix_cam.fanuc_turning_post import generate_fanuc_turning_sequence_program

    front, stock, origin = sample_facing("front", allowance=10.0)
    back, _stock, _origin = sample_facing("back", allowance=10.0)
    config = FanucTurningPostConfig(
        operation_mode="turning_facing",
        program_number=2468,
        tool_number=3,
        geometry_offset_number=4,
        spindle_rpm=900,
    )

    program = generate_fanuc_turning_sequence_program(
        [(front, config), (back, config)],
        MACHINE_LIBRARY["lathe"],
        stock,
        origin,
    )

    assert program.startswith("%\nO2468\n")
    assert program.count("T0304") == 2
    assert program.count("G97 S900 M03") == 2
    assert program.count("M30") == 1
    assert program.rstrip().endswith("%")
    lines = program.splitlines()
    transition_m05 = lines.index("M05")
    safe_z = float(lines[transition_m05 + 1].split("Z", 1)[1])
    safe_x = float(lines[transition_m05 + 2].split("X", 1)[1])
    assert safe_z < stock.bounds[4] - origin[2]
    assert safe_x == pytest.approx(stock.dimensions[0] + 10.0, abs=0.001)
    tool_change = next(i for i, line in enumerate(lines) if i > transition_m05 and line == "T0304")
    assert tool_change > transition_m05 + 2
    assert "(ORDERED TURNING PREVIEWS - ONE SHARED TOOL AND OFFSET)" in program
    assert "(STOCK-ENVELOPE RETRACTS ONLY; VERIFY CHUCK, JAWS AND MACHINE TRAVEL)" in program
    assert "(FULL SEQUENCE COLLISION CHECK NOT PERFORMED)" in program
    assert "(VERIFY COMPLETE PROGRAM IN MACHINE-SPECIFIC SIMULATOR BEFORE USE)" in program


def test_turning_sequence_rejects_mixed_tool_offsets_and_empty_input():
    from zentrix_cam.fanuc_turning_post import generate_fanuc_turning_sequence_program

    front, stock, origin = sample_facing("front")
    back, _stock, _origin = sample_facing("back")
    first = FanucTurningPostConfig(
        operation_mode="turning_facing", tool_number=1,
        geometry_offset_number=1, spindle_rpm=900,
    )
    second = replace(first, tool_number=2)

    with pytest.raises(ValueError, match="один общий tool_number"):
        generate_fanuc_turning_sequence_program(
            [(front, first), (back, second)],
            MACHINE_LIBRARY["lathe"], stock, origin,
        )
    with pytest.raises(ValueError, match="хотя бы одна операция"):
        generate_fanuc_turning_sequence_program(
            [], MACHINE_LIBRARY["lathe"], stock, origin,
        )


def test_id_sequence_retracts_from_bore_to_outside_stock_before_next_operation():
    from zentrix_cam.fanuc_turning_post import generate_fanuc_turning_sequence_program

    path, stock, origin = sample_id_boring()
    config = FanucTurningPostConfig(
        operation_mode="turning_id",
        program_number=2469,
        tool_number=4,
        geometry_offset_number=4,
        spindle_rpm=900,
        initial_bore_diameter_mm=8.0,
    )
    program = generate_fanuc_turning_sequence_program(
        [(path, config), (path, config)],
        MACHINE_LIBRARY["lathe"],
        stock,
        origin,
    )
    lines = program.splitlines()
    transition_m05 = lines.index("M05")
    safe_z = float(lines[transition_m05 + 1].split("Z", 1)[1])
    safe_x = float(lines[transition_m05 + 2].split("X", 1)[1])
    assert safe_z < stock.bounds[4] - origin[2]
    assert safe_x > stock.dimensions[0]
    tool_check = next(i for i, line in enumerate(lines) if i > transition_m05 and line == "T0404")
    assert tool_check > transition_m05 + 2


@pytest.mark.parametrize(
    "point",
    [
        (True, 0.0, 0.0),
        (0.0, "1.0", 0.0),
    ],
)
def test_turning_post_rejects_boolean_and_text_coordinates(point):
    from zentrix_cam.fanuc_turning_post import _finite_point

    with pytest.raises(ValueError, match="координаты"):
        _finite_point(point, "Некорректная точка")


def test_turning_post_rejects_non_string_operation_mode():
    with pytest.raises(ValueError):
        make_program(FanucTurningPostConfig(operation_mode=[]))


def sample_grooving(radial_depth_per_pass_mm=0.5):
    model = SimpleNamespace(
        n_points=8,
        bounds=(-10.0, 10.0, -10.0, 10.0, 0.0, 40.0),
    )
    stock = create_stock(model, kind="cylinder", allowance=2.0)
    path = generate_od_grooving_preview(
        stock,
        target_diameter_mm=stock.dimensions[0] - 2.0 * stock.allowance + 1.0,
        groove_start_from_front_mm=5.0,
        groove_width_mm=3.0,
        radial_depth_per_pass_mm=radial_depth_per_pass_mm,
        feed_rate_mm_min=180.0,
        rapid_rate_mm_min=6000.0,
        safe_clearance_mm=5.0,
        max_feed_mm_min=3000.0,
        spindle_rpm=900,
        max_spindle_rpm=4000,
    )
    return path, stock, get_wcs_origin(stock, mode="bottom_center")


def grooving_config(**overrides):
    values = dict(
        operation_mode="turning_grooving",
        spindle_rpm=900,
        groove_start_from_front_mm=5.0,
        groove_width_mm=3.0,
        grooving_insert_width_mm=3.0,
        g75_input_increment_mm=0.001,
        g75_return_mm=0.5,
    )
    values.update(overrides)
    return FanucTurningPostConfig(**values)


def test_turning_post_outputs_single_od_groove_as_g75_with_integer_p():
    path, stock, origin = sample_grooving()
    program = generate_fanuc_turning_program(
        path, MACHINE_LIBRARY["lathe"], stock, origin, grooving_config(),
    )
    assert "G75 R0.5" in program
    assert f"G75 X{(stock.dimensions[0] - 2.0 * stock.allowance + 1.0):.3f} P500 F180" in program
    assert "(A SEPARATE G75 CYCLE IS EMITTED AT EACH CONFIGURED Z POSITION; Z/Q OMITTED)" in program
    assert "G01 X" not in program
    assert program.endswith("M05\nM30\n%\n")


def test_g75_requires_explicit_controller_increment_and_matching_insert_width():
    path, stock, origin = sample_grooving()
    with pytest.raises(ValueError, match="шаг ввода оси CNC"):
        generate_fanuc_turning_program(
            path, MACHINE_LIBRARY["lathe"], stock, origin,
            grooving_config(g75_input_increment_mm=None),
        )
    with pytest.raises(ValueError, match="не совпадает"):
        generate_fanuc_turning_program(
            path, MACHINE_LIBRARY["lathe"], stock, origin,
            grooving_config(grooving_insert_width_mm=4.0),
        )


def test_g75_rejects_depth_not_representable_in_controller_increment():
    path, stock, origin = sample_grooving(radial_depth_per_pass_mm=0.22)
    with pytest.raises(ValueError, match="не кратна выбранному шагу ввода"):
        generate_fanuc_turning_program(
            path, MACHINE_LIBRARY["lathe"], stock, origin,
            grooving_config(g75_input_increment_mm=0.001),
        )


def test_g75_rejects_axial_groove_band_mismatch_and_unsafe_moves():
    path, stock, origin = sample_grooving()
    with pytest.raises(ValueError, match="выходит за осевую длину"):
        generate_fanuc_turning_program(
            path, MACHINE_LIBRARY["lathe"], stock, origin,
            grooving_config(groove_start_from_front_mm=39.0, groove_width_mm=3.0),
        )
    cut_index = next(i for i, move in enumerate(path.moves) if move.motion == "cut")
    moves = list(path.moves)
    cut = moves[cut_index]
    moves[cut_index] = replace(
        cut,
        end=(cut.start[0] + 0.1, cut.end[1], cut.end[2]),
    )
    bad_path = replace(path, moves=tuple(moves))
    with pytest.raises(ValueError, match="радиальное врезание"):
        generate_fanuc_turning_program(
            bad_path, MACHINE_LIBRARY["lathe"], stock, origin, grooving_config(),
        )


def test_g75_supports_ordered_same_tool_turning_sequence():
    from zentrix_cam.fanuc_turning_post import generate_fanuc_turning_sequence_program

    groove, stock, origin = sample_grooving()
    facing, _stock, _origin = sample_facing("front", allowance=2.0)
    groove_config = grooving_config(
        program_number=2467, tool_number=3, geometry_offset_number=4,
    )
    facing_config = FanucTurningPostConfig(
        operation_mode="turning_facing", program_number=2467,
        tool_number=3, geometry_offset_number=4, spindle_rpm=900,
    )
    program = generate_fanuc_turning_sequence_program(
        [(facing, facing_config), (groove, groove_config)],
        MACHINE_LIBRARY["lathe"], stock, origin,
    )
    assert program.count(f"G75 X{(stock.dimensions[0] - 2.0 * stock.allowance + 1.0):.3f} P500 F180") == 1
    assert program.count("M30") == 1
    assert program.count("T0304") == 2




def _multi_grooving_fixture(groove_count=3, groove_pitch_mm=10.0):
    model = SimpleNamespace(
        n_points=8,
        bounds=(-10.0, 10.0, -10.0, 10.0, 0.0, 40.0),
    )
    stock = create_stock(model, kind="cylinder", allowance=2.0)
    path = generate_od_grooving_preview(
        stock,
        target_diameter_mm=stock.dimensions[0] - 2.0 * stock.allowance + 1.0,
        groove_start_from_front_mm=5.0,
        groove_width_mm=3.0,
        groove_count=groove_count,
        groove_pitch_mm=groove_pitch_mm,
        radial_depth_per_pass_mm=0.5,
        feed_rate_mm_min=180.0,
        rapid_rate_mm_min=6000.0,
        safe_clearance_mm=5.0,
        max_feed_mm_min=3000.0,
        spindle_rpm=900,
        max_spindle_rpm=4000,
    )
    return path, stock, get_wcs_origin(stock, mode="bottom_center")


def test_turning_post_outputs_multiple_g75_cycles_for_ordered_groove_positions():
    path, stock, origin = _multi_grooving_fixture()
    config = grooving_config(groove_count=3, groove_pitch_mm=10.0)
    program = generate_fanuc_turning_program(
        path, MACHINE_LIBRARY["lathe"], stock, origin, config,
    )

    lines = program.splitlines()
    g75_cycles = [line for line in lines if line.startswith("G75 X")]
    groove_z_moves = [
        line for line in lines
        if line.startswith("G00 Z") and line != lines[-2]
    ]
    assert len(g75_cycles) == 3
    assert program.count("G75 R0.5") == 3
    assert len(set(groove_z_moves)) >= 3
    assert "(MULTI-POSITION OD GROOVING" in program
    assert all("P500 F180" in line for line in g75_cycles)
    assert program.endswith("M05\nM30\n%\n")


def test_g75_rejects_pattern_count_mismatch_and_overlapping_pitch():
    path, stock, origin = _multi_grooving_fixture(groove_count=3)
    with pytest.raises(ValueError, match="Количество позиций G75"):
        generate_fanuc_turning_program(
            path, MACHINE_LIBRARY["lathe"], stock, origin,
            grooving_config(groove_count=True),
        )
    with pytest.raises(ValueError, match="больше ширины канавки"):
        generate_fanuc_turning_program(
            path, MACHINE_LIBRARY["lathe"], stock, origin,
            grooving_config(groove_count=2, groove_pitch_mm=2.0),
        )


def test_g75_rejects_toolpath_missing_one_configured_groove_position():
    path, stock, origin = sample_grooving()
    with pytest.raises(ValueError, match="осевых групп проходов"):
        generate_fanuc_turning_program(
            path, MACHINE_LIBRARY["lathe"], stock, origin,
            grooving_config(groove_count=2, groove_pitch_mm=8.0),
        )


def sample_external_thread():
    model = SimpleNamespace(
        n_points=4,
        bounds=(-10.0, 10.0, -10.0, 10.0, 0.0, 40.0),
        points=((10.0, 0.0, 0.0), (0.0, 10.0, 0.0),
                (-10.0, 0.0, 0.0), (0.0, -10.0, 0.0)),
    )
    stock = create_stock(model, kind="cylinder", allowance=2.0)
    path = generate_od_threading_preview(
        stock, major_diameter_mm=20.0, thread_pitch_mm=1.5, thread_length_mm=20.0,
        radial_depth_per_pass_mm=0.5, thread_min_cut_depth_mm=0.05, finishing_passes=2,
        feed_rate_mm_min=180.0, rapid_rate_mm_min=6000.0, safe_clearance_mm=5.0,
        max_feed_mm_min=3000.0, spindle_rpm=900, max_spindle_rpm=4000,
    )
    return path, stock, get_wcs_origin(stock, mode="bottom_center")


def external_thread_config(**overrides):
    values = dict(
        operation_mode="turning_threading", spindle_rpm=900,
        thread_major_diameter_mm=20.0, thread_pitch_mm=1.5,
        thread_length_mm=20.0, thread_min_cut_depth_mm=0.05,
        g76_input_increment_mm=0.001, thread_finishing_passes=2,
    )
    values.update(overrides)
    return FanucTurningPostConfig(**values)


def test_fanuc_post_outputs_generic_two_block_g76_for_external_iso_thread():
    path, stock, origin = sample_external_thread()
    program = generate_fanuc_turning_program(
        path, MACHINE_LIBRARY["lathe"], stock, origin, external_thread_config(),
    )
    assert "GENERIC FANUC TWO-BLOCK G76 THREADING PREVIEW" in program
    assert "(ISO METRIC EXTERNAL THREAD 60 DEG - NOT MACHINE VERIFIED)" in program
    assert "G76 P020060 Q50 R0" in program
    assert "G76 X18.16 Z22 R0 P920 Q500 F1.5" in program
    assert "G01 Z22 F180" in program
    assert program.endswith("M05\nM30\n%\n")


def test_g76_requires_explicit_input_increment_and_representable_cut_depth():
    path, stock, origin = sample_external_thread()
    with pytest.raises(ValueError, match="шаг ввода CNC"):
        generate_fanuc_turning_program(
            path, MACHINE_LIBRARY["lathe"], stock, origin,
            external_thread_config(g76_input_increment_mm=None),
        )
    with pytest.raises(ValueError, match="не представимы"):
        generate_fanuc_turning_program(
            path, MACHINE_LIBRARY["lathe"], stock, origin,
            external_thread_config(thread_min_cut_depth_mm=0.0001, g76_input_increment_mm=0.001),
        )


def test_g76_rejects_wrong_nominal_diameter_and_length():
    path, stock, origin = sample_external_thread()
    with pytest.raises(ValueError, match="диаметр резьбы"):
        generate_fanuc_turning_program(
            path, MACHINE_LIBRARY["lathe"], stock, origin,
            external_thread_config(thread_major_diameter_mm=21.0),
        )
    with pytest.raises(ValueError, match="Длина G76"):
        generate_fanuc_turning_program(
            path, MACHINE_LIBRARY["lathe"], stock, origin,
            external_thread_config(thread_length_mm=41.0),
        )


def sample_taper():
    model = SimpleNamespace(
        n_points=4,
        bounds=(-10.0, 10.0, -10.0, 10.0, 0.0, 40.0),
        points=((10.0, 0.0, 0.0), (0.0, 10.0, 0.0),
                (-10.0, 0.0, 0.0), (0.0, -10.0, 0.0)),
    )
    stock = create_stock(model, kind="cylinder", allowance=2.0)
    path = generate_od_taper_preview(
        stock, start_diameter_mm=22.5, end_diameter_mm=21.5,
        radial_depth_per_pass_mm=0.5, feed_rate_mm_min=180.0,
        rapid_rate_mm_min=6000.0, safe_clearance_mm=5.0,
        max_feed_mm_min=3000.0, spindle_rpm=900, max_spindle_rpm=4000,
    )
    return path, stock, get_wcs_origin(stock, mode="bottom_center")


def test_fanuc_post_emits_diagonal_g01_xz_for_external_taper():
    path, stock, origin = sample_taper()
    program = generate_fanuc_turning_program(
        path, MACHINE_LIBRARY["lathe"], stock, origin,
        FanucTurningPostConfig(
            operation_mode="turning_taper", spindle_rpm=900,
            taper_start_diameter_mm=22.5, taper_end_diameter_mm=21.5,
        ),
    )
    diagonal = [line for line in program.splitlines() if line.startswith("G01 X") and " Z" in line]
    assert len(diagonal) == 3
    assert diagonal[-1] == "G01 X21.5 Z42 F180"
    assert "(EXTERNAL OD TAPER - DIAGONAL G01 X/Z PASSES OVER FULL CAD LENGTH)" in program
    assert program.endswith("M05\nM30\n%\n")


def test_fanuc_taper_post_rejects_mismatched_profile_and_interior_rapid_moves():
    path, stock, origin = sample_taper()
    config = FanucTurningPostConfig(
        operation_mode="turning_taper", spindle_rpm=900,
        taper_start_diameter_mm=22.5, taper_end_diameter_mm=22.0,
    )
    with pytest.raises(ValueError, match="профилем конуса"):
        generate_fanuc_turning_program(path, MACHINE_LIBRARY["lathe"], stock, origin, config)
    bad_moves = list(path.moves)
    bad_moves[0] = replace(
        bad_moves[0],
        end=(bad_moves[0].end[0], bad_moves[0].end[1], 5.0),
    )
    bad_moves[1] = replace(
        bad_moves[1],
        motion="rapid",
        start=(bad_moves[1].start[0], bad_moves[1].start[1], 5.0),
        end=(bad_moves[1].end[0], bad_moves[1].end[1], 5.0),
    )
    bad_path = replace(path, moves=tuple(bad_moves))
    with pytest.raises(ValueError, match="торцах CAD-модели"):
        generate_fanuc_turning_program(
            bad_path, MACHINE_LIBRARY["lathe"], stock, origin,
            FanucTurningPostConfig(
                operation_mode="turning_taper", spindle_rpm=900,
                taper_start_diameter_mm=22.5, taper_end_diameter_mm=21.5,
            ),
        )


def test_fanuc_post_accepts_rising_external_taper_with_air_passes_at_rear_face():
    _path, stock, origin = sample_taper()
    path = generate_od_taper_preview(
        stock, start_diameter_mm=21.5, end_diameter_mm=22.5,
        radial_depth_per_pass_mm=0.5, feed_rate_mm_min=180.0,
        rapid_rate_mm_min=6000.0, safe_clearance_mm=5.0,
        max_feed_mm_min=3000.0, spindle_rpm=900, max_spindle_rpm=4000,
    )
    program = generate_fanuc_turning_program(
        path, MACHINE_LIBRARY["lathe"], stock, origin,
        FanucTurningPostConfig(
            operation_mode="turning_taper", spindle_rpm=900,
            taper_start_diameter_mm=21.5, taper_end_diameter_mm=22.5,
        ),
    )
    diagonal = [line for line in program.splitlines() if line.startswith("G01 X") and " Z" in line]
    assert len(diagonal) == 3
    assert diagonal[-1] == "G01 X22.5 Z42 F180"


def test_fanuc_post_accepts_steep_taper_with_small_clearance_and_rear_air_passes():
    _path, stock, origin = sample_taper()
    path = generate_od_taper_preview(
        stock, start_diameter_mm=21.0, end_diameter_mm=23.8,
        radial_depth_per_pass_mm=0.5, feed_rate_mm_min=180.0,
        rapid_rate_mm_min=6000.0, safe_clearance_mm=0.1,
        max_feed_mm_min=3000.0, spindle_rpm=900, max_spindle_rpm=4000,
    )
    program = generate_fanuc_turning_program(
        path, MACHINE_LIBRARY["lathe"], stock, origin,
        FanucTurningPostConfig(
            operation_mode="turning_taper", spindle_rpm=900,
            taper_start_diameter_mm=21.0, taper_end_diameter_mm=23.8,
        ),
    )
    diagonal = [line for line in program.splitlines() if line.startswith("G01 X") and " Z" in line]
    assert len(diagonal) == 3
    assert diagonal[-1] == "G01 X23.8 Z42 F180"


def sample_parting():
    model = SimpleNamespace(
        n_points=4,
        bounds=(-10.0, 10.0, -10.0, 10.0, 0.0, 40.0),
        points=((10.0, 0.0, 0.0), (0.0, 10.0, 0.0),
                (-10.0, 0.0, 0.0), (0.0, -10.0, 0.0)),
    )
    stock = create_stock(model, kind="cylinder", allowance=2.0)
    path = generate_od_parting_preview(
        stock, parting_position_from_front_mm=10.0, parting_width_mm=3.0,
        feed_rate_mm_min=80.0, rapid_rate_mm_min=6000.0, safe_clearance_mm=5.0,
        max_feed_mm_min=1500.0, spindle_rpm=900, max_spindle_rpm=3000,
    )
    return path, stock, get_wcs_origin(stock, mode="bottom_center")


def parting_config(**overrides):
    values = dict(
        operation_mode="turning_parting", spindle_rpm=900,
        parting_position_from_front_mm=10.0,
        parting_width_mm=3.0,
        parting_insert_width_mm=3.0,
        parting_insert_shape="PARTING",
    )
    values.update(overrides)
    return FanucTurningPostConfig(**values)


def test_fanuc_parting_post_outputs_single_radial_g01_to_x_zero():
    path, stock, origin = sample_parting()
    program = generate_fanuc_turning_program(
        path, MACHINE_LIBRARY["lathe"], stock, origin, parting_config(),
    )
    assert "(PARTING PREVIEW - SINGLE RADIAL G01 PLUNGE TO X0; PART CATCHING NOT MODELLED)" in program
    assert "G01 X0 F80" in program
    assert program.count("G01 X0") == 1
    assert "G75" not in program and "G76" not in program
    assert program.count("M00") == 1
    assert program.endswith("M05\nM30\n%\n")


def test_fanuc_parting_post_rejects_wrong_insert_width_shape_and_cad_band():
    path, stock, origin = sample_parting()
    with pytest.raises(ValueError, match="не совпадает"):
        generate_fanuc_turning_program(
            path, MACHINE_LIBRARY["lathe"], stock, origin,
            parting_config(parting_insert_width_mm=2.0),
        )
    with pytest.raises(ValueError, match="PARTING"):
        generate_fanuc_turning_program(
            path, MACHINE_LIBRARY["lathe"], stock, origin,
            parting_config(parting_insert_shape="GROOVING"),
        )
    with pytest.raises(ValueError, match="выходит за CAD-торцы"):
        generate_fanuc_turning_program(
            path, MACHINE_LIBRARY["lathe"], stock, origin,
            parting_config(parting_position_from_front_mm=0.5),
        )


def test_fanuc_parting_post_rejects_more_than_one_or_incomplete_cut():
    path, stock, origin = sample_parting()
    from zentrix_cam.toolpath_engine import ToolpathMove

    duplicated = replace(path, moves=path.moves + path.moves)
    with pytest.raises(ValueError, match="ровно один"):
        generate_fanuc_turning_program(
            duplicated, MACHINE_LIBRARY["lathe"], stock, origin, parting_config(),
        )
    broken_moves = list(path.moves)
    cut_index = next(i for i, move in enumerate(broken_moves) if move.motion == "cut")
    broken_moves[cut_index] = replace(
        broken_moves[cut_index],
        end=(stock.center[0] + 0.5, stock.center[1], 10.0),
    )
    broken = replace(path, moves=tuple(broken_moves))
    with pytest.raises(ValueError, match="до X0"):
        generate_fanuc_turning_program(
            broken, MACHINE_LIBRARY["lathe"], stock, origin, parting_config(),
        )


def test_fanuc_turning_sequence_rejects_parting_operation():
    path, stock, origin = sample_parting()
    from zentrix_cam.fanuc_turning_post import generate_fanuc_turning_sequence_program

    with pytest.raises(ValueError, match="отрезку до X0"):
        generate_fanuc_turning_sequence_program(
            [(path, parting_config()), (path, parting_config(program_number=1001))],
            MACHINE_LIBRARY["lathe"], stock, origin,
        )
