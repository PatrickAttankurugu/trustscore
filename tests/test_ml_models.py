"""Tests for ML model training and prediction."""
import numpy as np
import tempfile
import os

from app.ml.models.base_score import BaseScoreModel
from app.ml.models.segment_router import SegmentRouter
from app.ml.training.trainer import ModelTrainer, FEATURE_NAMES
from app.ml.training.evaluator import ModelEvaluator


def test_synthetic_data_generation():
    trainer = ModelTrainer()
    X, y = trainer.generate_synthetic_training_data(100)
    assert X.shape == (100, len(FEATURE_NAMES))
    assert y.shape == (100,)
    assert set(np.unique(y)) == {0.0, 1.0}


def test_model_train_and_predict():
    trainer = ModelTrainer()
    X, y = trainer.generate_synthetic_training_data(500)
    model, metrics = trainer.train_model(X, y, FEATURE_NAMES, "test_experiment")

    assert model.model is not None
    assert "auc_roc" in metrics
    assert 0.0 <= metrics["auc_roc"] <= 1.0


def test_probability_to_score():
    assert BaseScoreModel.probability_to_score(0.0) == 850
    assert BaseScoreModel.probability_to_score(1.0) == 300
    assert BaseScoreModel.probability_to_score(0.5) == 575


def test_score_to_risk_tier():
    assert BaseScoreModel.score_to_risk_tier(800) == "very_low"
    assert BaseScoreModel.score_to_risk_tier(720) == "low"
    assert BaseScoreModel.score_to_risk_tier(660) == "medium"
    assert BaseScoreModel.score_to_risk_tier(580) == "high"
    assert BaseScoreModel.score_to_risk_tier(400) == "very_high"


def test_model_save_and_load():
    trainer = ModelTrainer()
    X, y = trainer.generate_synthetic_training_data(200)
    model, _ = trainer.train_model(X, y, FEATURE_NAMES, "test_save")
    model.model_version = "test_v1"

    with tempfile.NamedTemporaryFile(suffix=".joblib", delete=False) as f:
        path = f.name

    try:
        model.save(path)
        loaded = BaseScoreModel()
        loaded.load(path)
        assert loaded.model_version == "test_v1"
        assert loaded.feature_names == FEATURE_NAMES

        # Predictions should match
        X_test = X[:5]
        orig_preds = model.predict_proba(X_test)
        loaded_preds = loaded.predict_proba(X_test)
        np.testing.assert_array_almost_equal(orig_preds, loaded_preds)
    finally:
        os.unlink(path)


def test_segment_router():
    router = SegmentRouter()
    assert router.determine_segment(["mobile_money", "telecom", "utility"]) == "full_profile"
    assert router.determine_segment(["mobile_money"]) == "mobile_money_heavy"
    assert router.determine_segment(["mobile_money", "behavioral"]) == "mobile_money_heavy"
    assert router.determine_segment(["telecom"]) == "telecom_only"
    assert router.determine_segment(["utility"]) == "base"


def test_evaluator_metrics():
    evaluator = ModelEvaluator()
    trainer = ModelTrainer()
    X, y = trainer.generate_synthetic_training_data(500)
    model, _ = trainer.train_model(X, y, FEATURE_NAMES, "test_eval")

    from sklearn.model_selection import train_test_split
    _, X_test, _, y_test = train_test_split(X, y, test_size=0.3, random_state=42)
    metrics = evaluator.evaluate(model, X_test, y_test)

    assert "auc_roc" in metrics
    assert "gini_coefficient" in metrics
    assert "ks_statistic" in metrics
    assert metrics["gini_coefficient"] == 2 * metrics["auc_roc"] - 1
