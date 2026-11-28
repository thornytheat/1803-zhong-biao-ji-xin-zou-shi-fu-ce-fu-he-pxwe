import pytest
from beatfolio.jewel_variation.area_gate import (
    watch_area_gate, watch_area_verdict, watch_effective_line, watch_suspended_areas,
    watch_DRIFT_MIN_SAMPLE, watch_DRIFT_PSI_LINE,
)
from beatfolio.balance_signals.contracts import watch_Signals
from beatfolio.chronometer_queue.contracts import watch_Candidate
from beatfolio.chronometer_queue.service import watch_build_plan
from beatfolio.profile import watch_AREA_NAMES

watch_AREA = watch_AREA_NAMES[0]
watch_OTHER = watch_AREA_NAMES[1]


def watch_signal(reference, area, value):
    # 8 个派生特征全部取同一位置，便于用单一数值稳定地制造分布偏移。
    return watch_Signals(reference, area, (value,) * 8, (value,) * 4, None)


def watch_batch(area, start, count, value):
    return tuple(watch_signal(f'{area}-{start + i}', area, value) for i in range(count))


def watch_two_populations(area, reference_n=40, present_n=10, shifted=True):
    reference = watch_batch(area, 0, reference_n, .5)
    present_value = 5. if shifted else .5
    present = watch_batch(area, 100, present_n, present_value)
    return reference, present


# ---- 规则一：样本量 × 偏移幅度共同决定暂缓/继续 ----

def test_effective_line_rises_as_sample_shrinks():
    baseline = watch_effective_line(watch_DRIFT_MIN_SAMPLE)
    assert baseline == watch_DRIFT_PSI_LINE
    small = watch_effective_line(2)
    assert small == pytest.approx(watch_DRIFT_PSI_LINE * watch_DRIFT_MIN_SAMPLE / 2)
    assert watch_effective_line(99) == watch_DRIFT_PSI_LINE


def test_small_sample_with_large_local_drift_keeps_scheduling():
    # 逐工位能发现局部偏移，但样本太少时偶然波动不应直接停排。
    reference, present = watch_two_populations(watch_AREA, present_n=3, shifted=True)
    verdict = watch_area_verdict(watch_AREA, reference, present)
    assert verdict.present_n == 3
    assert verdict.max_psi > watch_DRIFT_PSI_LINE
    assert verdict.state == 'OBSERVE' and verdict.reason == 'SAMPLE_BELOW_MIN'
    assert watch_suspended_areas(watch_area_gate(reference, present)) == ()


def test_same_drift_with_enough_sample_suspends_area():
    reference, present = watch_two_populations(watch_AREA, present_n=10, shifted=True)
    verdict = watch_area_verdict(watch_AREA, reference, present)
    assert verdict.present_n >= watch_DRIFT_MIN_SAMPLE
    assert verdict.max_psi >= verdict.effective_line
    assert verdict.state == 'SUSPEND' and verdict.reason == 'AREA_DRIFT_SUSPENDED'
    assert watch_suspended_areas(watch_area_gate(reference, present)) == (watch_AREA,)


def test_threshold_sits_exactly_at_minimum_sample_size():
    # n=8 即达到最小样本量，报警线回到基准线，不再享受小样本放宽。
    assert watch_effective_line(watch_DRIFT_MIN_SAMPLE - 1) > watch_DRIFT_PSI_LINE
    reference, present = watch_two_populations(watch_AREA, present_n=watch_DRIFT_MIN_SAMPLE, shifted=True)
    verdict = watch_area_verdict(watch_AREA, reference, present)
    assert verdict.effective_line == watch_DRIFT_PSI_LINE
    assert verdict.state == 'SUSPEND'


def test_adequate_sample_within_line_continues_scheduling():
    reference, present = watch_two_populations(watch_AREA, present_n=12, shifted=False)
    verdict = watch_area_verdict(watch_AREA, reference, present)
    assert verdict.state == 'CONTINUE' and verdict.reason is None
    assert verdict.max_psi < verdict.effective_line


# ---- 规则二：只变工位来单占比时，维持各工位原处置 ----

def test_mix_change_alone_keeps_each_area_verdict():
    reference_a = watch_batch(watch_AREA, 0, 30, .5)
    reference_b = watch_batch(watch_OTHER, 30, 30, .5)
    # 当前批次两个工位的读数分布与历史一致，只是来单占比改变。
    present_a = watch_batch(watch_AREA, 100, 12, .5)
    present_b = watch_batch(watch_OTHER, 200, 2, .5)
    verdicts = {v.area: v for v in watch_area_gate(reference_a + reference_b, present_a + present_b)}
    assert verdicts[watch_AREA].state == 'CONTINUE'
    # 占比变化不会凭空制造漂移；小样本工位只是继续观测而非暂缓。
    assert verdicts[watch_OTHER].state == 'OBSERVE'
    assert verdicts[watch_OTHER].reason == 'SAMPLE_BELOW_MIN'
    assert all(v.max_psi < v.effective_line for v in verdicts.values()
               if v.state in {'CONTINUE', 'OBSERVE'})
    assert watch_suspended_areas(tuple(verdicts.values())) == ()


# ---- 规则三：总体平稳不能替单个工位放行 ----

def test_global_stable_area_with_local_shift_is_still_suspended():
    # 偏移只集中在一个工位；其余工位用大样本把全台 PSI 摊薄到报警线以下。
    clean = watch_batch(watch_OTHER, 0, 80, .5) + watch_batch(watch_AREA_NAMES[2], 0, 80, .5)
    shifted_ref = watch_batch(watch_AREA, 0, 40, .5)
    shifted_live = watch_batch(watch_AREA, 100, 10, .9)
    reference = clean + shifted_ref
    present = watch_batch(watch_OTHER, 200, 80, .5) + watch_batch(watch_AREA_NAMES[2], 400, 80, .5) + shifted_live
    from beatfolio.jewel_variation.service import watch_watch
    from beatfolio.balance_signals.service import watch_learn_geometry
    geometry = watch_learn_geometry(reference)
    report = watch_watch(reference, present, geometry)
    assert report.level == 'STABLE'
    verdicts = {v.area: v for v in watch_area_gate(reference, present)}
    assert verdicts[watch_AREA].state == 'SUSPEND'
    assert watch_suspended_areas(tuple(verdicts.values())) == (watch_AREA,)


# ---- 规则四：迟到记录不参与收件前判定 ----

def test_gate_only_uses_visible_documents(session):
    from dataclasses import replace
    from datetime import timedelta
    from beatfolio.position_book.timeline import watch_visible_versions
    from beatfolio.balance_signals.derivations import watch_signal_row

    # 工作台默认判定只建立在收件时点已可见的单据之上。
    visible_records = watch_visible_versions(session.source.rows, session.clock.scored)
    visible_signals = tuple(watch_signal_row(t) for t in visible_records
                            if t.reference in session.live_signals)
    assert tuple(sorted(s.reference for s in visible_signals)) == \
           tuple(sorted(session.live_signals))
    gate_from_visible = watch_area_gate(session.training, visible_signals)
    assert gate_from_visible == session.area_gate

    # 迟到单（收件晚于判定时点）不可见，因此即使读数极端也无法改变暂缓结论。
    late_ticket = replace(session.replay.live[0],
                          received=session.clock.scored + timedelta(hours=2),
                          readings=(24., 10., 52., 40.))
    assert not watch_visible_versions([late_ticket], session.clock.scored)
    late_signal = watch_signal_row(late_ticket)
    gate_if_leaked = watch_area_gate(session.training, visible_signals + (late_signal,))
    assert watch_suspended_areas(gate_if_leaked) == watch_suspended_areas(session.area_gate)
    assert session.area_gate == watch_area_gate(
        session.training, tuple(session.live_signals.values()))


# ---- 规则五：暂缓工位机芯转人工，恒温台分钟留给其他合格工位 ----

def test_suspended_area_routes_to_manual_and_releases_capacity():
    def candidate(reference, area):
        return watch_Candidate(reference, area, 20., (15., 25.), 10, 5., (), 5., (), 12, 1)

    held_candidate = candidate('H-1', watch_AREA)
    free_candidate = candidate('F-1', watch_OTHER)
    plan = watch_build_plan([held_candidate, free_candidate], 180, drift_holds=[watch_AREA])
    placements = {p.candidate.reference: p for p in plan.queue}
    assert placements['H-1'].state == 'manual'
    assert placements['H-1'].resolution == ('AREA_DRIFT_SUSPENDED',)
    assert placements['H-1'].units == 0
    assert placements['F-1'].state == 'scheduled' and placements['F-1'].units == 10
    # 暂缓工位不占恒温台分钟，空出的容量完整保留给合格机芯。
    assert plan.remaining == 170 and plan.summary()['used'] == 10


def test_signal_reasons_outrank_drift_hold_and_manual_still_wins_over_held():
    flagged = watch_Candidate('M-1', watch_AREA, 1., (0., 2.), 5, 1.,
                              ('OUTSIDE_TRAINING_SUPPORT',), 0., (), 6, 1)
    plan = watch_build_plan([flagged], 180, excluded=[watch_AREA], drift_holds=[watch_AREA])
    placement = plan.queue[0]
    assert placement.state == 'manual'
    assert placement.resolution == ('OUTSIDE_TRAINING_SUPPORT',)


def test_build_plan_rejects_unknown_drift_area(session):
    with pytest.raises(ValueError, match='漂移暂缓分区不存在'):
        watch_build_plan(session.candidates, 180, drift_holds=['不存在的工位'])


# ---- 边界与空窗 ----

def test_empty_and_baseless_windows_fail_closed_without_suspending():
    reference = watch_batch(watch_AREA, 0, 20, .5)
    no_present = watch_area_verdict(watch_AREA, reference, ())
    assert no_present.state == 'NO_SAMPLE' and no_present.reason == 'NO_CURRENT_READINGS'
    no_baseline = watch_area_verdict(watch_OTHER, (), watch_batch(watch_OTHER, 0, 5, .5))
    assert no_baseline.state == 'NO_BASELINE' and no_baseline.reason == 'AREA_WITHOUT_HISTORY'
    assert watch_suspended_areas((no_present, no_baseline)) == ()


def test_gate_covers_every_work_area_and_reports_evidence(session):
    verdicts = session.area_gate
    assert tuple(v.area for v in verdicts) == watch_AREA_NAMES
    for verdict in verdicts:
        payload = verdict.public()
        assert payload['area'] == verdict.area
        assert payload['present_n'] == sum(1 for s in session.live_signals.values() if s.area == verdict.area)
        if verdict.state in {'SUSPEND', 'OBSERVE', 'CONTINUE'}:
            assert len(verdict.features) == 8
            assert verdict.features[0]['psi'] == verdict.max_psi


def test_invalid_gate_parameters_are_rejected():
    with pytest.raises(ValueError, match='最小样本量'):
        watch_effective_line(5, min_sample=0)
    with pytest.raises(ValueError, match='漂移报警线'):
        watch_effective_line(5, psi_line=0.)
