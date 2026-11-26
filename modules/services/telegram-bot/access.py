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
    "owner": {"chat", "file", "status", "guests"},
    "partner": {"chat", "file", "status"},
    "guest": {"chat"},
}


class Access:
    def __init__(self, people, state_file, clock=time.time):
        self.owner = int(people.get("owner") or 0)
        self.partner = int(people.get("partner") or 0)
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
            self.guests = {int(key): value for key, value in raw.get("guests", {}).items()}
            self.banned = {int(key): value for key, value in raw.get("banned", {}).items()}
            self.pending = {int(key): value for key, value in raw.get("pending", {}).items()}
            self.requests = [float(stamp) for stamp in raw.get("requests", [])]
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError, AttributeError) as error:
            log.warning("access state unreadable, starting empty: %s", type(error).__name__)
            self.guests, self.banned, self.pending, self.requests = {}, {}, {}, []
        self._prune()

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
            os.replace(temp_path, self.state_file)
        except BaseException:
            if os.path.exists(temp_path):
                os.unlink(temp_path)
            raise

    def _is_home(self, user_id):
        return user_id in (self.owner, self.partner)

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
        self._prune()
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
        ids = {"home": [self.owner, self.partner], "system": [self.owner]}.get(kind, [])
        return [user_id for user_id in ids if user_id]

    def request(self, user, text):
        user_id = int(user["id"])
        if self.role(user_id) != "stranger" or user_id in self.pending:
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

    def decide(self, actor_id, user_id, approve):
        self._prune()
        if actor_id != self.owner or self._is_home(user_id):
            return None
        item = self.pending.pop(user_id, None)
        if item is None:
            return None
        if approve:
            self.guests[user_id] = {"name": item.get("name"), "until": self.clock() + GUEST_DAYS * DAY}
        else:
            self.banned[user_id] = {"name": item.get("name")}
        self._save()
        return "approved" if approve else "declined"

    def revoke(self, actor_id, user_id):
        self._prune()
        if actor_id != self.owner or self._is_home(user_id) or user_id not in self.guests:
            return False
        del self.guests[user_id]
        self._save()
        return True

    def unban(self, actor_id, user_id):
        self._prune()
        if actor_id != self.owner or self._is_home(user_id) or user_id not in self.banned:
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
