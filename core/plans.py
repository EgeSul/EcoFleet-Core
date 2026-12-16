# Plan başına kota sınırları. None = sınırsız.
PLAN_LIMITS: dict[str, dict[str, int | None]] = {
    "demo": {"users": 5, "vehicles": 50},
    "basic": {"users": 50, "vehicles": 1000},
    "pro": {"users": 200, "vehicles": 5000},
    "enterprise": {"users": None, "vehicles": None},
}
