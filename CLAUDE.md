# URL Filtering Service

Interview homework: a Chrome extension that blocks every domain the logged-in
user's policy does not permit. `README` holds the full requirements and the
project steps; read it before design or implementation work.

## Components

| Component | Language | Role |
|---|---|---|
| Chrome extension | TypeScript | Logs the user in, receives their policy, checks every domain access with the local application, blocks what is not allowed |
| Local application | C++ | Stateless check: receives a policy and a domain in each request, answers `BLOCKED` or `ALLOWED` |
| Mock web server | Python | Checks username and password, returns that user's policy |

Flow: extension -> web server (login, get policy), then
extension -> local application (policy + domain -> verdict) on every access.

## Rules

- Block by default: anything not explicitly permitted is `BLOCKED`.
- Policies work at the domain level only, never on paths or query strings.
- Policies support `*` in domain patterns.
- The web server keeps no sessions. It is a mock, so keep it minimal.
- The local application is the only place that decides a verdict. Do not
  duplicate the matching logic in the extension.

## Open decisions

Do not assume an answer to these. Settle them with the user in the design
step, then replace each entry here with the decision.

- How the extension talks to the local application (native messaging or local HTTP)
- Policy format and exact `*` semantics (does `*.example.com` match `example.com`?)
- What happens with no login, a failed login, or the application not running
- Target OS for the application
- Build system, test frameworks and directory layout

## Working here

- The repository lives in WSL (Ubuntu 24.04). Run Git, builds and tests inside
  WSL, not with Windows tools.
- Follow the README's order: design (APIs first), verification plan,
  application, web server, extension.
- Implement and verify each component before starting the next.
- The owner is a senior C++/Python embedded engineer who is new to Chrome
  extensions and AI tools. Explain the extension and TypeScript choices;
  skip the C++ and Python basics.
- `journal.md` is the owner's dated development log. Do not edit it unless asked.
- Add build, test and run commands to this file once they exist.
