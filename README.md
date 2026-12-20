# URL Filter

A browser extension, for Chrome and Edge, that blocks all web traffic until the user logs in, and then every domain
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

You need Windows or Linux with Chrome or Edge, and Python 3. Podman or Docker is needed only to
build the project yourself.

**The extension blocks every website in its browser profile until you log in.** Use a
separate profile to keep your normal one working.

1. Download the archive for your system from the
   [latest release](https://github.com/RafiSayag/url-filter/releases/latest). Or, in this folder,
   build and test everything, which puts the archives in `dist`:

   ```
   podman build --output dist .
   ```

   With Docker: `docker build -f Containerfile --output dist .`

2. In a copy of this project, start the web server and leave it running. On Windows, use `python` instead of `python3`, and
   `.venv\Scripts\` instead of `.venv/bin/`:

   ```
   python3 -m venv .venv
   .venv/bin/pip install -r server/requirements.txt
   .venv/bin/python server/web_server.py
   ```

3. Extract `url-filter-windows.zip` or `url-filter-linux.tar.gz` to a folder where it can
   stay, and follow the `README.txt` inside. If you built in WSL, extract it to a Windows folder.
4. Log in as one of the [demo users](server/README.md#demo-users). As `student`,
   `wikipedia.org` opens and `example.org` is blocked.

GitHub Actions builds and tests everything on both Linux and Windows, including the extension in
Chrome and Edge. Its Windows machine builds without containers, so the container build on Windows has
been tried only inside WSL.

## Documents

| Document | Content |
|---|---|
| [docs/design.md](docs/design.md) | How it works in detail: interfaces, states, errors. Start here |
| [docs/decisions.md](docs/decisions.md) | The options considered, and why each was chosen |
| [docs/verification.md](docs/verification.md) | What is tested, and how |
| [docs/limitations.md](docs/limitations.md) | What it does not do |
| [extension/README.md](extension/README.md), [server/README.md](server/README.md) | Working on each component |

## Licence

[MIT](LICENSE). The archives also contain libraries with their own licences, in the folder
`licences`.
