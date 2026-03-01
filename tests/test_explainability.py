"""Tests for score explainability."""
from app.ml.serving.explainer import ScoreExplainer, FACTOR_TEMPLATES
from app.ml.training.trainer import ModelTrainer, FEATURE_NAMES


def test_factor_templates_complete():
    """All features should have explanation templates."""
    for name in FEATURE_NAMES:
        assert name in FACTOR_TEMPLATES, f"Missing template for {name}"
        assert "en" in FACTOR_TEMPLATES[name]
        assert "fr" in FACTOR_TEMPLATES[name]


def test_explain_returns_all_features():
    trainer = ModelTrainer()
    X, y = trainer.generate_synthetic_training_data(200)
    from app.ml.models.base_score import BaseScoreModel
    model = BaseScoreModel()
    model.train(X, y, FEATURE_NAMES)

    features = {name: 1.0 for name in FEATURE_NAMES}
    explainer = ScoreExplainer()
    factors = explainer.explain(model, features)

    assert len(factors) == len(FEATURE_NAMES)
    assert all("feature_name" in f for f in factors)
    assert all("impact" in f for f in factors)
    assert all("category" in f for f in factors)


def test_generate_summary_english():
    explainer = ScoreExplainer()
    factors = [
        {"feature_name": "txn_count_90d", "description": "Transaction activity", "impact": 0.5, "category": "transaction"},
        {"feature_name": "missed_payment_count_90d", "description": "Missed payments", "impact": -0.3, "category": "payment_consistency"},
    ]
    summary = explainer.generate_summary(factors, "en")
    assert "positively" in summary
    assert "negatively" in summary


def test_generate_summary_french():
    explainer = ScoreExplainer()
    factors = [
        {"feature_name": "txn_count_90d", "description": "Test", "impact": 0.5, "category": "transaction"},
    ]
    summary = explainer.generate_summary(factors, "fr")
    assert "positivement" in summary
