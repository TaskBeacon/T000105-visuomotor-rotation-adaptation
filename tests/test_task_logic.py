from src.utils import (
    annotate_analysis,
    compensation_angle,
    generate_reach_specs,
    participant_assignment,
    summarize_phases,
)


def test_assignment_is_deterministic_and_counterbalanced():
    first = participant_assignment("105", seed=105105, target_angles=[0, 45, 90, 135], rotation_magnitude=45)
    second = participant_assignment("105", seed=105105, target_angles=[0, 45, 90, 135], rotation_magnitude=45)
    assert first == second
    assert first[0] in {0.0, 45.0, 90.0, 135.0}
    assert abs(first[1]) == 45.0


def test_exact_three_block_plan_preserves_session_factors():
    plan = generate_reach_specs(
        target_angle_deg=90,
        rotation_deg=-45,
        baseline_trials=30,
        adaptation_trials=54,
        aftereffect_trials=6,
    )
    assert [len(plan[key]) for key in ("baseline", "adaptation", "aftereffect")] == [30, 54, 6]
    assert {spec.target_angle_deg for group in plan.values() for spec in group} == {90.0}
    assert {spec.rotation_deg for group in plan.values() for spec in group} == {-45.0}
    assert plan["baseline"][0].feedback_mode == "veridical"
    assert plan["adaptation"][0].feedback_mode == "rotated"
    assert plan["aftereffect"][0].feedback_mode == "none"


def test_compensation_is_positive_opposite_each_rotation_direction():
    assert compensation_angle(45, 90, 45) == 45
    assert compensation_angle(135, 90, -45) == 45


def test_phase_summary_reports_early_late_and_aftereffect():
    rows = []
    for index in range(4):
        rows.append({"analysis_phase": "baseline", "completed": True, "hand_angle_deg": 90.0, "target_angle_deg": 90.0, "rotation_deg": 45.0, "movement_time": 0.15})
    for value in [10.0, 15.0, 30.0, 35.0]:
        rows.append({"analysis_phase": "adaptation", "completed": True, "hand_angle_deg": 90.0 - value, "target_angle_deg": 90.0, "rotation_deg": 45.0, "movement_time": 0.15})
    for value in [11.0, 13.0]:
        rows.append({"analysis_phase": "aftereffect", "completed": True, "hand_angle_deg": 90.0 - value, "target_angle_deg": 90.0, "rotation_deg": 45.0, "movement_time": 0.15})
    annotate_analysis(rows)
    summary = summarize_phases(rows, window=2)
    assert summary["early_adaptation_deg"] == 12.5
    assert summary["late_adaptation_deg"] == 32.5
    assert summary["aftereffect_deg"] == 12.0


def test_timeout_cannot_move_windows_or_substitute_zero_for_missing_baseline():
    rows = [{"analysis_phase": phase, "completed": angle is not None, "timed_out": angle is None,
             "hand_angle_deg": angle, "target_angle_deg": 90, "rotation_deg": 45}
            for phase, angle in [("baseline", None), ("adaptation", None), ("adaptation", 80),
                                 ("adaptation", 60), ("adaptation", None), ("aftereffect", 70)]]
    annotate_analysis(rows)
    assert all(r["baseline_bias_deg"] is None and r["baseline_corrected_angle_deg"] is None for r in rows)
    assert summarize_phases(rows, window=2)["aftereffect_deg"] is None
    rows[0].update(completed=True, timed_out=False, hand_angle_deg=88)
    annotate_analysis(rows)
    summary = summarize_phases(rows, window=2)
    assert summary["early_adaptation_deg"] == 8 and summary["late_adaptation_deg"] == 28
    assert summary["timeout_count"] == 2 and summary["aftereffect_deg"] == 18
    assert summarize_phases(rows, window=1)["early_adaptation_deg"] is None


def test_profiles_and_portable_assignment():
    import yaml
    from pathlib import Path

    config = Path(__file__).resolve().parents[1] / "config"
    for suffix, count in [("", 90), ("_qa", 9), ("_scripted_sim", 9), ("_sampler_sim", 15)]:
        raw = yaml.safe_load((config / f"config{suffix}.yaml").read_text("utf-8"))
        task = raw["task"]
        assert task["total_trials"] == sum(task[f"{p}_trials"] for p in task["conditions"]) == count
        assert "旋转" not in raw["stimuli"]["instruction"]["text"]
        assert raw["timing"]["movement_deadline"] == 0.5
        if not suffix:
            assert participant_assignment("123", seed=task["plan_seed"], target_angles=task["target_angles_deg"],
                                          rotation_magnitude=task["rotation_magnitude_deg"]) == (225, -45)


def test_extreme_reach_stays_raw_only():
    row = dict(analysis_phase="baseline", completed=True, hand_angle_deg=0, target_angle_deg=0, rotation_deg=-45)
    rows = [row, dict(row, analysis_phase="adaptation", hand_angle_deg=140)]
    annotate_analysis(rows)
    assert rows[1]["outlier"] and rows[1]["compensation_angle_deg"] == 140
    assert rows[1]["baseline_corrected_angle_deg"] is None


def test_synthetic_endpoints_are_on_radius_even_after_float_projection():
    from math import hypot
    from psyflow.pointer_reach import polar_point
    from responders.task_sampler import _hand_angle

    factors = dict(target_angle_deg=90, rotation_deg=45, target_distance_deg=6)
    for angle in [83.1160844810559, 76.82143420378253, 75.77436611916728, 90.0, 78.0]:
        adjusted = _hand_angle(factors, 90.0 - angle)
        assert abs(adjusted - angle) <= 1e-10
        assert hypot(*polar_point(6, adjusted)) >= 6
