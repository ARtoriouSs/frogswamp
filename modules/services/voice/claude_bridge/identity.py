import re


def person_for_user(user_id: str | None, persons: list[tuple[str, str | None]]) -> str | None:
    if not user_id:
        return None
    return next((entity_id for entity_id, person_user_id in persons if person_user_id == user_id), None)


def channel_for(satellite_id: str | None, device_name: str | None) -> str:
    if satellite_id:
        return satellite_id.split(".", 1)[-1]
    slug = re.sub(r"[^a-z0-9]+", "_", (device_name or "").lower()).strip("_")
    return slug or "assist"
