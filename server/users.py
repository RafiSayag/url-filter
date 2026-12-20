"""The users file: who may log in, and which policy each user gets."""
import json
import os
import re
from pathlib import Path

USER_NAME = re.compile(r"[A-Za-z0-9._-]{1,64}")


class UsersError(Exception):
    """The users file or a policy file is not acceptable. The text says why."""


def _reject_repeated_fields(pairs):
    # json keeps the last of two repeated fields without saying so
    result = {}
    for key, value in pairs:
        if key in result:
            raise UsersError(f"repeated field '{key}'")
        result[key] = value
    return result


def load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=_reject_repeated_fields)
    except UsersError as error:
        raise UsersError(f"{path}: {error}") from None
    except (OSError, ValueError, RecursionError) as error:
        raise UsersError(f"{path}: {error}") from None


def _check(condition, message):
    if not condition:
        raise UsersError(message)


def check_user_name(name):
    _check(USER_NAME.fullmatch(name),
           f"user name {name!r}: use 1 to 64 letters, digits, '.', '-' or '_'")


def check_users(data):
    """Checks everything except the policies' content, which the application judges."""
    _check(isinstance(data, dict) and set(data) == {"roles", "users"},
           "the file must contain exactly 'roles' and 'users'")
    _check(isinstance(data["roles"], dict) and isinstance(data["users"], dict),
           "'roles' and 'users' must be objects")
    for name, policy in data["roles"].items():
        _check(isinstance(policy, dict), f"role '{name}': the policy must be an object")
    for name, user in data["users"].items():
        where = f"user '{name}'"
        check_user_name(name)
        _check(isinstance(user, dict), f"{where}: must be an object")
        _check(isinstance(user.get("password_hash"), str), f"{where}: 'password_hash' must be a string")
        _check(("role" in user) != ("policy" in user), f"{where}: needs exactly one of 'role' and 'policy'")
        unknown = set(user) - {"password_hash", "role", "policy"}
        _check(not unknown, f"{where}: unknown field {sorted(unknown)}")
        if "role" in user:
            _check(isinstance(user["role"], str) and user["role"] in data["roles"],
                   f"{where}: role {user['role']!r} does not exist")
        else:
            _check(isinstance(user["policy"], dict), f"{where}: the policy must be an object")
    return data


class UserStore:
    """The current content of the users file. Changes to the file are picked up."""

    def __init__(self, path, report=print):
        self.path = Path(path)
        self.report = report
        self._version = self._file_version()
        self._data = self._load()

    def _file_version(self):
        try:
            info = os.stat(self.path)
            return info.st_mtime_ns, info.st_size
        except OSError:
            return None

    def _load(self):
        try:
            return check_users(load_json(self.path))
        except UsersError as error:
            raise UsersError(f"users file not accepted: {error}") from None

    def _current(self):
        version = self._file_version()
        if version != self._version:
            self._version = version
            try:
                self._data = self._load()
            except UsersError as error:
                self.report(f"{error}; still using the previous content")
        return self._data

    def password_hash(self, name):
        user = self._current()["users"].get(name)
        return user and user["password_hash"]

    def policy(self, name):
        """The user's own policy or that of their role. None if there is no such user."""
        data = self._current()
        user = data["users"].get(name)
        if user is None:
            return None
        return user["policy"] if "policy" in user else data["roles"][user["role"]]


def save_users(path, data):
    """Replaces the file in one step, so that the server never reads half of it."""
    check_users(data)
    temporary = Path(f"{path}.tmp")
    temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(temporary, path)
