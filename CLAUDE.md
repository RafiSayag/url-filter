# URL Filtering Service

Interview homework: a Chrome extension that blocks every domain the logged-in
user's policy does not permit. `docs/project.md` holds the full requirements and the
project steps; read it before design or implementation work.

## Components

| Component | Language | Role |
|---|---|---|
| Chrome extension | TypeScript | Logs the user in, receives their policy, checks every domain with the local application, blocks what is not allowed |
| Local application | C++ | Stateless check: receives a policy and a domain in each request, answers `BLOCKED` or `ALLOWED` |
| Mock web server | Python | Checks username and password, returns a JWT; returns the policy of the user or their role for a valid JWT |

Flow: extension -> web server (login, then get policy with the JWT), then
extension -> local application (policy + domain -> verdict) the first time each
domain is used in a session. See D3 in `docs/decisions.md`.

## Rules

- All traffic is blocked until login. The policy then decides for each domain.
- A policy has either an `allow` or a `deny` list, never both, and is strictly
  validated (D7).
- Fail closed: on any fault, block and show the actual cause (D6).
- Policies work at the domain level only, never on paths or query strings.
- A policy entry is a plain domain plus an optional regex for the subdomain part
  (D5 in `docs/decisions.md`).
- The web server keeps no sessions. It is a mock, so keep it minimal.
- The local application is the only place that decides a verdict. Do not
  duplicate the matching logic in the extension.
- Roles exist only in the web server (D10).
- The extension treats the policy as opaque data and never looks inside it.

## Design decisions

`docs/design.md` defines the messages, endpoints, error codes and extension states.
Keep it and the code in agreement. `docs/verification.md` is the test plan; expected
results are data files in `tests/cases/`.

`docs/decisions.md` records the design options, recommendations and decisions.

- Read it before design or implementation work, and follow the decided entries.
- Do not assume an answer to an open entry; settle it with the owner.
- When a decision is made, update its entry (status, date, reason) and the key
  decisions table in `docs/design.md`, in the same commit as any change that
  follows from it.
- Add an entry when a new design question comes up. Supersede old decisions
  instead of deleting them.
- Keep `docs/limitations.md` current when a decision or change adds or removes a
  known limitation.

## Working here

- The repository lives in WSL (Ubuntu 24.04). Run Git, builds and tests inside
  WSL, not with Windows tools.
- Follow the order in `docs/project.md`: design (APIs first), verification plan,
  application, web server, extension.
- Implement and verify each component before starting the next.
- The owner is a senior C++/Python embedded engineer who is new to Chrome
  extensions and AI tools. Explain the extension and TypeScript choices;
  skip the C++ and Python basics.
- Build and test everything in containers: `podman build --output dist .` The result is an
  archive for each platform, and the same content as folders.
- Without containers, in `app/`: `cmake --preset linux && cmake --build --preset linux`.
  Other presets: `sanitize`, `windows` (from Linux), `windows-native` (on Windows).
- Tests without containers: `python3 -m venv .venv && .venv/bin/pip install -r tests/requirements.txt`,
  then `.venv/bin/python -m pytest tests server/tests --app build/linux/url-filter`.
- Try the application by hand, one JSON request per line:
  `python3 tests/native_client.py dist/linux/url-filter`
- Run the web server: `.venv/bin/python server/web_server.py`. Demo users are in
  `server/README.md`.
- Extension: see `extension/README.md`. Logic that does not need Chrome stays free of the
  `chrome` API, so that Node can test it.
- Browser tests need Python and Chrome or Edge, on Windows or Linux:
  `python -m pytest extension/browser-tests --package dist [--browser edge]`
- GitHub Actions runs the container build on every push. Then a Linux and a Windows machine
  each build without containers and run all tests, including the browser tests.
- To release: set the version in `extension/static/manifest.json`, push, and after GitHub passes,
  push the tag `v<version>`. Only when the owner asks.
