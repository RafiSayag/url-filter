# Design Options and Decisions

One entry per design question: the options, the recommendation and the final
decision.

- **Open**: options listed, waiting for the owner to decide.
- **Decided**: the choice, its date and the reason are recorded in the entry.
- **Superseded**: replaced by a later entry, which it links to. Keep the old text.

The summary of all decisions is in [design.md](design.md#2-key-decisions).

## D1. Extension to application transport

**Status:** Decided

An extension cannot call a C++ program directly. Chrome offers two practical routes.

| Option | For | Against |
|---|---|---|
| A. Native messaging: Chrome starts the program and exchanges JSON over stdin/stdout | No open port; only extensions listed in its manifest can connect; Chrome starts and stops it; an open connection keeps the extension's background worker alive | Needs a host manifest file, plus a registry key on Windows; harder to try by hand |
| B. HTTP server on localhost | Easy to test with `curl`; familiar request/response API | Any local program can call it; must be started separately; needs a port and a C++ HTTP library |

**Recommendation:** A. It is the smaller attack surface and the simpler install
for an end-user. A small command-line test client covers the testing drawback.

**Decision (2026-12-20):** A, native messaging only. With HTTP, another local
program could take the port and answer `ALLOWED`; with native messaging, Chrome
itself starts the registered program.

- The transport is isolated so that it can be replaced later. Three layers:
  matching (`(policy, domain) -> verdict`), message handling (JSON request in,
  JSON response out) and transport (frames on stdin/stdout).
- A separate Python script starts the application, frames its input messages and
  prints the replies. It serves both manual checks and automated tests,
  including malformed frames.

**Also considered and rejected**

- A command-line option to listen on a TCP port: nothing would use it, since
  extensions cannot open raw TCP sockets, and it adds socket code and exposure.
- A `--lines` mode (one JSON message per line): test-only code in the product,
  and it bypasses the real framing.

## D2. Where the application runs

**Status:** Decided

Chrome is installed on Windows; the repository and `g++` are in WSL.

| Option | For | Against |
|---|---|---|
| A. Native Windows program, portable core | What a real end-user would run; core logic can still be built and unit-tested in WSL | Needs a Windows compiler or cross-compiler; two platforms to build |
| B. Linux program inside WSL, reached through a `wsl.exe` wrapper | Uses the current toolchain | Works only on machines with WSL; more moving parts at run time |
| C. Linux only, with Chrome installed in WSL | One platform, simple install | Not tested in the Windows Chrome most users have |

**Recommendation:** A. The [assignment](project.md) targets software running on end-users' computers.

**Decision (2026-12-20):** A, a native Windows program with portable code.
Testing will be done mostly in Chrome on Windows. Building for more than one
platform is a requirement on [D8](#d8-build-and-test-tools).

## D3. How the extension blocks traffic

**Status:** Decided, and confirmed by a [prototype](../prototypes/d3-block-ask-reload/README.md)

**Constraint:** current Chrome extensions (Manifest V3) cannot pause a request
while they wait for the application. The `webRequestBlocking` permission is
reserved for extensions installed by an organization's policy, and even then
`onBeforeRequest` needs an immediate answer. Ordinary extensions use
`declarativeNetRequest`: rules registered in advance, which Chrome applies itself.

| Option | For | Against |
|---|---|---|
| A. Block everything by rule. Send page visits to an extension "checking" page, which asks the application and, if `ALLOWED`, adds a temporary allow rule and continues | Blocks by default; the application makes every verdict; installs like any extension | Short delay on the first visit; content from a new domain is blocked the first time, so the page must be reloaded after approval |
| B. Convert the policy directly into browser rules | Fastest and simplest | Bypasses the application, which the [assignment](project.md) requires |
| C. Install by organization policy and use `webRequestBlocking` | Sees every request | Still cannot wait for the application; needs a managed browser |

**Recommendation:** A.

**Consequences of A**

- Allow rules act as a verdict cache. Clear them on logout and on policy change.
- Chrome allows up to 5000 session rules. Each approved domain needs two, so the
  cache holds about 2500 domains. When it is full, a new domain replaces the oldest.
- "Verify every domain access" becomes "verify each domain the first time it is
  accessed in a session".

**Decision (2026-12-20):** A. All web requests made by pages are checked, not only
the main URL:

1. One rule blocks everything. Opening a page on a new domain shows the
   "checking" page while the application is asked.
2. If the domain is `ALLOWED`, an allow rule is added and the page loads.
   Content from new domains is blocked, and the extension collects those domains.
3. The application is asked about each of them, and allow rules are added.
4. When the answers are in, the page reloads if at least one new domain was
   allowed. Denied domains stay blocked and are listed in the extension's popup.
5. This can repeat, because approved content may request further domains.

Safeguards:

- Reload once per batch of new domains: when the page has finished loading (or
  after 10 seconds) and no new answer has arrived for 400 ms.
- Limit automatic reloads to three per page visit. Redirects to another address
  belong to the same visit.
- Reload automatically only during the initial page load. After that, offer a
  "Reload" button, so that a half-filled form is not lost.

The extension treats the policy as opaque data: it passes the policy from the web
server to the application and never looks inside.

**Rejected**

- B: bypasses the application.
- C: the extension can contact the application, but the answer arrives after
  Chrome needed the verdict.
- Checking the policy's exact domains at login, to avoid first-use delays: ties
  the extension to the policy's structure.

**Prototype findings (2026-12-20)**

- The cycle works, including the reload limit and the late "Reload" button.
- The block-all rule also stops the extension's own requests. One rule exempts
  requests that the extension itself makes to the web server.
- Allow rules must match the exact scheme and host. Chrome's `requestDomains`
  condition would also approve subdomains that were never checked.
- With a deny list, sites with many advertising domains (bbc.com, ynet.co.il)
  reached the limit of three reloads.
- Waiting for the page to load, instead of only for 400 ms of quiet, reduced the
  reloads on ynet.co.il and made no clear difference elsewhere. Most reloads come
  from approved scripts that request further domains.

Known gaps are listed in [limitations.md](limitations.md).

## D4. Content loaded from other domains

**Status:** Decided

An allowed page often loads scripts and images from other domains, such as CDNs.

| Option | For | Against |
|---|---|---|
| A. Check every domain | Every domain is subject to the policy, in both allow and deny mode (D7) | Allowed sites can look broken until their CDN domains are in the policy |
| B. Check only the site the user opens | Allowed sites work normally | Domains the policy blocks still receive traffic |

**Recommendation:** A. The extension should show which domains were blocked on
the current page, so that a policy is easy to correct.

**Decision (2026-12-20):** A, check every domain, using the cycle in
[D3](#d3-how-the-extension-blocks-traffic).

## D5. Domain and subdomain matching

**Status:** Decided

Originally "what does `*` mean in a pattern?". The interviewer confirmed that
domain-level filtering is fine and that a regex can be used for subdomains.

| Option | For | Against |
|---|---|---|
| A. `*` patterns, such as `*.example.com` | Short and familiar | Products disagree on what it matches; limited |
| B. One regex over the whole name | Most flexible | Easy to allow too much: `.*example.com` also matches `badexample.com` |
| C. A plain domain plus a regex for the subdomain part | A bad regex affects only names under its own domain; can express exact, any or selected subdomains | Policy authors must know regex |

**Recommendation:** C.

**Decision (2026-12-20):** C. It replaces the `*` syntax. Each policy entry is a pair:

```json
{ "domain": "example.com", "subdomains": "www|api|cdn[0-9]+" }
```

The name must be `example.com` or end with `.example.com`. What comes before that
is matched against the regex:

| `subdomains` | `example.com` | `www.example.com` | `a.b.example.com` |
|---|---|---|---|
| *(left out)* | match | match | match |
| `""` | match | no match | no match |
| `".+"` | no match | match | match |
| `"www\|api"` | no match | match | no match |
| `"(www)?"` | match | match | no match |

- A domain is `ALLOWED` if any entry matches.
- The regex must match the entire subdomain part on its own, not just a part of it. For the
  domain itself, that part is the empty string.
- Without `subdomains`, the entry covers the domain and all its subdomains.
- An invalid regex makes the whole policy invalid; entries are never skipped
  silently. `*` alone is an invalid regex, and the error should suggest `.*`.
- Upper and lower case are equivalent, and a trailing dot is ignored.
- International names are compared in their encoded form (`xn--...`).
- The engine is PCRE2, with Perl syntax. Exclusions are possible: `(?!ads$).*`.
- A regex has at most 1000 characters, and matching it takes at most 20,000 steps. If
  one domain needs more, that domain is blocked with an error; other domains are not
  affected.

**Regex library, changed on 2026-12-20:** the first choice was `std::regex`, which needs no
library. Testing showed that it crashes on long or deeply nested regexes, and can take
exponential time, which stopped every other check as well.

| Option | Result |
|---|---|
| `std::regex` | Crashes unless the length is limited; exponential time |
| Boost.Regex, header-only | No crash. Has a step limit, but it grows with the regex: `a?` repeated 333 times took 25 seconds or more. Its setting for a maximum does not cover that part |
| RE2 | Always fast, but has no lookaheads, so `(?!ads$).*` would not work. Also needs Abseil |
| **PCRE2** | No crash. With our step limit, the slowest regex found took 70 ms |

PCRE2 is a C library, used only in `regex.cpp`. The executables became about half
the size, and checks with large policies about ten times faster.

## D6. Failure behaviour

**Status:** Decided

Cases: not logged in, failed login, web server unreachable, application missing
or crashed, invalid policy.

| Option | For | Against |
|---|---|---|
| A. Block everything except the login server | Consistent with block by default; closing the application is not a bypass | A fault cuts off browsing |
| B. Allow everything | Browsing survives faults | Any fault disables the filter |

**Recommendation:** A, with a page that states the actual cause ("not logged
in", "application not running") instead of a plain "blocked".

**Decision (2026-12-20):** A, fail closed. With B, closing the application would
bypass the filter.

| Situation | Traffic | Message |
|---|---|---|
| Not logged in, or login expired | All blocked | Log in to URL Filter first |
| Wrong username or password | All blocked | Login failed |
| Web server unreachable at login | All blocked | Can't reach the login server. The login form stays open, to try again |
| Web server unreachable after login | Filtered with the current policy | None, unless a refresh was requested (D9) |
| Application missing or won't start | All blocked | The filtering application is not running |
| Application crashes mid-session | Approved domains work, new ones are blocked | Same, while the extension tries to restart it |
| Invalid policy | All blocked | Your policy has an error, with the reason |
| Domain not in the policy | That domain is blocked | Blocked by your policy |

- Only the last row is a `BLOCKED` verdict. The application's API reports errors
  separately from verdicts.
- A login lasts until logout, Chrome closing or token expiry (D9).
- The token and the policy are held in memory only. The password is never stored.
- No separate retry button, as planned at first: the login form already does this.
- The block-all rule needs an exception for the extension's own requests to the
  web server (found in the D3 prototype).

## D7. Policy format

**Status:** Decided

| Option | For | Against |
|---|---|---|
| A. JSON allow list | Easy to produce in Python and extend through the version field; the extension only passes it on (D3) | Needs a JSON library in C++ |
| B. Plain text, one pattern per line | Trivial to parse | No room for metadata or versioning |
| C. JSON with allow and deny lists | Can express exceptions | Needs precedence rules; a D5 regex can already exclude subdomains |
| D. JSON with either an allow or a deny list, never both | An organization can work with a white-list or a black-list; no precedence rules | Deny mode needs more checks, and its mistakes allow instead of block |

**Recommendation:** D, proposed by the owner. An allow list looks like this:

```json
{
  "version": 1,
  "allow": [
    { "domain": "example.com" },
    { "domain": "example.org", "subdomains": "www|api" }
  ]
}
```

**Decision (2026-12-20):** D. All traffic is blocked until login; the policy then
decides for each domain. A policy contains exactly one of `allow` or `deny`, with
entries as defined in [D5](#d5-domain-and-subdomain-matching).

| | Domain is listed | Domain is not listed |
|---|---|---|
| `allow` | `ALLOWED` | `BLOCKED` |
| `deny` | `BLOCKED` | `ALLOWED` |

Validation is strict. A lenient parser would read the typo `subdomain` as "no
`subdomains`", which matches every subdomain.

| Case | Result |
|---|---|
| Unknown field | Invalid policy |
| Missing or unsupported `version` | Invalid policy |
| Both `allow` and `deny`, or neither | Invalid policy |
| `domain` empty, or containing a scheme, path, port or `*` | Invalid policy |
| Invalid `subdomains` regex | Invalid policy |
| Empty `allow` list | Valid: nothing is permitted |
| Empty `deny` list | Valid: everything is permitted |

An invalid policy blocks everything and shows the reason ([D6](#d6-failure-behaviour)).

**Schema:** `policy.schema.json` defines the format for policy authors, `add_user.py`
and the tests. The application does not use it: a schema cannot detect an invalid
regex, and would need another C++ library. The tests run the same
policies through both, so that they cannot drift apart.

**Repeated fields**, such as two `allow` lists, are rejected where policies are written
by hand: in `add_user.py` and when the web server loads its users file. The
application does not check for them, because the extension's JSON parser keeps only
the last one, so they can never reach it.

**Left out:** the username and expiry (the JWT covers them), and a signature on
the policy (a user able to alter it could also disable the extension).

## D8. Build and test tools

**Status:** Decided

**Requirement from D2:** the application must support being built for multiple
platforms. The initial version will probably include at least Linux and Windows.

### C++ application

**Decision (2026-12-20):**

| Need | Choice | Main alternative and why not |
|---|---|---|
| Build system | CMake | Makefile: platform differences maintained by hand |
| Linux compiler | GCC | |
| Windows compiler | MinGW-w64, run from Linux or on Windows | MSVC: a second build environment. Can be added later through CMake |
| JSON | `nlohmann/json` | Own parser: needless work and risk |
| Regex | PCRE2 ([D5](#d5-domain-and-subdomain-matching)) | `std::regex`: crashes and exponential time. Others are compared in D5 |
| Tests | pytest, through the framing script ([D1](#d1-extension-to-application-transport)) | GoogleTest: unnecessary for a small program whose behaviour is all visible in its input and output |

- The same tests run against the Linux and the Windows executables, and on a
  Linux debug build with GCC's address and undefined-behaviour sanitizers.
- The test policies and domains are a data file.
- Error replies carry a specific reason, so that tests can check it.

### Python web server and test tooling

**Decision (2026-12-20):**

| Need | Choice | Main alternative and why not |
|---|---|---|
| Web server | Flask | FastAPI: more than two endpoints need. Standard library: more code to write |
| JWT | PyJWT, signed with a shared secret (HS256) | Public/private keys: no benefit when one server creates and checks the tokens |
| Tests | pytest | |
| Packages | `venv` and `requirements.txt` | `uv`: faster, but less widely installed |

- The signing secret is never in Git. It comes from an environment variable, or is
  generated at startup, in which case a restart makes existing tokens invalid.
- The framing script uses only the standard library.

### TypeScript extension

**Decision (2026-12-20):**

| Need | Choice | Main alternative and why not |
|---|---|---|
| Compiler | `tsc` only, without a bundler | `tsc` plus esbuild: see below |
| Unit tests | Node's built-in test runner | Vitest: an extra tool without a need for it yet |
| User interface | Plain HTML and CSS | React or similar: too much for a login form and a few buttons |
| Packages | npm: `typescript`, `@types/chrome`, `@types/node`, for development only | |

We compile the extension with `tsc` only, without a bundler. The extension has no
external libraries at run time and only a handful of source files, which Chrome
can load directly as modules. A bundler would add a tool and a build step without
a real benefit. If we later need a run-time library, one can be added without
major code changes.

- Logic worth unit testing, such as when to reload and when to clear approved
  domains, is kept in functions that do not call Chrome directly.
- Behaviour in real Chrome is tested by Python scripts that control a Chrome with a
  temporary profile, here and in GitHub Actions. This replaced the manual checklist
  planned at first, because the prototype's script turned out to work well.

### Layout and installation

**Decision (2026-12-20):**

```
app/         C++ application
server/      Python web server and its tests
extension/   TypeScript extension and its tests
tests/       framing script and end-to-end tests
install/     install scripts and the users' README
docs/        design documents
```

- A public key in the extension's manifest keeps its ID the same on every
  computer, because the application's manifest must name that ID.
- The user unpacks the archive where it can stay. An install script registers the application
  in that folder, and copies nothing.

**Changed on 2026-12-20:** at first, the script copied the files to a fixed folder, so that Chrome
does not run them from the WSL network path. That matters only during development. For users it
added a second copy in a place that they did not choose, and unpacking the archive in that same
place would have deleted the new files.

## D9. Login and policy API

**Status:** Decided

How the web server knows which user is asking for a policy. The interviewer left
the choice open, and noted that a JWT avoids keeping sessions and that the policy
would be fetched by an API call once authenticated.

| Option | For | Against |
|---|---|---|
| A. One call: username and password in, policy out | Minimal server | Every policy update needs the password again; no time limit |
| B. Login returns a JWT, which then fetches the policy | Policy can be refreshed without the password; token expiry limits the login | Slightly more server work, with a JWT library |

**Recommendation:** B.

**Decision (2026-12-20):** B.

- `POST /login` takes a username and password, and returns a JWT and its lifetime.
- `GET /policy` takes the JWT and returns that user's policy, with a checksum of
  it in the `ETag` header.
- The server stores no sessions; it checks the token's signature and expiry.
- The server runs on the user's computer, and its address is fixed in the extension.
- The token lifetime is 8 hours, configurable on the server.
- The extension has a "Refresh Policy" button. It sends the stored checksum back in
  the `If-None-Match` header, so the server can tell whether the policy changed:

| Server's answer | Result |
|---|---|
| `304 Not Modified` | Keep the approved domains and show "Policy is up to date" |
| `200` with a new policy | Replace the policy and its checksum, and clear all approved domains |
| Token rejected or expired | Log out and block everything |
| Server unreachable | Keep the current policy and show "Couldn't refresh" |

**Rejected:** the policy checksum inside the JWT. A token cannot change after it is
issued, so once the policy changed, every refresh would report a change until the
next login.

**Left for later:** periodic refresh. It would run the same code on a timer, with
no API change, and most replies would be `304`.

## D10. Users and roles

**Status:** Decided

How the web server chooses the policy for a user.

| Option | For | Against |
|---|---|---|
| A. Every user has their own policy | Simplest | The same change is repeated for many users |
| B. Each user has either a role with a predefined policy, or a custom policy | Managed per group, with room for exceptions | Slightly more server work |
| C. A role plus per-user additions | Most flexible | Needs merging rules, especially between `allow` and `deny` |

**Recommendation:** B, proposed by the owner.

**Decision (2026-12-20):** B. Roles exist only in the web server; the extension and
the application receive an ordinary policy.

```json
{
  "roles": {
    "student": { "version": 1, "allow": [ { "domain": "example.org" } ] },
    "admin":   { "version": 1, "deny":  [] }
  },
  "users": {
    "dana": { "password_hash": "...", "role": "student" },
    "noam": { "password_hash": "...", "policy": { "version": 1, "allow": [ { "domain": "example.com" } ] } }
  }
}
```

- Each user has exactly one of `role` or `policy`. The server checks this and that
  every role exists at startup, and refuses to start with a clear message. It picks up
  later changes to the file, because restarting it could end all logins.
- The server does not validate the policies when it runs; the application does (D7).
- The JWT identifies only the user. The role is looked up on every policy request,
  so a role change takes effect at the next refresh.
- Passwords are stored hashed.
- Users are added with a command-line script, `add_user.py`, which takes a role or
  a policy file and asks for the password. It checks the policy file against the schema.
- The demo users cover an allow list, a deny list, an unrestricted user and an
  invalid policy.

**Rejected:** a registration page or endpoint. It would need administrator accounts
and permissions, and the web server is not the focus.

**Left for later:** option C.

## D11. Reproducible builds

**Status:** Decided

How to build the packages without relying on locally installed tools.

| Option | For | Against |
|---|---|---|
| A. Local tools only | Nothing to set up for containers | Results depend on each computer |
| B. One container image with all tools | Simple | Slow to change; one base for everything |
| C. One `Containerfile` with several stages | One command; each part has a fitting base; only changed parts are rebuilt | Slightly more to learn |
| D. Separate container files | Parts are independent | Needs a script to order them and pass files between them |

**Recommendation:** C.

**Decision (2026-12-20):** C, usable with Podman or Docker.

| Stage | Based on | Does |
|---|---|---|
| `app` | Ubuntu 24.04 | Builds the Linux, Windows and sanitizer executables |
| `app-test` | The `app` stage plus Python | Tests the Linux executables, the schema and the web server |
| `extension` | Official Node.js image | Compiles the extension and tests its logic |
| `packages` | The `app-test` stage | Makes one archive for Windows, one for Linux, and one of the demo server for both |
| Last stage | Empty image | Holds the archives, for copying to `dist/` |

- The container runs the ordinary `cmake` and `npm` commands, which also work
  without it.
- Base images and libraries have pinned versions. The compilers and CMake are the
  ones in Ubuntu 24.04, which receive only small updates.
- Executables are linked statically where possible.
- `packages` is based on `app-test`. Builders skip unused stages, so the tests would
  otherwise never run.
- Containers are for building only. Chrome and the application run on the real
  machine.

**GitHub Actions** runs on every push:

1. A Linux job runs the `Containerfile` and saves the archives.
2. A Linux and a Windows machine each build the project with their own tools, test that build
   and the executable from the archive, and run the browser tests with the installed archive.

The second step does not use containers, because GitHub's Windows machines cannot run Linux
ones. When the owner chooses to make a version, pushing a tag such as
`v1.0.0` publishes the tested archives as a GitHub Release. The tag must match the version in the
extension's manifest.

**Demo server (2026-12-21):** the release also has `url-filter-demo-server.zip`, the same for
both systems. Its start scripts create a Python environment in the folder the first time and then
start the server, so that trying the project needs no clone and no `venv` commands. It is
separate from the product archives, because those stand for what users install, while the server
stands in for the organization's, with demo passwords that are public. The Python packages are
downloaded on the first start instead of being included, because one of them contains compiled
code that differs per system. Before this, the server had to be run from a copy of the project.

**Not now:** storing the container image in GitHub's registry. Anyone can recreate
it, and users need the archives. Reconsider if builds are slow.

**When:** together with the first C++ code, then extended with each component.

## D12. Supported browsers

**Status:** Decided

Edge, Chromium and others are built from Chrome's code and run the same extension. They differ
in where they look for the application.

| Option | For | Against |
|---|---|---|
| A. Chrome only | Least to test | Edge is installed on every Windows computer, and would be an unfiltered way out |
| B. Chrome and Edge | Covers the most common browsers; both can be tested automatically | Every test runs twice |
| C. Every browser based on Chromium | Widest | Claims support for browsers that we do not test |

**Recommendation:** B.

**Decision (2026-12-20):** B.

| Browser | Windows, under `HKCU\Software` | Linux, under `~/.config` |
|---|---|---|
| Chrome | `Google\Chrome` | `google-chrome` |
| Edge | `Microsoft\Edge`, then `Chromium` and `Google\Chrome` | `microsoft-edge` |

- The install scripts always register the application for both browsers, without asking or
  detecting. A registration for a browser that is not installed does no harm, and works if it is
  installed later.
- Edge on Windows also finds Chrome's registration. It gets its own anyway, so that it does not
  depend on that.
- The extension is the same for both, with the same ID, and must be loaded in each.
- Another browser needs one more entry in each install script, and a test run.

## Template

```markdown
## D<n>. <Question>

**Status:** Open

| Option | For | Against |
|---|---|---|

**Recommendation:** <option and reason>

**Decision (YYYY-MM-DD):** <option and reason>
```
