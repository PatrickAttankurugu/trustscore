"""
Train the initial model on synthetic data.
Run: docker-compose exec api python -m scripts.train_initial_model
"""
from app.ml.training.trainer import ModelTrainer, FEATURE_NAMES
from app.ml.models.base_score import BaseScoreModel
from pathlib import Path


def main():
    print("Generating synthetic training data...")
    trainer = ModelTrainer()
    X, y = trainer.generate_synthetic_training_data(5000)
    print(f"  Samples: {len(y)}")
    print(f"  Features: {len(FEATURE_NAMES)}")
    print(f"  Default rate: {y.mean():.2%}")

    print("\nTraining model...")
    model, metrics = trainer.train_model(X, y, FEATURE_NAMES, "initial_training")

    print("\nMetrics:")
    for name, value in sorted(metrics.items()):
        print(f"  {name}: {value:.4f}")

    # Save model
    model_dir = Path("models")
    model_dir.mkdir(exist_ok=True)
    model.save(str(model_dir / "base_model.joblib"))
    print(f"\nModel saved to models/base_model.joblib")
    print(f"Model version: {model.model_version}")


if __name__ == "__main__":
    main()
