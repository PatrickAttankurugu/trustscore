import numpy as np
from sklearn.metrics import roc_auc_score, precision_score, recall_score

from app.ml.models.base_score import BaseScoreModel


class ModelEvaluator:
    def evaluate(self, model: BaseScoreModel, X_test: np.ndarray, y_test: np.ndarray) -> dict:
        probas = model.predict_proba(X_test)
        preds = (probas >= 0.5).astype(int)

        auc_roc = roc_auc_score(y_test, probas)
        gini = 2 * auc_roc - 1

        # KS statistic
        ks_stat = self._ks_statistic(y_test, probas)

        # Precision/recall at thresholds
        thresholds = [0.3, 0.4, 0.5, 0.6, 0.7]
        precision_at = {}
        recall_at = {}
        for t in thresholds:
            preds_t = (probas >= t).astype(int)
            if preds_t.sum() > 0:
                precision_at[f"precision_at_{t}"] = float(precision_score(y_test, preds_t, zero_division=0))
                recall_at[f"recall_at_{t}"] = float(recall_score(y_test, preds_t, zero_division=0))

        # PSI (placeholder — needs reference distribution)
        psi = self._calculate_psi(probas, probas)  # Same dist = 0

        metrics = {
            "auc_roc": float(auc_roc),
            "gini_coefficient": float(gini),
            "ks_statistic": float(ks_stat),
            "psi": float(psi),
            "precision": float(precision_score(y_test, preds, zero_division=0)),
            "recall": float(recall_score(y_test, preds, zero_division=0)),
        }
        metrics.update(precision_at)
        metrics.update(recall_at)
        return metrics

    @staticmethod
    def _ks_statistic(y_true: np.ndarray, y_scores: np.ndarray) -> float:
        """Kolmogorov-Smirnov statistic for model discrimination."""
        pos_scores = np.sort(y_scores[y_true == 1])
        neg_scores = np.sort(y_scores[y_true == 0])

        all_scores = np.sort(np.concatenate([pos_scores, neg_scores]))
        max_ks = 0.0

        for threshold in all_scores:
            tpr = np.mean(pos_scores <= threshold)
            fpr = np.mean(neg_scores <= threshold)
            ks = abs(tpr - fpr)
            if ks > max_ks:
                max_ks = ks

        return max_ks

    @staticmethod
    def _calculate_psi(expected: np.ndarray, actual: np.ndarray, bins: int = 10) -> float:
        """Population Stability Index for distribution drift."""
        breakpoints = np.linspace(0, 1, bins + 1)
        expected_counts = np.histogram(expected, bins=breakpoints)[0]
        actual_counts = np.histogram(actual, bins=breakpoints)[0]

        # Add small constant to avoid division by zero
        expected_pct = (expected_counts + 1) / (len(expected) + bins)
        actual_pct = (actual_counts + 1) / (len(actual) + bins)

        psi = np.sum((actual_pct - expected_pct) * np.log(actual_pct / expected_pct))
        return float(psi)
