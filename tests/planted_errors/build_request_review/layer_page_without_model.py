# PLANTS: study_model and variant requests whose model is missing, None, empty or not a string. validate() must name "model" in an error for each.
import copy
BAD_MODELS = [("missing", None), ("none", None), ("empty", ""), ("blank", "  "), ("number", 5)]
