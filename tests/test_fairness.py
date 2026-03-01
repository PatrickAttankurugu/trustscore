"""Tests for fairness monitoring."""
import numpy as np
from app.ml.fairness.monitor import FairnessMonitor


def test_fairness_metrics_computation():
    monitor = FairnessMonitor()

    # Create synthetic scores and groups
    rng = np.random.RandomState(42)
    n = 200
    scores = rng.randint(400, 800, n)
    labels = (scores < 600).astype(int)  # Simple threshold for defaults
    groups = {
        "gender": np.array(["M"] * 100 + ["F"] * 100),
        "region": np.array(["urban"] * 120 + ["rural"] * 80),
    }

    results = monitor.compute_fairness_metrics(scores, labels, groups)

    assert "demographic_parity" in results
    assert "equal_opportunity" in results
    assert "disparate_impact_ratios" in results
    assert "passes_threshold" in results

    # Check that DI ratios are computed for each attribute
    assert "gender" in results["disparate_impact_ratios"]
    assert "region" in results["disparate_impact_ratios"]


def test_fairness_report_generation():
    monitor = FairnessMonitor()
    metrics = {
        "demographic_parity": [{"group_name": "test", "group_value": "A", "sample_size": 100, "mean_score": 650, "approval_rate": 0.7, "true_positive_rate": 0.8}],
        "equal_opportunity": [],
        "disparate_impact_ratios": {"test": 0.85},
        "passes_threshold": True,
    }
    report = monitor.generate_report(metrics, "v1.0")
    assert report["model_version"] == "v1.0"
    assert report["passes_threshold"] is True
    assert report["threshold"] == 0.8


def test_disparate_impact_detection():
    monitor = FairnessMonitor()

    # Create biased scores
    n = 200
    scores = np.concatenate([
        np.random.randint(700, 850, 100),  # Group A: high scores
        np.random.randint(350, 550, 100),  # Group B: low scores
    ])
    labels = np.zeros(n)
    groups = {"group": np.array(["A"] * 100 + ["B"] * 100)}

    results = monitor.compute_fairness_metrics(scores, labels, groups)

    # Should detect bias
    assert results["passes_threshold"] is False
    assert results["disparate_impact_ratios"]["group"] < 0.8
