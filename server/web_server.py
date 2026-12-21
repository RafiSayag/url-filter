"""Mock web server: checks logins and hands out policies. See docs/design.md, section 5.

    python server/web_server.py

Tokens are signed with the secret in the environment variable URL_FILTER_SECRET. If it
is not set, a random one is used, and restarting the server ends all logins.
"""
import argparse
import hashlib
import json
import os
import secrets
import sys
import time
from pathlib import Path

import jwt
from flask import Flask, Response, jsonify, request
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

from users import UsersError, UserStore

HOST, PORT = "127.0.0.1", 8080
ALGORITHM = "HS256"
DEFAULT_TOKEN_SECONDS = 8 * 60 * 60
MIN_SECRET = 32


def create_app(store, secret, token_seconds=DEFAULT_TOKEN_SECONDS):
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 16 * 1024
    # Checked when the user does not exist, so that the reply takes as long as for a wrong password
    unknown_user_hash = generate_password_hash(secrets.token_hex())

    def error(status, code):
        response = jsonify(error=code)
        response.status_code = status
        if status == 401:
            response.headers["WWW-Authenticate"] = "Bearer"
        return response

    def user_from_token():
        """The user name in a valid token, or None."""
        scheme, _, token = request.headers.get("Authorization", "").partition(" ")
        if scheme.lower() != "bearer":
            return None
        try:
            claims = jwt.decode(token.strip(), secret, algorithms=[ALGORITHM],
                                options={"require": ["sub", "iat", "exp"]})
        except jwt.InvalidTokenError:
            return None
        return claims["sub"]

    @app.post("/login")
    def login():
        body = request.get_json(silent=True)
        if not isinstance(body, dict) or set(body) != {"username", "password"} \
                or not all(isinstance(value, str) for value in body.values()):
            return error(400, "BAD_REQUEST")
        password_hash = store.password_hash(body["username"])
        correct = check_password_hash(password_hash or unknown_user_hash, body["password"])
        if not password_hash or not correct:
            return error(401, "INVALID_CREDENTIALS")
        now = int(time.time())
        claims = {"sub": body["username"], "iat": now, "exp": now + token_seconds}
        response = jsonify(token=jwt.encode(claims, secret, algorithm=ALGORITHM), expires_in=token_seconds)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/policy")
    def policy():
        name = user_from_token()
        value = store.policy(name) if name else None
        if value is None:
            return error(401, "INVALID_TOKEN")
        body = json.dumps(value, separators=(",", ":"), sort_keys=True).encode()
        response = Response(body, mimetype="application/json")
        response.headers["Cache-Control"] = "private, no-cache"
        response.set_etag(hashlib.sha256(body).hexdigest())
        return response.make_conditional(request)  # 304 if it matches If-None-Match

    @app.errorhandler(HTTPException)
    def http_error(problem):
        return error(problem.code, problem.name.upper().replace(" ", "_"))

    return app


def main():
    parser = argparse.ArgumentParser(description="Mock web server for the URL filter")
    parser.add_argument("--users", type=Path, default=Path(__file__).parent / "users.json",
                        help="users file (default: the demo users)")
    parser.add_argument("--token-seconds", type=int, default=DEFAULT_TOKEN_SECONDS,
                        help="how long a login lasts (default: 8 hours)")
    parser.add_argument("--port", type=int, default=PORT, help=f"port to listen on (default: {PORT})")
    args = parser.parse_args()
    if args.token_seconds <= 0:
        parser.error("--token-seconds must be positive")
    if not 0 < args.port < 65536:
        parser.error("--port must be between 1 and 65535")

    secret = os.environ.get("URL_FILTER_SECRET")
    if secret is None:
        secret = secrets.token_hex(32)
        print("URL_FILTER_SECRET is not set: using a random secret, so a restart ends all logins")
    elif len(secret) < MIN_SECRET:
        sys.exit(f"URL_FILTER_SECRET must have at least {MIN_SECRET} characters")
    try:
        store = UserStore(args.users)
    except UsersError as error:
        sys.exit(str(error))
    create_app(store, secret, args.token_seconds).run(host=HOST, port=args.port)


if __name__ == "__main__":
    main()
