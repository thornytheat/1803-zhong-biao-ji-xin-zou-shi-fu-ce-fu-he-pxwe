# 深度登记 · AI/ML

## 功能模块

| 模块 ID | 职责 | 算法与约束 | 核心实现 | 独立测试 |
| --- | --- | --- | --- | --- |
| M1 | movement_slip · 单据规范校验、同版冲突隔离和来源对账 | 机芯走时检验单 | `src/beatfolio/movement_slip/service.py` | `tests/test_movement_slip.py` |
| M2 | position_book · 按收件与标签成熟时点分别回放三套时间窗 | 机芯走时检验单 | `src/beatfolio/position_book/service.py` | `tests/test_position_book.py` |
| M3 | balance_signals · 按工艺派生指标、锁定训练窗口尺度和异常边界 | 机芯走时检验单 | `src/beatfolio/balance_signals/service.py` | `tests/test_balance_signals.py` |
| M4 | rate_huber · 训练主模型、逐单推断并留存可追溯参数 | 机芯走时检验单 | `src/beatfolio/rate_huber/service.py` | `tests/test_rate_huber.py` |
| M5 | bench_replay · 使用独立校准与留出窗，报告区间覆盖和历史基线 | 机芯走时检验单 | `src/beatfolio/bench_replay/service.py` | `tests/test_bench_replay.py` |
| M6 | jewel_variation · 按历史分桶和工位构成报告分布变化 | 机芯走时检验单 | `src/beatfolio/jewel_variation/service.py` | `tests/test_jewel_variation.py` |
| M7 | chronometer_queue · 按多条状态约束和可用容量形成处置单 | 机芯走时检验单 | `src/beatfolio/chronometer_queue/service.py` | `tests/test_chronometer_queue.py` |
| M8 | atelier_signoff · 原子签发、并发拦截和 CSV 守恒导出 | 机芯走时检验单 | `src/beatfolio/atelier_signoff/service.py` | `tests/test_atelier_signoff.py` |
| M9 | jewel_variation.area_gate · 逐工位漂移判定，结合样本量与偏移幅度决定暂缓/继续 | 机芯走时检验单 | `src/beatfolio/jewel_variation/area_gate.py` | `tests/test_area_drift_gate.py` |

## 陷阱登记

| TRAP | 输入情况 | 设计 | 实现 | 测试锚点 |
| --- | --- | --- | --- | --- |
| TRAP-14 | 同修订版本冲突 | 显式边界验证与可定位回执 | `src/beatfolio/movement_slip/service.py` | `tests/test_movement_slip.py::test_revision_collision_quarantines_both` |
| TRAP-19 | 异常证据优先于容量条件 | 显式边界验证与可定位回执 | `src/beatfolio/chronometer_queue/service.py` | `tests/test_chronometer_queue.py::test_rule_order_is_explicit_when_failures_overlap` |
| TRAP-23 | 迟到记录只有收件后才可见 | 显式边界验证与可定位回执 | `src/beatfolio/position_book/service.py` | `tests/test_position_book.py::test_event_and_receipt_must_both_be_visible` |
| TRAP-24 | 分配总量与剩余容量守恒 | 显式边界验证与可定位回执 | `src/beatfolio/chronometer_queue/service.py` | `tests/test_chronometer_queue.py::test_default_reservation_reconciles` |
| TRAP-32 | 恒定观测列稳健缩放 | 显式边界验证与可定位回执 | `src/beatfolio/balance_signals/service.py` | `tests/test_balance_signals.py::test_zero_spread_is_well_defined` |
| TRAP-42 | 未来修订隔离 | 显式边界验证与可定位回执 | `src/beatfolio/position_book/service.py` | `tests/test_position_book.py::test_future_correction_cannot_reach_training` |
| TRAP-43 | 空正例平均精确率 | 显式边界验证与可定位回执 | `src/beatfolio/bench_replay/service.py` | `tests/test_bench_replay.py::test_class_prior_never_explodes` |
| TRAP-44 | 分布外警戒转人工 | 显式边界验证与可定位回执 | `src/beatfolio/balance_signals/service.py` | `tests/test_balance_signals.py::test_ood_can_veto_a_high_point_forecast` |
| TRAP-53 | 逐笔与批量推断一致 | 显式边界验证与可定位回执 | `src/beatfolio/rate_huber/service.py` | `tests/test_rate_huber.py::test_batch_and_singleton_agree` |
| TRAP-54 | 上游变化更新预览指纹 | 显式边界验证与可定位回执 | `src/beatfolio/atelier_signoff/service.py` | `tests/test_atelier_signoff.py::test_changed_input_rejects_old_preview` |
| TRAP-61 | 小样本局部偏移被偶然波动放大而误停排 | 样本量抬高实际 PSI 报警线，不足 8 笔只观测不暂缓 | `src/beatfolio/jewel_variation/area_gate.py` | `tests/test_area_drift_gate.py::test_small_sample_with_large_local_drift_keeps_scheduling` |
| TRAP-62 | 全台平稳掩盖单工位分布偏移 | 逐工位独立判定，不以全台结论放行单个工位 | `src/beatfolio/jewel_variation/area_gate.py` | `tests/test_area_drift_gate.py::test_global_stable_area_with_local_shift_is_still_suspended` |
| TRAP-63 | 工位来单占比变化被误判为漂移 | 判定只基于工位内读数分布，构成变化不改变各工位处置 | `src/beatfolio/jewel_variation/area_gate.py` | `tests/test_area_drift_gate.py::test_mix_change_alone_keeps_each_area_verdict` |
| TRAP-64 | 迟到检验记录回溯改变收件前判定 | 闸门只消费判定时点已收件的可见单据 | `src/beatfolio/jewel_variation/area_gate.py` | `tests/test_area_drift_gate.py::test_gate_only_uses_visible_documents` |
| TRAP-65 | 暂缓工位仍占用恒温台分钟 | 暂缓机芯转人工且零预留，容量守恒并留给合格工位 | `src/beatfolio/chronometer_queue/service.py` | `tests/test_chronometer_queue.py::test_drift_hold_routes_to_manual_and_frees_minutes_for_other_areas` |

## 对账与不变量规则

- 恒温台可用分钟 = 已预留量 + 剩余量。
- 漂移暂缓工位的机芯一律转人工且预留量为 0；恒温台分钟只由未暂缓且无信号证据的合格机芯占用。
- 工位漂移判定按工位内读数分布独立给出，全台平稳或工位来单占比变化都不改变单工位结论。
- 漂移判定只纳入判定时点前已收件的单据，迟到记录在收件后才进入下一轮判定。
- 预览绑定输入数据、建模结果和容量参数。签发凭当前版本比较并返回可回放快照。
- 原始交付数量等于接收笔数和隔离笔数之和。
