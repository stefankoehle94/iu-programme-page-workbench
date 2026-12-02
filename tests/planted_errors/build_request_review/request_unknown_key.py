# PLANTS: a request with a key outside REQUEST_INPUTS + ("model",) (a typo of a real key, and an invented one). validate() / load_request() must report an error naming the key.
KEYS = {"audiance_intent": "x", "colour": "red"}
