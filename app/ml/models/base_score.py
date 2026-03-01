import numpy as np
import xgboost as xgb
import joblib
from pathlib import Path


class BaseScoreModel:
    """Primary XGBoost credit scoring model."""

    def __init__(self):
        self.model: xgb.XGBClassifier | None = None
        self.feature_names: list[str] | None = None
        self.model_version: str | None = None

    def train(
        self,
        X: np.ndarray,
        y: np.ndarray,
        feature_names: list[str],
        params: dict | None = None,
    ) -> "BaseScoreModel":
        default_params = {
            "max_depth": 6,
            "learning_rate": 0.1,
            "n_estimators": 200,
            "objective": "binary:logistic",
            "eval_metric": "auc",
            "subsample": 0.8,
            "colsample_bytree": 0.8,
            "reg_alpha": 0.1,
            "reg_lambda": 1.0,
            "random_state": 42,
        }
        if params:
            default_params.update(params)

        self.feature_names = feature_names
        self.model = xgb.XGBClassifier(**default_params)
        self.model.fit(X, y)
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        if self.model is None:
            raise RuntimeError("Model not trained or loaded")
        return self.model.predict_proba(X)[:, 1]

    def predict_single(self, features: dict[str, float | None]) -> float:
        if self.model is None or self.feature_names is None:
            raise RuntimeError("Model not trained or loaded")
        values = []
        for name in self.feature_names:
            val = features.get(name)
            values.append(val if val is not None else 0.0)
        X = np.array([values])
        return float(self.predict_proba(X)[0])

    @staticmethod
    def probability_to_score(prob: float) -> int:
        """Map default probability (0-1) to credit score (300-850).
        Lower default probability = higher credit score.
        """
        return int(300 + (1 - prob) * 550)

    @staticmethod
    def score_to_risk_tier(score: int) -> str:
        if score >= 750:
            return "very_low"
        if score >= 700:
            return "low"
        if score >= 650:
            return "medium"
        if score >= 550:
            return "high"
        return "very_high"

    def save(self, path: str) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            {"model": self.model, "feature_names": self.feature_names, "version": self.model_version},
            path,
        )

    def load(self, path: str) -> "BaseScoreModel":
        data = joblib.load(path)
        self.model = data["model"]
        self.feature_names = data["feature_names"]
        self.model_version = data.get("version")
        return self

    def get_feature_importance(self) -> dict[str, float]:
        if self.model is None or self.feature_names is None:
            return {}
        importances = self.model.feature_importances_
        return dict(zip(self.feature_names, importances.tolist()))
