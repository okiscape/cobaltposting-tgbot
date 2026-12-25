from datetime import datetime

from utils import config


def nowdtts():
    """**Now**<b>D</b>ate**T**ime**T**ime**S**tamp"""
    return round(datetime.now(config.defaultTimezone).timestamp())


def nowdt():
    return datetime.now(config.defaultTimezone)


def datetime_from_timestamp(timestamp: int | float):
    return datetime.fromtimestamp(timestamp, config.defaultTimezone)


def escapeHtml(text):
    return str(text).replace("<", "&lt;").replace(">", "&gt;")


def format_uptime(since: datetime) -> str:
    total = max(0, int((nowdt() - since).total_seconds()))
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, seconds = divmod(rem, 60)
    parts: list[str] = []
    if days:
        parts.append(f"{days}d")
    if hours or days:
        parts.append(f"{hours}h")
    parts.append(f"{minutes}m{seconds}s")
    return " ".join(parts)
