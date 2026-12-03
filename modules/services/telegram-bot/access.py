import json
import logging
import os
import tempfile
import time

GUEST_DAYS = 3
PENDING_DAYS = 3
REQUESTS_PER_HOUR = 5

DAY = 86400
HOUR = 3600

log = logging.getLogger("telegram-bot.access")

PERMISSIONS = {
    "owner": {"chat", "file", "status", "guests", "print"},
    "partner": {"chat", "file", "status", "print"},
    "guest": {"chat"},
}


def _to_id(value):
    # an unset or invalid ID is None and never matches anyone
    if isinstance(value, bool):
        return None
    try:
        return int(value) or None
    except (TypeError, ValueError):
        return None


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _id_map(raw, required_number=None):
    if not isinstance(raw, dict):
        raise ValueError("not a dict")
    result = {}
    for key, value in raw.items():
        if not isinstance(value, dict):
            raise ValueError("entry not a dict")
        if required_number and not _is_number(value.get(required_number)):
            raise ValueError("bad number")
        result[int(key)] = value
    return result


class Access:
    def __init__(self, people, state_file, clock=time.time):
        self.owner = _to_id(people.get("owner"))
        self.partner = _to_id(people.get("partner"))
        self.state_file = state_file
        self.clock = clock
        self.guests = {}
        self.banned = {}
        self.pending = {}
        self.requests = []
        self._load()

    def _load(self):
        try:
            with open(self.state_file) as file:
                raw = json.load(file)
            if not isinstance(raw, dict):
                raise ValueError("not a dict")
            requests = raw.get("requests", [])
            if not isinstance(requests, list) or not all(_is_number(stamp) for stamp in requests):
                raise ValueError("bad requests")
            self.guests = _id_map(raw.get("guests", {}), "until")
            self.banned = _id_map(raw.get("banned", {}))
            self.pending = _id_map(raw.get("pending", {}), "at")
            self.requests = [float(stamp) for stamp in requests]
        except FileNotFoundError:
            pass
        except OSError as error:
            log.warning("access state unreadable, starting empty: %s", type(error).__name__)
            self.guests, self.banned, self.pending, self.requests = {}, {}, {}, []
        except (ValueError, TypeError, AttributeError) as error:
            self._set_aside(error)
            self.guests, self.banned, self.pending, self.requests = {}, {}, {}, []
        self._prune()

    def _set_aside(self, error):
        # keep the broken file for a look later, the next save would overwrite it
        bad = f"{self.state_file}.bad"
        try:
            os.replace(self.state_file, bad)
        except OSError as rename_error:
            log.warning(
                "access state broken (%s), starting empty, not moved: %s",
                type(error).__name__,
                type(rename_error).__name__,
            )
            return
        log.warning("access state broken (%s), starting empty, old file moved to %s", type(error).__name__, bad)

    def _save(self):
        raw = {
            "guests": {str(key): value for key, value in self.guests.items()},
            "banned": {str(key): value for key, value in self.banned.items()},
            "pending": {str(key): value for key, value in self.pending.items()},
            "requests": self.requests,
        }
        directory = os.path.dirname(self.state_file) or "."
        descriptor, temp_path = tempfile.mkstemp(dir=directory, prefix=".access-")
        try:
            with os.fdopen(descriptor, "w") as file:
                json.dump(raw, file)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temp_path, self.state_file)
        except BaseException:
            if os.path.exists(temp_path):
                os.unlink(temp_path)
            raise

    def _is_home(self, user_id):
        return user_id is not None and user_id in (self.owner, self.partner)

    def _is_owner(self, user_id):
        return user_id is not None and user_id == self.owner

    def _prune(self):
        now = self.clock()
        changed = False
        for user_id in [uid for uid, guest in self.guests.items() if guest["until"] <= now or self._is_home(uid)]:
            del self.guests[user_id]
            changed = True
        for user_id in [uid for uid, item in self.pending.items() if item["at"] + PENDING_DAYS * DAY <= now or self._is_home(uid)]:
            del self.pending[user_id]
            changed = True
        for user_id in [uid for uid in self.banned if self._is_home(uid)]:
            del self.banned[user_id]
            changed = True
        recent = [stamp for stamp in self.requests if stamp > now - HOUR]
        if len(recent) != len(self.requests):
            self.requests = recent
            changed = True
        if changed:
            try:
                self._save()
            except OSError as error:
                log.warning("access state not saved: %s", type(error).__name__)

    def role(self, user_id):
        user_id = _to_id(user_id)
        self._prune()
        if user_id is None:
            return "stranger"
        if user_id == self.owner:
            return "owner"
        if user_id == self.partner:
            return "partner"
        if user_id in self.banned:
            return "banned"
        if user_id in self.guests:
            return "guest"
        return "stranger"

    def can(self, user_id, action):
        return action in PERMISSIONS.get(self.role(user_id), set())

    def audience(self, kind):
        """Chat ids for one audience name or a list of them, each id once"""
        self._prune()
        groups = {
            "home": [self.owner, self.partner],
            "system": [self.owner],
            "admin": [self.owner],
            "partner": [self.partner],
            "guest": list(self.guests),
        }
        ids = []
        for name in [kind] if isinstance(kind, str) else kind:
            ids += [user_id for user_id in groups.get(name, []) if user_id and user_id not in ids]
        return ids

    def request(self, user, text):
        user_id = _to_id(user.get("id"))
        if user_id is None or self.role(user_id) != "stranger" or user_id in self.pending:
            return False
        if len(self.requests) >= REQUESTS_PER_HOUR:
            return False
        now = self.clock()
        self.requests.append(now)
        self.pending[user_id] = {
            "id": user_id,
            "name": user.get("name"),
            "username": user.get("username"),
            "text": text,
            "at": now,
        }
        self._save()
        return True

    def forget_pending(self, user_id):
        if self.pending.pop(_to_id(user_id), None) is not None:
            self._save()

    def can_decide(self, actor_id, user_id):
        self._prune()
        return self._is_owner(_to_id(actor_id)) and _to_id(user_id) in self.pending

    def decide(self, actor_id, user_id, approve, until=None):
        self._prune()
        actor_id, user_id = _to_id(actor_id), _to_id(user_id)
        if user_id is None or not self._is_owner(actor_id) or self._is_home(user_id):
            return None
        item = self.pending.pop(user_id, None)
        if item is None:
            return None
        if approve:
            self.guests[user_id] = {"name": item.get("name"), "until": until or self.clock() + GUEST_DAYS * DAY}
        else:
            self.banned[user_id] = {"name": item.get("name")}
        self._save()
        return "approved" if approve else "declined"

    def revoke(self, actor_id, user_id):
        self._prune()
        actor_id, user_id = _to_id(actor_id), _to_id(user_id)
        if user_id is None or not self._is_owner(actor_id) or self._is_home(user_id) or user_id not in self.guests:
            return False
        del self.guests[user_id]
        self._save()
        return True

    def unban(self, actor_id, user_id):
        self._prune()
        actor_id, user_id = _to_id(actor_id), _to_id(user_id)
        if user_id is None or not self._is_owner(actor_id) or self._is_home(user_id) or user_id not in self.banned:
            return False
        del self.banned[user_id]
        self._save()
        return True

    def listing(self):
        self._prune()
        return {
            "guests": [{"id": user_id, **guest} for user_id, guest in self.guests.items()],
            "banned": [{"id": user_id, **entry} for user_id, entry in self.banned.items()],
        }
