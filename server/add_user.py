"""Adds a user to the users file, with a role or a policy of their own.

    python server/add_user.py dana --role student
    python server/add_user.py noam --policy noam_policy.json

Asks for the password. A running server picks up the change.
"""
import argparse
import getpass
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator
from jsonschema.exceptions import best_match
from werkzeug.security import generate_password_hash

from users import UsersError, check_user_name, check_users, load_json, save_users

HERE = Path(__file__).parent
SCHEMA = HERE.parent / "docs" / "policy.schema.json"
MIN_PASSWORD = 8


def load_policy(path):
    policy = load_json(path)
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    problem = best_match(Draft202012Validator(schema).iter_errors(policy))
    if problem:
        raise UsersError(f"{path}: {problem.json_path}: {problem.message}")
    return policy


def ask_password():
    password = getpass.getpass("Password: ")
    if len(password) < MIN_PASSWORD:
        raise UsersError(f"the password must have at least {MIN_PASSWORD} characters")
    if getpass.getpass("Repeat the password: ") != password:
        raise UsersError("the passwords differ")
    return password


def add_user(users_file, name, role=None, policy_file=None):
    data = check_users(load_json(users_file))
    check_user_name(name)
    if name in data["users"]:
        raise UsersError(f"user '{name}' already exists")
    if role is not None and role not in data["roles"]:
        raise UsersError(f"role '{role}' does not exist; roles: {', '.join(data['roles'])}")
    grant = {"role": role} if role is not None else {"policy": load_policy(policy_file)}
    data["users"][name] = {"password_hash": generate_password_hash(ask_password()), **grant}
    save_users(users_file, data)


def main():
    parser = argparse.ArgumentParser(description="Adds a user to the users file")
    parser.add_argument("name")
    grant = parser.add_mutually_exclusive_group(required=True)
    grant.add_argument("--role", help="an existing role")
    grant.add_argument("--policy", type=Path, help="a policy file")
    parser.add_argument("--users", type=Path, default=HERE / "users.json")
    args = parser.parse_args()
    try:
        add_user(args.users, args.name, args.role, args.policy)
    except UsersError as error:
        sys.exit(str(error))
    print(f"Added '{args.name}' to {args.users}")


if __name__ == "__main__":
    main()
