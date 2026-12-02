# PLANTS: keyword volumes older than 30 days while refresh is NOT approved (and approved
# without a cap). The loop must NOT pass --volume live (no spend); it must raise an exception.
VOLUME_REFRESH_VARIANTS = [
    {"approved": False, "approve_usd": 0.1},
    {"approved": True, "approve_usd": None},
    {"approved": False, "approve_usd": None},
]
