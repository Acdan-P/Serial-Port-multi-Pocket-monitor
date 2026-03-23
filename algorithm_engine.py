# -*- coding: utf-8 -*-
"""
Algorithm Engine for Pocket CT fluorescence detection.
Implements V1, V2, and V4.2 algorithms based on Excel formulas.
"""
import math
from dataclasses import dataclass
from typing import Optional, List, Tuple

try:
    from scipy import stats
except ImportError:
    stats = None


@dataclass
class AlgorithmResult:
    positive_time: Optional[float]
    is_positive: bool
    algorithm_name: str


class AlgorithmEngine:
    def __init__(self, window_size: int = 20, sample_interval: float = 0.1):
        self.window_size = window_size
        self.sample_interval = sample_interval
        self.data = {}
        self.timestamps = {}

    def add_data_point(self, port: str, rn_value: float, timestamp: float):
        if port not in self.data:
            self.data[port] = []
            self.timestamps[port] = []
        self.data[port].append(rn_value)
        if len(self.timestamps[port]) < len(self.data[port]):
            self.timestamps[port].append(timestamp)

    def load_from_arrays(self, left_rn: List[float], right_rn: List[float],
                         timestamps: List[float] = None):
        self.data["left"] = list(left_rn)
        self.data["right"] = list(right_rn)
        if timestamps:
            self.timestamps = {"left": list(timestamps), "right": list(timestamps)}
        else:
            n = max(len(left_rn), len(right_rn))
            ts_list = [(i + 1) * self.sample_interval for i in range(n)]
            self.timestamps = {"left": ts_list, "right": ts_list}


    def _get_rn(self, port: str, idx_1based: int) -> float:
        """Get Rn value by 1-based index (Excel row offset)."""
        return self.data[port][idx_1based - 1]

    def _get_time(self, port: str, idx_1based: int) -> float:
        """Get timestamp by 1-based Excel row. Data starts at row 2."""
        idx = idx_1based - 2  # data[0] = row 2
        port_ts = self.timestamps.get(port, [])
        if 0 <= idx < len(port_ts):
            return port_ts[idx]

    def _calculate_delta_rn(self, port: str, lookback: int = 10) -> List[float]:
        """Calculate delta Rn = Rn[i] - Rn[i-lookback] for all valid i.
        Returns list where delta_rn[k] corresponds to Rn point (k+lookback+1) 1-based.
        i.e., delta_rn[0] = Rn[lookback+1] - Rn[1] (1-based)
        """
        rn = self.data[port]
        deltas = []
        for i in range(lookback, len(rn)):
            deltas.append(rn[i] - rn[i - lookback])
        return deltas

    def _calculate_slope(self, y: List[float], x: List[float]) -> Tuple[float, float, float, float, float]:
        """Returns (slope, intercept, r_value, p_value, std_err) matching scipy linregress."""
        n = len(x)
        sx = sum(x)
        sy = sum(y)
        sxx = sum(xi * xi for xi in x)
        sxy = sum(xi * yi for xi, yi in zip(x, y))
        syy = sum(yi * yi for yi in y)

        denom = n * sxx - sx * sx
        if denom == 0:
            return (0.0, 0.0, 0.0, 1.0, 0.0)

        slope = (n * sxy - sx * sy) / denom
        intercept = (sy - slope * sx) / n

        # r_value
        denom_r = math.sqrt((n * sxx - sx * sx) * (n * syy - sy * sy))
        if denom_r == 0:
            r_value = 0.0
        else:
            r_value = (n * sxy - sx * sy) / denom_r

        # std_err (STEYX)
        y_pred = [slope * xi + intercept for xi in x]
        ss_resid = sum((yi - yp) ** 2 for yi, yp in zip(y, y_pred))
        df = n - 2
        if df <= 0:
            std_err = 0.0
        else:
            std_err = math.sqrt(ss_resid / df)

        return (slope, intercept, r_value, 0.0, std_err)

    def _calculate_steyx(self, y: List[float], x: List[float]) -> float:
        """STEYX = sqrt(SSresid/(n-2))"""
        result = self._calculate_slope(y, x)
        return result[4]

    def _calculate_correl(self, x: List[float], y: List[float]) -> float:
        """CORREL = Pearson correlation coefficient."""
        return self._calculate_slope(x, y)[2]

    def _v1_v2_group_flag(self, avg: float, std: float, threshold: float) -> int:
        """
        Calculate group flag for V1/V2.
        threshold=10/3 for V2 (R14), threshold=5/3 for V1 (R15).
        """
        if avg == 0 and std == 0:
            return 0
        if std == 0:
            return 1 if avg > threshold else -1
        # std != 0
        if avg > threshold and avg / std > 1 / 0.7:
            return 1
        else:
            return -1

    def algorithm_v1(self, port: str) -> AlgorithmResult:
        """V1 algorithm: any group with 5/3 threshold flag > 0 => positive.
        Cycles: every 40 delta_Rn points, 3 groups of 10 each.
        Positive time = end time of cycle = A[41 + 40*cycle] 1-based.
        """
        deltas = self._calculate_delta_rn(port, lookback=10)
        min_positive_time = None
        cycle = 0

        while True:
            base_delta_idx = cycle * 40  # 0-based index into deltas
            if base_delta_idx + 30 > len(deltas):
                break

            flags_5_3 = []
            for g in range(3):
                start = base_delta_idx + g * 10
                end = start + 10
                group = deltas[start:end]
                avg = sum(group) / len(group)
                # Excel STDEV (sample std)
                mean = avg
                variance = sum((x - mean) ** 2 for x in group) / (len(group) - 1)
                std = math.sqrt(variance)
                flag = self._v1_v2_group_flag(avg, std, threshold=5.0 / 3.0)
                flags_5_3.append(flag)

            # V1: sum of all flags > 0 (J15+J25+J35>0)
            if sum(flags_5_3) > 0:
                # End time: A[41 + 40*cycle] 1-based
                end_row = 41 + cycle * 40
                end_time = self._get_time(port, end_row)
                if min_positive_time is None or end_time < min_positive_time:
                    min_positive_time = end_time

            cycle += 1

        if min_positive_time is not None:
            return AlgorithmResult(positive_time=min_positive_time, is_positive=True,
                                   algorithm_name="V1")
        return AlgorithmResult(positive_time=None, is_positive=False, algorithm_name="V1")

    def algorithm_v2(self, port: str, elapsed_minutes: float = None) -> AlgorithmResult:
        """V2 algorithm with cycle-dependent thresholds and rules.
        Cycles 0-2 (0-12 min): 10/3 threshold, 3/3 rule.
        Cycles 3+ (12+ min): 5/3 threshold, 2/3 rule (any pair sums to 2).
        """
        deltas = self._calculate_delta_rn(port, lookback=10)
        min_positive_time = None
        cycle = 0

        while True:
            base_delta_idx = cycle * 40
            if base_delta_idx + 30 > len(deltas):
                break

            flags = []
            # Determine threshold based on cycle
            threshold = 10.0 / 3.0 if cycle <= 2 else 5.0 / 3.0

            for g in range(3):
                start = base_delta_idx + g * 10
                end = start + 10
                group = deltas[start:end]
                avg = sum(group) / len(group)
                mean = avg
                variance = sum((x - mean) ** 2 for x in group) / (len(group) - 1)
                std = math.sqrt(variance)
                flag = self._v1_v2_group_flag(avg, std, threshold=threshold)
                flags.append(flag)

            # V2 positive check
            positive = False
            if cycle <= 2:
                # 3/3 rule: all flags must be 1
                positive = all(f == 1 for f in flags)
            else:
                # 2/3 rule: any pair of flags sums to 2 (i.e., any two flags are both 1)
                positive = (flags[0] + flags[1] == 2 or
                           flags[0] + flags[2] == 2 or
                           flags[1] + flags[2] == 2)

            if positive:
                end_row = 41 + cycle * 40
                end_time = self._get_time(port, end_row)
                if min_positive_time is None or end_time < min_positive_time:
                    min_positive_time = end_time

            cycle += 1

        if min_positive_time is not None:
            return AlgorithmResult(positive_time=min_positive_time, is_positive=True,
                                   algorithm_name="V2")
        return AlgorithmResult(positive_time=None, is_positive=False, algorithm_name="V2")

    def algorithm_v42(self, port: str) -> AlgorithmResult:
        """V4.2 algorithm: sliding window of 20 points, step 10.
        Recursive R^2 accumulator.
        Positive when recursive value > 2 AND current slope > previous window slope.
        """
        rn = self.data[port]
        port_ts = self.timestamps.get(port, [])
        n = len(rn)
        if n < self.window_size:
            return AlgorithmResult(positive_time=None, is_positive=False, algorithm_name="V4.2")

        min_positive_time = None
        prev_recursive = 0  # L6 = 0 initially
        prev_slope = None   # L2 = 0 initially (empty cell)

        win = self.window_size  # 20
        step = 10

        for start in range(0, n - win + 1, step):
            x = port_ts[start:start + win]
            y = rn[start:start + win]

            slope, intercept, r_value, p_value, std_err = self._calculate_slope(y, x)
            correl = r_value

            # L15: convergence check
            if slope == 0:
                converge = 0
            elif slope > 5.0 / 3.0 and std_err / slope < 0.7:
                converge = 1
            else:
                converge = 0

            # L16: recursive R^2
            r_sq = correl ** 2
            if slope < 0:
                recursive = -1
            elif slope == 0:
                recursive = prev_recursive
            elif r_sq > 0.7:
                recursive = converge + prev_recursive
            elif r_sq > 0.5:
                recursive = prev_recursive
            else:
                recursive = 0

            # Positive check: slope > prev_slope (prev_slope=0 for first window)
            end_time = port_ts[start + win - 1]
            if end_time > 0 and recursive > 2 and slope > (prev_slope if prev_slope is not None else 0):
                if min_positive_time is None or end_time < min_positive_time:
                    min_positive_time = end_time

            prev_recursive = recursive
            prev_slope = slope

        if min_positive_time is not None:
            return AlgorithmResult(positive_time=min_positive_time, is_positive=True,
                                   algorithm_name="V4.2")
        return AlgorithmResult(positive_time=None, is_positive=False, algorithm_name="V4.2")





