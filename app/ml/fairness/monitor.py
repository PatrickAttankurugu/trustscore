import numpy as np
from collections import defaultdict


class FairnessMonitor:
    """Monitors model fairness across protected attributes."""

    DISPARATE_IMPACT_THRESHOLD = 0.8

    def compute_fairness_metrics(
        self,
        scores: np.ndarray,
        labels: np.ndarray,
        groups: dict[str, np.ndarray],
        approval_threshold: int = 650,
    ) -> dict:
        """Compute fairness metrics across protected groups.

        Args:
            scores: Credit scores (300-850)
            labels: Actual outcomes (0=good, 1=default)
            groups: Dict of attribute_name -> array of group labels per sample
            approval_threshold: Score threshold for approval
        """
        results = {
            "demographic_parity": [],
            "equal_opportunity": [],
            "disparate_impact_ratios": {},
            "passes_threshold": True,
        }

        for attr_name, group_labels in groups.items():
            unique_groups = np.unique(group_labels)
            group_metrics = []
            approval_rates = {}

            for group_val in unique_groups:
                mask = group_labels == group_val
                group_scores = scores[mask]
                group_labels_subset = labels[mask]

                approval_rate = float(np.mean(group_scores >= approval_threshold))
                approval_rates[str(group_val)] = approval_rate

                # True positive rate (for equal opportunity)
                tpr = None
                good_mask = group_labels_subset == 0
                if good_mask.sum() > 0:
                    tpr = float(np.mean(group_scores[good_mask] >= approval_threshold))

                group_metrics.append({
                    "group_name": attr_name,
                    "group_value": str(group_val),
                    "sample_size": int(mask.sum()),
                    "mean_score": float(np.mean(group_scores)),
                    "approval_rate": approval_rate,
                    "true_positive_rate": tpr,
                })

            results["demographic_parity"].extend(group_metrics)
            results["equal_opportunity"].extend(group_metrics)

            # Disparate impact ratio
            if approval_rates:
                max_rate = max(approval_rates.values())
                min_rate = min(approval_rates.values())
                di_ratio = min_rate / max_rate if max_rate > 0 else 0
                results["disparate_impact_ratios"][attr_name] = round(di_ratio, 4)

                if di_ratio < self.DISPARATE_IMPACT_THRESHOLD:
                    results["passes_threshold"] = False

        return results

    def generate_report(self, metrics: dict, model_version: str) -> dict:
        from datetime import datetime, timezone
        return {
            "model_version": model_version,
            "report_date": datetime.now(timezone.utc).isoformat(),
            "demographic_parity": metrics["demographic_parity"],
            "equal_opportunity": metrics["equal_opportunity"],
            "disparate_impact_ratios": metrics["disparate_impact_ratios"],
            "passes_threshold": metrics["passes_threshold"],
            "threshold": self.DISPARATE_IMPACT_THRESHOLD,
        }
