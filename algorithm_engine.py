# -*- coding: utf-8 -*-
"""PocketMon public algorithm engine.

The public repository contains only the V1 algorithm. Other production
algorithms remain in the private local release source.
"""

import math
from dataclasses import dataclass
from typing import List, Optional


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

    def _get_time(self, port: str, idx_1based: int) -> Optional[float]:
        idx = idx_1based - 2
        port_ts = self.timestamps.get(port, [])
        if 0 <= idx < len(port_ts):
            return port_ts[idx]
        return None

    def _calculate_delta_rn(self, port: str, lookback: int = 10) -> List[float]:
        rn = self.data.get(port, [])
        return [rn[i] - rn[i - lookback] for i in range(lookback, len(rn))]

    @staticmethod
    def _v1_group_flag(avg: float, std: float) -> int:
        if avg == 0 and std == 0:
            return 0
        if std == 0:
            return 1 if avg > 5.0 / 3.0 else -1
        return 1 if avg > 5.0 / 3.0 and avg / std > 1 / 0.7 else -1

    def algorithm_v1(self, port: str) -> AlgorithmResult:
        """V1: evaluate three groups of ten delta-Rn values per cycle."""
        deltas = self._calculate_delta_rn(port, lookback=10)
        min_positive_time = None
        cycle = 0

        while cycle * 40 + 30 <= len(deltas):
            flags = []
            base_delta_idx = cycle * 40
            for group_index in range(3):
                start = base_delta_idx + group_index * 10
                group = deltas[start:start + 10]
                avg = sum(group) / len(group)
                variance = sum((value - avg) ** 2 for value in group) / (len(group) - 1)
                flags.append(self._v1_group_flag(avg, math.sqrt(variance)))

            if sum(flags) > 0:
                end_time = self._get_time(port, 41 + cycle * 40)
                if end_time is not None and (min_positive_time is None or end_time < min_positive_time):
                    min_positive_time = end_time
            cycle += 1

        return AlgorithmResult(
            positive_time=min_positive_time,
            is_positive=min_positive_time is not None,
            algorithm_name="V1",
        )
