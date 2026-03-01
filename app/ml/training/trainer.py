import numpy as np
import logging
from datetime import datetime, timezone

from sklearn.model_selection import train_test_split

from app.ml.models.base_score import BaseScoreModel
from app.ml.training.evaluator import ModelEvaluator
from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

FEATURE_NAMES = [
    "txn_count_30d", "txn_count_60d", "txn_count_90d",
    "txn_avg_amount", "txn_median_amount", "txn_std_amount",
    "txn_velocity", "incoming_outgoing_ratio", "unique_counterparties_30d",
    "utility_payment_streak", "payment_regularity_score",
    "missed_payment_count_90d", "airtime_purchase_regularity",
    "unique_contacts_30d", "p2p_transfer_diversity", "network_score",
    "primary_device_tenure", "location_stability",
    "active_days_ratio_30d", "night_transaction_ratio",
]


class ModelTrainer:
    def __init__(self):
        self.evaluator = ModelEvaluator()

    def train_model(
        self,
        X: np.ndarray,
        y: np.ndarray,
        feature_names: list[str] | None = None,
        experiment_name: str = "trustscore_training",
        model_params: dict | None = None,
    ) -> tuple[BaseScoreModel, dict]:
        feature_names = feature_names or FEATURE_NAMES

        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.2, random_state=42, stratify=y
        )

        model = BaseScoreModel()
        version = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        model.model_version = version

        # Try MLflow logging
        try:
            import mlflow
            mlflow.set_tracking_uri(settings.mlflow_tracking_uri)
            mlflow.set_experiment(experiment_name)

            with mlflow.start_run(run_name=f"train_{version}"):
                model.train(X_train, y_train, feature_names, model_params)
                metrics = self.evaluator.evaluate(model, X_test, y_test)

                mlflow.log_params(model_params or {})
                mlflow.log_metrics(metrics)
                mlflow.xgboost.log_model(model.model, "model")

                logger.info(f"Model {version} trained. AUC: {metrics.get('auc_roc', 'N/A')}")
        except Exception as e:
            logger.warning(f"MLflow unavailable ({e}), training without tracking")
            model.train(X_train, y_train, feature_names, model_params)
            metrics = self.evaluator.evaluate(model, X_test, y_test)

        return model, metrics

    def champion_challenger(
        self,
        new_model: BaseScoreModel,
        current_model: BaseScoreModel,
        X_test: np.ndarray,
        y_test: np.ndarray,
    ) -> tuple[BaseScoreModel, str]:
        """Compare models. Returns (winner, reason)."""
        new_metrics = self.evaluator.evaluate(new_model, X_test, y_test)
        current_metrics = self.evaluator.evaluate(current_model, X_test, y_test)

        new_auc = new_metrics.get("auc_roc", 0)
        current_auc = current_metrics.get("auc_roc", 0)

        if new_auc > current_auc + 0.005:  # Must beat by margin
            return new_model, f"New model wins: AUC {new_auc:.4f} vs {current_auc:.4f}"
        return current_model, f"Current model retained: AUC {current_auc:.4f} vs new {new_auc:.4f}"

    @staticmethod
    def generate_synthetic_training_data(n_samples: int = 5000) -> tuple[np.ndarray, np.ndarray]:
        """Generate realistic synthetic labeled data for initial model training."""
        rng = np.random.RandomState(42)
        n_features = len(FEATURE_NAMES)
        X = np.zeros((n_samples, n_features))

        # Generate correlated features
        # Good borrowers: high activity, consistent payments, stable behavior
        n_good = int(n_samples * 0.6)
        n_bad = n_samples - n_good

        for i, segment in [(0, "good"), (n_good, "bad")]:
            n = n_good if segment == "good" else n_bad
            mult = 1.0 if segment == "good" else 0.4

            X[i:i+n, 0] = rng.poisson(20 * mult, n)       # txn_count_30d
            X[i:i+n, 1] = rng.poisson(40 * mult, n)       # txn_count_60d
            X[i:i+n, 2] = rng.poisson(60 * mult, n)       # txn_count_90d
            X[i:i+n, 3] = rng.exponential(50 * mult, n)   # txn_avg_amount
            X[i:i+n, 4] = rng.exponential(40 * mult, n)   # txn_median_amount
            X[i:i+n, 5] = rng.exponential(20, n)           # txn_std_amount
            X[i:i+n, 6] = rng.uniform(0.5 * mult, 2, n)   # txn_velocity
            X[i:i+n, 7] = rng.uniform(0.3, 2.0 * mult, n) # incoming_outgoing_ratio
            X[i:i+n, 8] = rng.poisson(8 * mult, n)        # unique_counterparties_30d
            X[i:i+n, 9] = rng.poisson(5 * mult, n)        # utility_payment_streak
            X[i:i+n, 10] = rng.beta(5 * mult, 2, n)       # payment_regularity_score
            X[i:i+n, 11] = rng.poisson(1 / mult, n)       # missed_payment_count_90d
            X[i:i+n, 12] = rng.beta(4 * mult, 2, n)       # airtime_purchase_regularity
            X[i:i+n, 13] = rng.poisson(15 * mult, n)      # unique_contacts_30d
            X[i:i+n, 14] = rng.poisson(10 * mult, n)      # p2p_transfer_diversity
            X[i:i+n, 15] = rng.exponential(10 * mult, n)  # network_score
            X[i:i+n, 16] = rng.uniform(30 * mult, 365, n) # primary_device_tenure
            X[i:i+n, 17] = rng.beta(5 * mult, 2, n)       # location_stability
            X[i:i+n, 18] = rng.beta(5 * mult, 2, n)       # active_days_ratio_30d
            X[i:i+n, 19] = rng.beta(2, 5, n)              # night_transaction_ratio

        y = np.concatenate([np.zeros(n_good), np.ones(n_bad)])  # 0=good, 1=default

        # Shuffle
        indices = rng.permutation(n_samples)
        return X[indices], y[indices]
