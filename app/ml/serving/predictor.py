import logging
from pathlib import Path

from app.ml.models.base_score import BaseScoreModel
from app.ml.models.segment_router import SegmentRouter
from app.ml.training.trainer import ModelTrainer, FEATURE_NAMES

logger = logging.getLogger(__name__)

_predictor_instance = None
MODEL_DIR = Path("models")


class CreditScorePredictor:
    def __init__(self):
        self.router = SegmentRouter()
        self.is_loaded = False
        self.model_version = "default"

    def load_production_model(self) -> None:
        """Load production model from disk or train a default one."""
        model_path = MODEL_DIR / "base_model.joblib"

        if model_path.exists():
            model = BaseScoreModel()
            model.load(str(model_path))
            self.router.register_model("base", model)
            self.model_version = model.model_version or "loaded"
            logger.info(f"Loaded production model version: {self.model_version}")
        else:
            logger.warning("No saved model found. Training default model on synthetic data.")
            self._train_default_model()

        self.is_loaded = True

    def _train_default_model(self) -> None:
        trainer = ModelTrainer()
        X, y = trainer.generate_synthetic_training_data(5000)
        model, metrics = trainer.train_model(X, y, FEATURE_NAMES, "default_training")

        MODEL_DIR.mkdir(parents=True, exist_ok=True)
        model.save(str(MODEL_DIR / "base_model.joblib"))

        self.router.register_model("base", model)
        # Register same model for all segments as default
        for segment in SegmentRouter.SEGMENTS:
            self.router.register_model(segment, model)

        self.model_version = model.model_version
        logger.info(f"Default model trained. AUC: {metrics.get('auc_roc', 'N/A')}")

    def predict(
        self, features: dict[str, float | None], available_sources: list[str]
    ) -> dict:
        if not self.is_loaded:
            self.load_production_model()

        prob, segment = self.router.route_and_predict(features, available_sources)
        score = BaseScoreModel.probability_to_score(prob)
        risk_tier = BaseScoreModel.score_to_risk_tier(score)

        # Confidence based on data completeness
        non_null = sum(1 for v in features.values() if v is not None)
        confidence = min(non_null / len(FEATURE_NAMES), 1.0)

        return {
            "score": score,
            "confidence": round(confidence, 3),
            "risk_tier": risk_tier,
            "segment_used": segment,
            "model_version": self.model_version,
            "default_probability": round(prob, 4),
        }


def get_predictor() -> CreditScorePredictor:
    global _predictor_instance
    if _predictor_instance is None:
        _predictor_instance = CreditScorePredictor()
        _predictor_instance.load_production_model()
    return _predictor_instance
