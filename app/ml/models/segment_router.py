from app.ml.models.base_score import BaseScoreModel


class SegmentRouter:
    """Routes scoring requests to the appropriate segment model
    based on available data sources for a subject."""

    SEGMENTS = ["full_profile", "mobile_money_heavy", "telecom_only", "base"]

    def __init__(self):
        self.models: dict[str, BaseScoreModel] = {}

    def register_model(self, segment: str, model: BaseScoreModel) -> None:
        self.models[segment] = model

    def determine_segment(self, available_sources: list[str]) -> str:
        source_set = set(available_sources)

        if len(source_set) >= 3:
            return "full_profile"

        if "mobile_money" in source_set and len(source_set) <= 2:
            return "mobile_money_heavy"

        if source_set == {"telecom"} or source_set <= {"telecom", "behavioral"}:
            return "telecom_only"

        return "base"

    def get_model(self, segment: str) -> BaseScoreModel:
        if segment in self.models:
            return self.models[segment]
        # Fallback to base
        if "base" in self.models:
            return self.models["base"]
        raise RuntimeError(f"No model available for segment '{segment}' and no base fallback")

    def route_and_predict(
        self, features: dict[str, float | None], available_sources: list[str]
    ) -> tuple[float, str]:
        """Returns (default_probability, segment_used)."""
        segment = self.determine_segment(available_sources)
        model = self.get_model(segment)
        prob = model.predict_single(features)
        return prob, segment
