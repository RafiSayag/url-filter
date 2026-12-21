# Mock web server

Checks logins and hands out policies. The interface is in
[design.md](../docs/design.md), section 5.

## Run

Users of a release start it with the scripts in `url-filter-demo-server.zip`, which the
container build makes from this folder and `install/server/`. They create the environment below
by themselves.

From the project folder (on Windows, use `python` and `.venv\Scripts\`):

```
python3 -m venv .venv
.venv/bin/pip install -r server/requirements.txt
.venv/bin/python server/web_server.py
```

It listens on `http://localhost:8080`. Options: `--users FILE`, `--token-seconds N`, `--port N`.

Set the environment variable `URL_FILTER_SECRET` (at least 32 characters) to keep logins
valid when the server restarts.

## Demo users

For demonstration only. The password is the user name followed by `-demo`.

| User | Policy | Try |
|---|---|---|
| `student` | Role, allow list | `wikipedia.org` opens, `example.org` does not |
| `employee` | Role, deny list | `youtube.com` is blocked, most other sites open |
| `admin` | Role, empty deny list | Everything opens |
| `custom` | Own policy with a regex | `github.com` opens, `api.github.com` does not |
| `broken` | Own policy with an invalid regex | Everything is blocked: "Policy error" |

## Add a user

```
.venv/bin/python server/add_user.py dana --role student
.venv/bin/python server/add_user.py noam --policy noam_policy.json
```

Usernames have 1 to 64 letters, digits, `.`, `-` or `_`. Passwords have at least 8
characters.

The running server picks up changes to the users file. If the changed file is faulty, it
reports that and continues with the previous content.
