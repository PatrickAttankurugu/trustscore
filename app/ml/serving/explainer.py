import numpy as np
import logging

from app.ml.models.base_score import BaseScoreModel
from app.ml.training.trainer import FEATURE_NAMES

logger = logging.getLogger(__name__)

FACTOR_TEMPLATES = {
    "txn_count_30d": {
        "en": "Transaction activity over 30 days",
        "fr": "Activite de transaction sur 30 jours",
    },
    "txn_count_60d": {
        "en": "Transaction activity over 60 days",
        "fr": "Activite de transaction sur 60 jours",
    },
    "txn_count_90d": {
        "en": "Transaction activity over 90 days",
        "fr": "Activite de transaction sur 90 jours",
    },
    "txn_avg_amount": {
        "en": "Average transaction amount",
        "fr": "Montant moyen des transactions",
    },
    "txn_median_amount": {
        "en": "Typical transaction size",
        "fr": "Taille typique des transactions",
    },
    "txn_std_amount": {
        "en": "Transaction amount variability",
        "fr": "Variabilite du montant des transactions",
    },
    "txn_velocity": {
        "en": "Change in transaction frequency",
        "fr": "Changement de frequence des transactions",
    },
    "incoming_outgoing_ratio": {
        "en": "Balance between incoming and outgoing funds",
        "fr": "Equilibre entre fonds entrants et sortants",
    },
    "unique_counterparties_30d": {
        "en": "Diversity of financial contacts",
        "fr": "Diversite des contacts financiers",
    },
    "utility_payment_streak": {
        "en": "Consecutive on-time utility payments",
        "fr": "Paiements consecutifs de services publics a temps",
    },
    "payment_regularity_score": {
        "en": "Consistency of payment timing",
        "fr": "Regularite des paiements",
    },
    "missed_payment_count_90d": {
        "en": "Missed payments in recent period",
        "fr": "Paiements manques dans la periode recente",
    },
    "airtime_purchase_regularity": {
        "en": "Regularity of airtime purchases",
        "fr": "Regularite des achats de credit telephonique",
    },
    "unique_contacts_30d": {
        "en": "Communication network size",
        "fr": "Taille du reseau de communication",
    },
    "p2p_transfer_diversity": {
        "en": "Peer-to-peer transfer network breadth",
        "fr": "Etendue du reseau de transferts pair-a-pair",
    },
    "network_score": {
        "en": "Overall social and financial network strength",
        "fr": "Force globale du reseau social et financier",
    },
    "primary_device_tenure": {
        "en": "Duration on primary device",
        "fr": "Duree sur l'appareil principal",
    },
    "location_stability": {
        "en": "Consistency of transaction locations",
        "fr": "Coherence des lieux de transaction",
    },
    "active_days_ratio_30d": {
        "en": "Frequency of daily activity",
        "fr": "Frequence d'activite quotidienne",
    },
    "night_transaction_ratio": {
        "en": "Proportion of nighttime transactions",
        "fr": "Proportion des transactions nocturnes",
    },
}


class ScoreExplainer:
    def explain(
        self,
        model: BaseScoreModel,
        features: dict[str, float | None],
        feature_names: list[str] | None = None,
    ) -> list[dict]:
        """Generate feature contributions using SHAP or feature importance fallback."""
        feature_names = feature_names or FEATURE_NAMES
        values = [features.get(n, 0.0) or 0.0 for n in feature_names]
        X = np.array([values])

        try:
            import shap
            explainer_obj = shap.TreeExplainer(model.model)
            shap_values = explainer_obj.shap_values(X)
            contributions = shap_values[0] if isinstance(shap_values, list) else shap_values[0]
        except Exception:
            logger.warning("SHAP unavailable, using feature importance fallback")
            importance = model.get_feature_importance()
            contributions = np.array([importance.get(n, 0.0) for n in feature_names])

        factors = []
        for i, name in enumerate(feature_names):
            impact = float(contributions[i])
            template = FACTOR_TEMPLATES.get(name, {"en": name, "fr": name})
            category = self._feature_category(name)
            factors.append({
                "feature_name": name,
                "description": template["en"],
                "impact": round(impact, 4),
                "category": category,
            })

        # Sort by absolute impact
        factors.sort(key=lambda f: abs(f["impact"]), reverse=True)
        return factors

    def get_top_factors(self, factors: list[dict], n: int = 5) -> list[dict]:
        return factors[:n]

    def generate_summary(self, factors: list[dict], language: str = "en") -> str:
        top = factors[:5]
        if not top:
            return "Insufficient data to generate explanation." if language == "en" else "Donnees insuffisantes pour generer une explication."

        positive = [f for f in top if f["impact"] > 0]
        negative = [f for f in top if f["impact"] < 0]

        parts = []
        if positive:
            names = [
                FACTOR_TEMPLATES.get(f["feature_name"], {}).get(language, f["feature_name"])
                for f in positive
            ]
            if language == "en":
                parts.append(f"Score positively influenced by: {', '.join(names)}.")
            else:
                parts.append(f"Score influence positivement par: {', '.join(names)}.")

        if negative:
            names = [
                FACTOR_TEMPLATES.get(f["feature_name"], {}).get(language, f["feature_name"])
                for f in negative
            ]
            if language == "en":
                parts.append(f"Score negatively influenced by: {', '.join(names)}.")
            else:
                parts.append(f"Score influence negativement par: {', '.join(names)}.")

        return " ".join(parts)

    @staticmethod
    def _feature_category(feature_name: str) -> str:
        if feature_name.startswith("txn_") or feature_name.startswith("incoming_"):
            return "transaction"
        if feature_name.startswith(("utility_", "payment_", "missed_", "airtime_")):
            return "payment_consistency"
        if feature_name.startswith(("unique_contacts", "p2p_", "network_")):
            return "network"
        return "behavioral"
