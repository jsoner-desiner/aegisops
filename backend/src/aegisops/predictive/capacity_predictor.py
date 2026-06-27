"""Capacity trend predictor using simple linear regression.

Provides time-series trend analysis and future capacity forecasting
for monitored instances and metrics.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from aegisops import logger


@dataclass
class CapacityPrediction:
    """Capacity prediction result for a single instance-metric pair."""

    instance_id: str = ""
    metric_name: str = ""
    current_value: float = 0.0
    predicted_values: list[dict[str, Any]] = field(default_factory=list)
    trend: str = "stable"  # increasing, decreasing, stable
    slope: float = 0.0
    r_squared: float = 0.0
    alert_threshold: float | None = None
    days_to_threshold: int | None = None
    recommendation: str = ""


class CapacityPredictor:
    """Predict capacity trends using least-squares linear regression.

    基于历史时间序列数据拟合线性趋势，预测未来 7 天指标走向，
    并评估达到告警阈值所需时间。
    """

    def __init__(self, history_window_days: int = 30) -> None:
        """Initialize predictor.

        Args:
            history_window_days: 用于拟合趋势的历史数据窗口天数。
        """
        self.history_window_days = history_window_days

    async def predict(
        self,
        instance_id: str,
        metric_name: str,
        history: list[dict[str, Any]],
        alert_threshold: float | None = None,
    ) -> CapacityPrediction:
        """Predict capacity trend for the given metric history.

        Args:
            instance_id: 实例标识。
            metric_name: 指标名称（如 cpu_usage, memory_usage）。
            history: 历史数据列表，每项包含 timestamp (ISO 格式) 和 value。
            alert_threshold: 可选的告警阈值，用于计算预计触达天数。

        Returns:
            CapacityPrediction 包含趋势分析、预测值与建议。
        """
        if not history:
            logger.warning(
                "capacity_predict_empty_history",
                instance_id=instance_id,
                metric_name=metric_name,
            )
            return CapacityPrediction(
                instance_id=instance_id,
                metric_name=metric_name,
                recommendation="No historical data available for prediction.",
            )

        # 按时间排序并提取数值
        sorted_history = sorted(history, key=lambda x: x.get("timestamp", ""))
        values = [float(item["value"]) for item in sorted_history if "value" in item]

        if len(values) < 2:
            logger.warning(
                "capacity_predict_insufficient_data",
                instance_id=instance_id,
                metric_name=metric_name,
                points=len(values),
            )
            return CapacityPrediction(
                instance_id=instance_id,
                metric_name=metric_name,
                current_value=values[-1] if values else 0.0,
                recommendation="Insufficient data points for trend prediction.",
            )

        # 以天数为自变量（最近一天为 x=0，向前递增）
        x = list(range(len(values)))
        slope, intercept, r_squared = self._linear_regression(x, values)

        # 判断趋势方向
        if slope > 0.01:
            trend = "increasing"
        elif slope < -0.01:
            trend = "decreasing"
        else:
            trend = "stable"

        current_value = values[-1]

        # 预测未来 7 天
        predicted_values: list[dict[str, Any]] = []
        last_date = datetime.utcnow()
        for day in range(1, 8):
            pred_x = len(values) - 1 + day
            pred_value = slope * pred_x + intercept
            pred_date = last_date + timedelta(days=day)
            predicted_values.append(
                {
                    "date": pred_date.strftime("%Y-%m-%d"),
                    "predicted_value": round(pred_value, 4),
                }
            )

        # 计算预计多少天后达到阈值
        days_to_threshold: int | None = None
        if alert_threshold is not None and slope != 0:
            last_x = len(values) - 1
            # 解 slope * (last_x + days) + intercept = threshold
            days = (alert_threshold - (slope * last_x + intercept)) / slope
            if days > 0:
                days_to_threshold = int(days)

        # 生成建议文本
        recommendation = self._generate_recommendation(
            trend=trend,
            slope=slope,
            r_squared=r_squared,
            days_to_threshold=days_to_threshold,
            alert_threshold=alert_threshold,
        )

        prediction = CapacityPrediction(
            instance_id=instance_id,
            metric_name=metric_name,
            current_value=round(current_value, 4),
            predicted_values=predicted_values,
            trend=trend,
            slope=round(slope, 6),
            r_squared=round(r_squared, 4),
            alert_threshold=alert_threshold,
            days_to_threshold=days_to_threshold,
            recommendation=recommendation,
        )

        logger.info(
            "capacity_prediction_complete",
            instance_id=instance_id,
            metric_name=metric_name,
            trend=trend,
            slope=slope,
            r_squared=r_squared,
        )

        return prediction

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

        # 计算 R²
        ss_res = sum((yi - (slope * xi + intercept)) ** 2 for xi, yi in zip(x, y))
        ss_tot = sum((yi - mean_y) ** 2 for yi in y)

        if ss_tot == 0:
            r_squared = 1.0 if ss_res == 0 else 0.0
        else:
            r_squared = 1.0 - (ss_res / ss_tot)

        return slope, intercept, r_squared

    def _generate_recommendation(
        self,
        trend: str,
        slope: float,
        r_squared: float,
        days_to_threshold: int | None,
        alert_threshold: float | None,
    ) -> str:
        """Generate human-readable recommendation text."""
        parts: list[str] = []

        if trend == "increasing":
            parts.append("Metric is on an upward trend.")
        elif trend == "decreasing":
            parts.append("Metric is on a downward trend.")
        else:
            parts.append("Metric is stable with no significant trend.")

        if r_squared < 0.3:
            parts.append("Low confidence in trend prediction (R² < 0.3).")
        elif r_squared < 0.7:
            parts.append("Moderate confidence in trend prediction.")
        else:
            parts.append("High confidence in trend prediction.")

        if alert_threshold is not None and days_to_threshold is not None:
            parts.append(
                f"Estimated {days_to_threshold} days until threshold ({alert_threshold}) is reached."
            )
        elif alert_threshold is not None and trend == "increasing":
            parts.append(
                f"Threshold ({alert_threshold}) may be reached; monitor closely."
            )

        return " ".join(parts)
