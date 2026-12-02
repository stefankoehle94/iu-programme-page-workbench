# PLANTS: what the `claude -p` command can return when something goes wrong. Each must
# raise an error with a readable reason, never return facts. Not a test.
import json

LOGIN_ERROR = json.dumps({"type": "result", "subtype": "success", "is_error": True,
                          "result": "Not logged in · Please run /login"})
NOT_JSON = "Error: something broke before JSON"
NO_STRUCTURED = json.dumps({"type": "result", "subtype": "success", "is_error": False,
                            "result": "Here are the facts in prose."})
MAX_TURNS = json.dumps({"type": "result", "subtype": "error_max_turns", "is_error": True,
                        "result": ""})
OVERLOADED = json.dumps({"type": "result", "subtype": "success", "is_error": True,
                         "api_error_status": 529, "result": "API Error: Overloaded"})
RATE_LIMIT = json.dumps({"type": "result", "subtype": "success", "is_error": True,
                         "api_error_status": 429,
                         "result": "Claude usage limit reached. Your limit will reset at 5pm"})
