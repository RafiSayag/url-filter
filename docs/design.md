# Design

**Status:** Reviewed by the owner on 2026-12-20. D1 to D12 refer to the [key decisions](#2-key-decisions).

## 1. Overview

```mermaid
flowchart LR
    subgraph Computer["User's computer"]
        subgraph Chrome["Chrome or Edge"]
            UI["Popup and checking page"] <--> BG["Extension background"]
            BG --> Rules["Chrome's rule table"]
        end
        BG <-->|"native messaging: policy + domain, verdict"| App["Application (C++)"]
    end
    BG <-->|"HTTP: login, policy"| Server["Web server (Python),<br>a mock on localhost"]
```

| Part | Knows | Does not know |
|---|---|---|
| Web server | Users, roles, policies | Which domains are visited |
| Extension | Token, policy as opaque data, approved domains | How a policy is matched |
| Application | Only the current request | Users, tokens, earlier requests |

### Login and first visit

```mermaid
sequenceDiagram
    actor User
    participant E as Extension
    participant S as Web server
    participant A as Application
    User->>E: username, password
    E->>S: POST /login
    S-->>E: token, lifetime
    E->>S: GET /policy (token)
    S-->>E: policy, ETag
    User->>E: opens example.com
    Note over E: Chrome shows the checking page
    E->>A: policy, example.com
    A-->>E: ALLOWED
    Note over E: adds allow rules, continues to the page
    Note over E: content from new domains is blocked and collected
    E->>A: policy, cdn.example.net
    A-->>E: ALLOWED
    Note over E: adds allow rules, reloads the page once
```

## 2. Key decisions

The options and the full reasoning are in [decisions.md](decisions.md).

| # | Question | Decision | Main reason |
|---|---|---|---|
| [D1](decisions.md#d1-extension-to-application-transport) | Extension to application transport | Native messaging only, with a replaceable transport | Chrome starts the registered program itself, so no other program can pose as it |
| [D2](decisions.md#d2-where-the-application-runs) | Where the application runs | Native Windows program, portable code | It is what end-users run; Linux builds come from the same code |
| [D3](decisions.md#d3-how-the-extension-blocks-traffic) | How the extension blocks traffic | Block everything by rule, ask on first use, then reload | Chrome does not let an extension hold a request while it waits for an answer |
| [D4](decisions.md#d4-content-loaded-from-other-domains) | Content loaded from other domains | Check every domain, not only the visited site | Otherwise domains that the policy blocks would still receive traffic |
| [D5](decisions.md#d5-domain-and-subdomain-matching) | Domain and subdomain matching | A plain domain plus an optional regex for its subdomains | A faulty regex can only affect names under its own domain |
| [D6](decisions.md#d6-failure-behaviour) | Failure behaviour | Fail closed, and show the actual cause | Closing the application must not bypass the filter |
| [D7](decisions.md#d7-policy-format) | Policy format | JSON with either an allow or a deny list, strictly validated | Supports both styles without precedence rules; a mistyped field cannot widen access |
| [D8](decisions.md#d8-build-and-test-tools) | Build and test tools | CMake, GCC and MinGW-w64; Flask, PyJWT and pytest; `tsc` and Node's test runner | As few tools as each part needs |
| [D9](decisions.md#d9-login-and-policy-api) | Login and policy API | Login returns a JWT, which then fetches the policy | The server keeps no sessions, and a refresh does not need the password |
| [D10](decisions.md#d10-users-and-roles) | Users and roles | Each user has either a role or a custom policy | Policies are managed per group, with room for exceptions |
| [D11](decisions.md#d11-reproducible-builds) | Reproducible builds | One multi-stage `Containerfile`, also run by GitHub Actions; the demo server is a separate archive | Builds do not depend on locally installed tools |
| [D12](decisions.md#d12-supported-browsers) | Supported browsers | Chrome and Edge | The most common ones, and both are tested automatically |

## 3. Policy

Defined in D5 and D7, and formally in [policy.schema.json](policy.schema.json).
Exactly one of `allow` or `deny`.

```json
{
  "version": 1,
  "allow": [
    { "domain": "example.com" },
    { "domain": "example.org", "subdomains": "www|api" }
  ]
}
```

| Field | Type | Required | Meaning |
|---|---|---|---|
| `version` | integer | yes | Must be `1` |
| `allow` or `deny` | array of entries | exactly one | May be empty |
| `domain` | string | yes | Plain domain name |
| `subdomains` | string | no | Regex (PCRE2) for the whole subdomain part, at most 1000 characters. Left out: the domain and all its subdomains |

## 4. Application interface (native messaging)

### Framing

Each message, in both directions, is a 32-bit length in native byte order followed
by that many bytes of UTF-8 JSON. Nothing else is ever written to stdout;
diagnostics go to stderr.

### Request

```json
{ "id": 17, "policy": { "version": 1, "allow": [] }, "domain": "www.example.com" }
```

| Field | Type | Meaning |
|---|---|---|
| `id` | non-negative integer | Chosen by the caller and returned in the response |
| `policy` | object | See section 3 |
| `domain` | string | Host name without scheme, port or path |

All fields are required, and unknown fields are rejected.

### Response

One response per request, either a verdict or an error, never both:

```json
{ "id": 17, "verdict": "ALLOWED" }
```

```json
{ "id": 17, "error": { "code": "INVALID_POLICY", "detail": "UNKNOWN_FIELD", "message": "allow[0]: unknown field 'subdomain'" } }
```

| Field | Type | Meaning |
|---|---|---|
| `id` | integer or `null` | The request's `id`; `null` if it could not be read |
| `verdict` | string | `ALLOWED` or `BLOCKED` |
| `error.code` | string | Error category. Part of the interface |
| `error.detail` | string | Specific error within the category. Part of the interface |
| `error.message` | string | Description for display and logs. Its text may change at any time, so callers must not interpret it |

### Errors

| `code` | `detail` | When |
|---|---|---|
| `INVALID_REQUEST` | `BAD_JSON` | Not valid JSON, including an empty message |
| | `BAD_FIELD` | Missing, unknown or wrongly typed request field |
| `INVALID_DOMAIN` | `BAD_NAME` | `domain` is not a valid host name |
| `INVALID_POLICY` | `UNSUPPORTED_VERSION` | `version` missing or not `1` |
| | `LIST_COUNT` | Both `allow` and `deny`, or neither |
| | `UNKNOWN_FIELD` | Unexpected field in the policy or an entry |
| | `BAD_FIELD` | Wrong type, or an entry without `domain` |
| | `BAD_DOMAIN` | An entry's `domain` is not a plain domain name |
| | `BAD_REGEX` | An entry's `subdomains` is not a valid regex, or is longer than 1000 characters |
| `INTERNAL_ERROR` | `REGEX_FAILED` | A valid regex needs too many steps for this domain |
| | `UNEXPECTED` | Anything else |

The request is checked in this order: JSON, request fields, policy, domain. Within
the policy: `version`, unknown fields, the number of lists, entries.
The version comes before unknown fields, so that a newer policy is reported as such. The
whole policy is validated before matching, so a faulty entry is reported even when
an earlier entry matches.

Repeated fields are not detected here: the last one counts. The extension's JSON
parser already drops them, so the web server checks for them instead (D7).

### Process behaviour

| Event | Application does |
|---|---|
| Invalid content in a complete frame | Sends the error and continues with the next frame |
| End of input between frames | Exits with code 0 |
| End of input inside a frame | Exits with code 1 |
| Frame longer than 1 MiB | Sends `INVALID_REQUEST` / `BAD_JSON` with `id` `null`, exits with code 1 |
| Command-line arguments | Ignored; Chrome passes its own |

Requests are handled one at a time, in order.

### Matching

1. Normalize `domain` and each entry's `domain`: lower case, without one trailing dot.
2. A valid name has at most 253 characters. Its labels are separated by dots, have
   1 to 63 characters each, and contain only letters, digits, `-` and `_`.
3. An entry applies if the name equals the entry's domain, or ends with a dot
   followed by the entry's domain. What comes before that is the subdomain part,
   which is empty when the names are equal.
4. If the entry has `subdomains`, the regex must match the whole subdomain part,
   ignoring case. Matching stops with `REGEX_FAILED` after 20,000 steps.
5. The domain is listed if any entry applies and matches.

| Policy list | Listed | Not listed |
|---|---|---|
| `allow` | `ALLOWED` | `BLOCKED` |
| `deny` | `BLOCKED` | `ALLOWED` |

IPv4 addresses satisfy rule 2 and are compared like names. IPv6 addresses do not,
so they give `INVALID_DOMAIN` and stay blocked in both modes.

### Structure

| Layer | Responsibility | Depends on |
|---|---|---|
| Transport | Frames on stdin/stdout | Nothing |
| Message handling | JSON request to JSON response, including reading and validating the policy | Matching |
| Matching | Valid domains, `(policy, domain) -> verdict` | Regex |
| Regex | Compiling and matching one regex, with the step limit | PCRE2 |

## 5. Web server interface

JSON over HTTP at the fixed address `http://localhost:8080`. Errors have the form
`{ "error": "CODE" }`.

### `POST /login`

```json
{ "username": "dana", "password": "..." }
```

| Status | Body | When |
|---|---|---|
| 200 | `{ "token": "<JWT>", "expires_in": 28800 }` | Credentials are correct. `expires_in` is in seconds |
| 400 | `BAD_REQUEST` | Body is not the expected JSON, or the content type is not `application/json` |
| 401 | `INVALID_CREDENTIALS` | Unknown user or wrong password; the two are not distinguished |

The JWT is signed with HS256 and contains `sub` (username), `iat` and `exp`. The
extension treats it as opaque and uses `expires_in`.

### `GET /policy`

Request headers: `Authorization: Bearer <JWT>`, and on a refresh
`If-None-Match: <stored ETag>`.

| Status | Body | When |
|---|---|---|
| 200 | The policy, with its checksum in the `ETag` header | First request, or the policy has changed |
| 304 | None | The policy still has the given checksum |
| 401 | `INVALID_TOKEN` | Token missing, invalid or expired, or the user no longer exists |

### Users file

`server/users.json` holds the roles and users (D10). The server checks it at startup and
refuses to start if it is faulty. Changes are picked up while the server runs, so a new
policy or role takes effect at the next refresh. A faulty change is reported, and the
previous content stays in use.

| Field | Limit | Enforced by |
|---|---|---|
| Username | 1 to 64 characters: `A-Z`, `a-z`, `0-9`, `.`, `-`, `_`. Case matters | `add_user.py` and the server, when it loads the file |
| Password | At least 8 characters, of any kind | `add_user.py` |

The extension only checks that both fields are filled in. `/login` answers a username
outside these limits like any unknown user.

### Other

Other errors, such as an unknown address, also have the form above. The server sends no
CORS headers, so web pages cannot read its replies; the extension can, because it has
permission for the address.

There is no logout endpoint: the server keeps no sessions, so the extension just
discards the token.

## 6. Extension

### Scope of the state

One background part serves all tabs and windows of a Chrome profile.

| Scope | State |
|---|---|
| Chrome profile | Login, policy, approved domains, connection to the application |
| Tab | Reload count, list of blocked domains |

- A login, logout, refresh or approval takes effect in every tab at once.
- Pages that are already open stay visible after a logout or a policy change. Only
  their new requests are affected.
- Each Chrome profile has its own installation of the extension, its own login and
  its own application process.

### Login states

| State | Traffic | Shown to the user |
|---|---|---|
| `LOGGED_OUT` | All blocked | Login form |
| `LOGGING_IN` | All blocked | Progress |
| `ACTIVE` | Filtered | Username, "Refresh Policy", "Log out" |
| `POLICY_ERROR` | All blocked | The reason, "Refresh Policy", "Log out" |

```mermaid
stateDiagram-v2
    [*] --> LOGGED_OUT
    LOGGED_OUT --> LOGGING_IN: user logs in
    LOGGING_IN --> ACTIVE: policy received
    LOGGING_IN --> LOGGED_OUT: any failure, with its reason
    ACTIVE --> ACTIVE: refresh
    ACTIVE --> POLICY_ERROR: INVALID_POLICY reply
    POLICY_ERROR --> ACTIVE: refresh returns a new policy
    ACTIVE --> LOGGED_OUT: logout, expiry or INVALID_TOKEN
    POLICY_ERROR --> LOGGED_OUT: logout, expiry or INVALID_TOKEN
```

A `LOGGED_OUT` status can carry a reason for the user:

| Reason | When |
|---|---|
| `INVALID_CREDENTIALS` | Login refused |
| `SERVER_UNREACHABLE` | No answer within 10 seconds during login |
| `SERVER_ERROR` | An answer that does not follow section 5 during login |
| `EXPIRED` | The token's lifetime is over |
| `REJECTED` | `INVALID_TOKEN` during a refresh |

A logout during a login or refresh wins: the late answer is discarded.

All approvals are cleared when the state leaves `ACTIVE` and when a new policy is
received. Closing Chrome ends the login.

### Application connection

Independent of the login state. The connection opens at login and closes at logout.

| Event | Extension does |
|---|---|
| Connection lost | Fails the waiting checks with "application not running", then reconnects after 1, 2, 5 and then every 10 seconds |
| A check while disconnected | Tries to reconnect at once |
| Checks are waiting, and no answer to any of them arrives for 5 seconds | Treats the connection as lost |
| `INVALID_DOMAIN`, `INVALID_REQUEST` or `INTERNAL_ERROR` reply | Keeps that domain blocked and shows the error |

The application answers one request at a time, so the 5 seconds restart with every
answer. Otherwise, the last checks of a page with many domains could fail while
everything works.

After each login, new policy and reconnection, the extension checks the domain
`probe.invalid`. The verdict is ignored: it only shows whether the application runs and
accepts the policy, without waiting for the user to open a page.

The connection state is `STARTING` until the first answer, then `RUNNING`, or
`NOT_RUNNING` after a loss until the next answer.

Only `ALLOWED` and `BLOCKED` are remembered. Errors are asked again next time.
An answer that arrives after a logout or a policy change is discarded, because it
belongs to the old policy.

### Chrome rules

For each request, Chrome applies the matching rule with the highest priority number.
The order in which rules are added does not matter.

| Priority | Rule | Applies to | Kind | Exists |
|---|---|---|---|---|
| 4 | Redirect page visits to the checking page, and block everything else, if the address has a username (`http://user@host/`) | All requests | Dynamic, static | Always |
| 3 | Allow the web server's address | Requests made by the extension itself | Dynamic | Always |
| 3 | Allow one exact scheme and host | All requests | Session | Per approved domain, until cleared |
| 2 | Redirect to the checking page | Page visits (`http`, `https`) | Dynamic | Always |
| 1 | Block | All `http`, `https`, `ws` and `wss` requests | Static | Always |

| Request | Matching rules | Result |
|---|---|---|
| Extension calls `/login` or `/policy` | 3, 1 | Allowed |
| User opens an approved domain | 3, 2, 1 | Allowed |
| User opens any other domain, or the web server's address | 2, 1 | Checking page |
| Page loads content from a domain that is not approved | 1 | Blocked, then checked |

Approval adds the rules for `http` and `https`, or for `ws` and `wss`, depending on
the request. `requestDomains` is not used, because it also matches subdomains.

The rule with priority 4 exists because Chrome matches rules against the address as text. Without it,
`http://approved.com@other.com/` would match the rule of `approved.com`. The checking
page removes the username before it goes on.

Chrome can also show a page without a request that a rule could stop: from memory with the
Back button, or from the site's service worker. So whenever a tab shows a page whose domain is
not approved, the background sends the tab to the checking page.

When Chrome starts, it can open the first pages before it has loaded the extension. The
background therefore starts together with Chrome and does the same with every tab that is
already open. This also happens when the extension is installed, but not when Chrome only
restarts the background: pages that were open at a logout stay visible.

### Checking a page visit

1. The redirect rule sends the tab to the checking page, with the original address after `?`. Chrome
   adds the part after `#` by itself.
2. The checking page asks the background to check that address.
3. `ALLOWED`: the tab continues to the original address. Otherwise the page shows
   the cause. It checks again by itself after a login, a new policy, or when the
   application is back. The heading is "*domain* is blocked", and the cause comes under it.
   The tab's title names the cause, so that blocked tabs can be told apart:

| Cause | Under the heading | Tab title |
|---|---|---|
| `LOGGED_OUT`, `LOGGING_IN` | Log in to URL Filter first, and how | Blocked: log in first |
| `BLOCKED` | Nothing: the heading is "*domain* is blocked by your policy" | Blocked by policy |
| `POLICY_ERROR` | Your policy has an error, with the reason | Blocked: policy error |
| Application not connected | The filtering application is not running | Blocked: application not running |
| Any other error | Could not check this address, with the reason | Blocked: check failed |

While it waits for the answer, the page shows "Checking *domain*...", but only after 0.3 s.

### Checking page content

1. Chrome reports a request that was blocked. The background checks its domain.
2. `BLOCKED` domains are added to the page's list, which the popup shows. So are domains
   that could not be checked, with the reason.
3. If any domain was approved only after its request was blocked, the page reloads once the page has finished
   loading, or 10 seconds have passed, and no answer has arrived for 400 ms.
4. Instead of reloading, the extension offers a "Reload" button when the visit
   already had three automatic reloads, when the page finished loading more than
   3 seconds ago, or when the page is the result of a form, which a reload would send again.

A request to a domain that was already approved can still be blocked by another extension,
such as an ad blocker. That does not cause a reload.

A visit begins when the user navigates. Automatic reloads, redirects and passing
through the checking page continue the same visit.

### Stored data

| Data | Where | Cleared |
|---|---|---|
| Token, expiry, policy, ETag, username | `chrome.storage.session` (memory) | Logout, expiry, Chrome closing |
| Reload count per tab | `chrome.storage.session` | New visit, tab closing |
| Blocked list per tab | `chrome.storage.session` | New page, tab closing |
| Approved domains | The session rules themselves | Logout, expiry, new policy, Chrome closing. The oldest one, when there are more than 2500 |
| Password | Never stored | |

Chrome may stop the background code when it is idle and start it again, so
variables are only a copy of this data.

### Messages from the extension's pages to the background

Any of them can also be answered with `{ failure }`, a text, if something unexpected goes wrong.

| Message | Reply |
|---|---|
| `{ type: "check", url }` | `{ verdict }` or `{ cause, message }` |
| `{ type: "status", tabId }` | Login state, connection state, the tab's blocked domains and reload count |
| `{ type: "login", username, password }` | New status, or the reason for the failure |
| `{ type: "logout" }` | New status |
| `{ type: "refresh" }` | New status, with "updated", "up to date" or "couldn't refresh" |

## 7. Installation

The scripts in `install/` install for the current user, without administrator rights.
They register the application in the folder where the archive was unpacked, and copy nothing, so that
folder must stay in place. The user then loads the extension from it in `chrome://extensions` or `edge://extensions`. Everything that this document says
about Chrome also applies to Edge (D12).

| Item | Windows | Linux |
|---|---|---|
| Script | `install.ps1`, `-Uninstall` to remove | `install.sh`, `--uninstall` to remove |
| Application manifest | Next to the executable | `~/.config/<browser>/NativeMessagingHosts/`, for `google-chrome` and `microsoft-edge` |
| Path in the manifest | Relative to the manifest | Absolute, as Chrome requires there |
| Registration | Registry key `HKCU\Software\<browser>\NativeMessagingHosts\com.url_filter.app`, for `Google\Chrome` and `Microsoft\Edge` | The manifest's location |

```json
{
  "name": "com.url_filter.app",
  "description": "URL filtering application",
  "path": "<path to the executable>",
  "type": "stdio",
  "allowed_origins": ["chrome-extension://<extension ID>/"]
}
```

The build makes `url-filter-windows.zip` and `url-filter-linux.tar.gz`, each with the script, the
application, the extension and a `README.txt` for users. They also contain `licences/`, with the licences of the libraries that are compiled
into the executables. The build copies them from the sources that it uses.

The extension requires Chrome or Edge 120 or later.
