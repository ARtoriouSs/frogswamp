def person_for_user(user_id: str | None, persons: list[tuple[str, str | None]]) -> str | None:
    if not user_id:
        return None
    return next((entity_id for entity_id, person_user_id in persons if person_user_id == user_id), None)


# the bridge keeps this guest's memory apart from the one of unknown voices (guest:voice)
DASHBOARD_GUEST = {"role": "guest", "id": "dashboard"}
HOUSEHOLD = {"role": "home"}


def speaker_for(user_id: str | None, persons: list[tuple[str, str | None]], always_guest: bool = False,
                household: bool = False) -> dict | None:
    """None is an unknown speaker, a guest for the bridge. household: at a voice satellite with guest mode off"""
    if always_guest:
        return dict(DASHBOARD_GUEST)
    person = person_for_user(user_id, persons)
    if person:
        return {"person": person}
    return dict(HOUSEHOLD) if household else None


def channel_for(satellite_id: str | None) -> str:
    return satellite_id.split(".", 1)[-1] if satellite_id else "assist"
