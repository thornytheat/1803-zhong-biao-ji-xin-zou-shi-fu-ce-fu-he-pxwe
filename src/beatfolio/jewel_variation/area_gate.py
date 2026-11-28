from dataclasses import dataclass
from math import isfinite
from .buckets import watch_column_shift
from ..balance_signals.derivations import watch_FEATURE_NAMES
from ..profile import watch_AREA_NAMES

watch_DRIFT_MIN_SAMPLE = 8
watch_DRIFT_PSI_LINE = .25


@dataclass(frozen=True, slots=True)
class watch_AreaVerdict:
    area: str
    reference_n: int
    present_n: int
    max_psi: float
    effective_line: float
    state: str
    reason: str | None
    features: tuple[dict, ...]

    def public(self):
        return {'area': self.area, 'reference_n': self.reference_n, 'present_n': self.present_n,
                'max_psi': round(self.max_psi, 6), 'effective_line': round(self.effective_line, 6),
                'state': self.state, 'reason': self.reason, 'features': self.features}


def watch_effective_line(present_n, min_sample=watch_DRIFT_MIN_SAMPLE, psi_line=watch_DRIFT_PSI_LINE):
    # 样本越少，偶然波动越容易撑大 PSI，因此用样本量抬高实际报警线。
    if min_sample < 1 or not isinstance(min_sample, int) or isinstance(min_sample, bool):
        raise ValueError('最小样本量须为正整数')
    if not psi_line > 0 or not isfinite(psi_line):
        raise ValueError('漂移报警线须为正有限值')
    if present_n >= min_sample:
        return float(psi_line)
    return float(psi_line * min_sample / max(1, present_n))


def watch_area_verdict(area, reference, present, min_sample=watch_DRIFT_MIN_SAMPLE, psi_line=watch_DRIFT_PSI_LINE):
    watch_previous = tuple(row for row in reference if row.area == area)
    watch_current = tuple(row for row in present if row.area == area)
    watch_reference_n, watch_present_n = len(watch_previous), len(watch_current)
    if watch_present_n == 0:
        return watch_AreaVerdict(area, watch_reference_n, 0, 0., 0., 'NO_SAMPLE', 'NO_CURRENT_READINGS', ())
    if watch_reference_n == 0:
        return watch_AreaVerdict(area, 0, watch_present_n, 0., 0., 'NO_BASELINE', 'AREA_WITHOUT_HISTORY', ())
    watch_shifts = [watch_column_shift(name,
                                       [row.number[i] for row in watch_previous],
                                       [row.number[i] for row in watch_current])
                    for i, name in enumerate(watch_FEATURE_NAMES)]
    watch_shifts.sort(key=lambda entry: (-entry.divergence, entry.column))
    watch_max = watch_shifts[0].divergence
    watch_line = watch_effective_line(watch_present_n, min_sample, psi_line)
    watch_features = tuple(entry.public() for entry in watch_shifts)
    if watch_present_n < min_sample:
        return watch_AreaVerdict(area, watch_reference_n, watch_present_n, watch_max, watch_line,
                                 'OBSERVE', 'SAMPLE_BELOW_MIN', watch_features)
    if watch_max >= watch_line:
        return watch_AreaVerdict(area, watch_reference_n, watch_present_n, watch_max, watch_line,
                                 'SUSPEND', 'AREA_DRIFT_SUSPENDED', watch_features)
    return watch_AreaVerdict(area, watch_reference_n, watch_present_n, watch_max, watch_line,
                             'CONTINUE', None, watch_features)


def watch_area_gate(reference, present, min_sample=watch_DRIFT_MIN_SAMPLE, psi_line=watch_DRIFT_PSI_LINE):
    # 逐工位判定：全台平稳不能替单个工位背书，工位构成变化也不改变各自处置。
    watch_reference = tuple(reference)
    watch_present = tuple(present)
    return tuple(watch_area_verdict(area, watch_reference, watch_present, min_sample, psi_line)
                 for area in watch_AREA_NAMES)


def watch_suspended_areas(verdicts):
    return tuple(verdict.area for verdict in verdicts if verdict.state == 'SUSPEND')
