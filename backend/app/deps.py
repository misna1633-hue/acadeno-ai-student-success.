from .ml.predictor import Predictor

_state: dict = {}


def set_predictor(p: Predictor):
    _state["predictor"] = p


def get_predictor() -> Predictor:
    return _state["predictor"]
