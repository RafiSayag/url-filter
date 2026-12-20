# URL Filter

A Chrome extension that blocks all web traffic until the user logs in, and then every domain
that their organization's policy does not allow.

Written as an interview homework. The assignment is in [docs/project.md](docs/project.md).

## How it works

| Component | Language | Role |
|---|---|---|
| [Chrome extension](extension/) | TypeScript | Logs the user in, gets their policy, and blocks every domain until it is approved |
| [Local application](app/) | C++ | Receives a policy and a domain, and answers `ALLOWED` or `BLOCKED` |
| [Mock web server](server/) | Python | Checks the username and password, and returns the user's policy |

```mermaid
flowchart LR
    Extension["Chrome extension"] <-->|"login, policy"| Server["Web server"]
    Extension <-->|"policy + domain, verdict"| App["Local application"]
```

- A policy lists either the allowed domains or the blocked ones, with an optional regex for
  their subdomains.
- Every domain that a page uses is checked, not only the one in the address bar. Each is checked
  the first time it is used; the answer holds until logout or a new policy.
- When something fails, traffic stays blocked and the user sees why.

## Getting started

You need Windows with Chrome, and WSL with Podman (or Docker) and Python 3.

**The extension blocks every website in its Chrome profile until you log in.** Use a
separate profile to keep your normal one working.

1. In WSL, in this folder, build and test everything:

   ```
   podman build --output dist .
   ```

2. Start the web server and leave it running:

   ```
   python3 -m venv .venv
   .venv/bin/pip install -r server/requirements.txt
   .venv/bin/python server/web_server.py
   ```

3. Copy `dist/url-filter-windows.zip` to a Windows folder, extract it, and follow the
   `README.txt` inside.
4. Log in as one of the [demo users](server/README.md#demo-users). As `student`,
   `wikipedia.org` opens and `example.org` is blocked.

On Linux, use `dist/url-filter-linux.tar.gz`. Its extension has not been tested in Chrome on
Linux.

## Documents

| Document | Content |
|---|---|
| [docs/design.md](docs/design.md) | How it works in detail: interfaces, states, errors. Start here |
| [docs/decisions.md](docs/decisions.md) | The options considered, and why each was chosen |
| [docs/verification.md](docs/verification.md) | What is tested, and how |
| [docs/limitations.md](docs/limitations.md) | What it does not do |
| [extension/README.md](extension/README.md), [server/README.md](server/README.md) | Working on each component |
