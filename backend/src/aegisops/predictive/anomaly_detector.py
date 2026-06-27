"""Predictive anomaly detector using rolling statistics and linear extrapolation.

Detects anomalies in time-series metrics and predicts future breaches
based on trend extrapolation.
"""

from dataclasses import dataclass, field
from typing import Any

from aegisops import logger


@dataclass
class PredictedAnomaly:
    """Predicted anomaly event with severity and confidence."""

    timestamp: str = ""
    predicted_value: float = 0.0
    expected_range_min: float = 0.0
    expected_range_max: float = 0.0
    confidence: float = 0.0
    severity: str = "P2"  # P0, P1, P2
    description: str = ""


class PredictiveAnomalyDetector:
    """Detect current anomalies and predict future ones using rolling stats.

    基于滚动均值与标准差构建动态阈值区间，识别当前异常点；
    同时通过线性回归外推未来 3 个数据点，提前发现潜在异常。
    """

    _SENSITIVITY_MAP: dict[str, float] = {
        "low": 3.0,
        "medium": 2.0,
        "high": 1.5,
    }

    def __init__(self, sensitivity: str = "medium") -> None:
        """Initialize detector.

        Args:
            sensitivity: 灵敏度级别，可选 low / medium / high，
                         对应标准差倍数 3.0 / 2.0 / 1.5。
        """
        self.sensitivity = sensitivity
        self._k = self._SENSITIVITY_MAP.get(sensitivity, 2.0)

    async def detect(self, metric_history: list[dict[str, Any]]) -> list[PredictedAnomaly]:
        """Detect anomalies and predict future breaches.

        Args:
            metric_history: 时间序列指标历史，每项包含 timestamp 和 value。

        Returns:
            PredictedAnomaly 列表，包含当前检测到的异常与未来预测异常。
        """
        if not metric_history:
            logger.warning("anomaly_detect_empty_history")
            return []

        # 按时间排序
        sorted_history = sorted(
            metric_history, key=lambda x: x.get("timestamp", "")
        )
        values = [
            float(item["value"]) for item in sorted_history if "value" in item
        ]
        timestamps = [
            str(item["timestamp"])
            for item in sorted_history
            if "timestamp" in item
        ]

        if len(values) < 7:
            logger.warning(
                "anomaly_detect_insufficient_data",
                points=len(values),
                min_required=7,
            )
            return []

        # 计算滚动均值与标准差（窗口=7）
        means, stds = self._rolling_stats(values, window=7)

        anomalies: list[PredictedAnomaly] = []

        # 识别当前异常点（从第 7 个点开始才有滚动统计）
        for i in range(6, len(values)):
            mean = means[i]
            std = stds[i]
            value = values[i]
            ts = timestamps[i]

            lower_bound = mean - self._k * std
            upper_bound = mean + self._k * std

            if value < lower_bound or value > upper_bound:
                distance = abs(value - mean) / (std + 1e-9)
                confidence = min(0.99, 0.5 + 0.1 * distance)
                severity = self._map_severity(distance)
                desc = (
                    f"Value {value:.4f} exceeds expected range "
                    f"[{lower_bound:.4f}, {upper_bound:.4f}] (mean={mean:.4f}, std={std:.4f})."
                )
                anomalies.append(
                    PredictedAnomaly(
                        timestamp=ts,
                        predicted_value=round(value, 4),
                        expected_range_min=round(lower_bound, 4),
                        expected_range_max=round(upper_bound, 4),
                        confidence=round(confidence, 4),
                        severity=severity,
                        description=desc,
                    )
                )

        # 线性回归预测未来 3 个点
        if len(values) >= 2:
            x = list(range(len(values)))
            slope, intercept, r_squared = self._linear_regression(x, values)
            last_mean = means[-1]
            last_std = stds[-1]
            lower_bound = last_mean - self._k * last_std
            upper_bound = last_mean + self._k * last_std

            for step in range(1, 4):
                pred_x = len(values) - 1 + step
                pred_value = slope * pred_x + intercept

                if pred_value < lower_bound or pred_value > upper_bound:
                    distance = abs(pred_value - last_mean) / (last_std + 1e-9)
                    # confidence 结合 R² 与偏离距离
                    confidence = min(
                        0.99, max(0.0, r_squared) * 0.8 + 0.1 * min(distance, 2.0)
                    )
                    severity = self._map_severity(distance)
                    desc = (
                        f"Predicted value {pred_value:.4f} at step +{step} "
                        f"will exceed expected range [{lower_bound:.4f}, {upper_bound:.4f}]. "
                        f"Trend slope={slope:.4f}, R²={r_squared:.4f}."
                    )
                    # 构造未来时间戳（简单在最后一个时间戳后追加标记）
                    last_ts = timestamps[-1] if timestamps else ""
                    pred_ts = f"{last_ts}(+{step})"

                    anomalies.append(
                        PredictedAnomaly(
                            timestamp=pred_ts,
                            predicted_value=round(pred_value, 4),
                            expected_range_min=round(lower_bound, 4),
                            expected_range_max=round(upper_bound, 4),
                            confidence=round(confidence, 4),
                            severity=severity,
                            description=desc,
                        )
                    )

        logger.info(
            "anomaly_detection_complete",
            total_points=len(values),
            anomalies_found=len(anomalies),
            sensitivity=self.sensitivity,
        )

        return anomalies

    def _rolling_stats(
        self, values: list[float], window: int
    ) -> tuple[list[float], list[float]]:
        """Compute rolling mean and standard deviation.

        Args:
            values: 输入数值序列。
            window: 滚动窗口大小。

        Returns:
            (means, stds)，长度与输入序列相同，前 window-1 个位置用整体均值/标准差填充。
        """
        n = len(values)
        means: list[float] = []
        stds: list[float] = []

        for i in range(n):
            start = max(0, i - window + 1)
            subset = values[start : i + 1]
            m = sum(subset) / len(subset)
            # 样本标准差（无偏估计）
            if len(subset) > 1:
                variance = sum((v - m) ** 2 for v in subset) / (len(subset) - 1)
                s = variance ** 0.5
            else:
                s = 0.0
            means.append(m)
            stds.append(s)

        return means, stds

    def _linear_regression(
        self, x: list[float], y: list[float]
    ) -> tuple[float, float, float]:
        """Simple least-squares linear regression.

        Args:
            x: 自变量列表。
            y: 因变量列表。

        Returns:
            (slope, intercept, r_squared)
        """
        n = len(x)
        if n == 0:
            return 0.0, 0.0, 0.0

        mean_x = sum(x) / n
        mean_y = sum(y) / n

        numerator = sum((xi - mean_x) * (yi - mean_y) for xi, yi in zip(x, y))
        denominator = sum((xi - mean_x) ** 2 for xi in x)

        if denominator == 0:
            return 0.0, mean_y, 0.0

        slope = numerator / denominator
        intercept = mean_y - slope * mean_x

        ss_res = sum((yi - (slope * xi + intercept)) ** 2 for xi, yi in zip(x, y))
        ss_tot = sum((yi - mean_y) ** 2 for yi in y)

        if ss_tot == 0:
            r_squared = 1.0 if ss_res == 0 else 0.0
        else:
            r_squared = 1.0 - (ss_res / ss_tot)

        return slope, intercept, r_squared

    def _map_severity(self, distance: float) -> str:
        """Map deviation distance to severity level.

        Args:
            distance: 偏离均值的标准差倍数。

        Returns:
            P0 / P1 / P2
        """
        if distance >= 3.0:
            return "P0"
        elif distance >= 2.0:
            return "P1"
        return "P2"
