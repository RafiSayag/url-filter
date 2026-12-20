# Design Options and Decisions

One entry per design question: the options, the recommendation and the final
decision.

- **Open**: options listed, waiting for the owner to decide.
- **Decided**: the choice, its date and the reason are recorded in the entry.
- **Superseded**: replaced by a later entry, which it links to. Keep the old text.

## Summary

| # | Question | Status | Recommended / decided |
|---|---|---|---|
| [D1](#d1-extension-to-application-transport) | Extension to application transport | Decided | Native messaging only, replaceable transport |
| [D2](#d2-where-the-application-runs) | Where the application runs | Decided | Windows, portable code |
| [D3](#d3-how-the-extension-blocks-traffic) | How the extension blocks traffic | Open | Block-all rule plus a "checking" page |
| [D4](#d4-content-loaded-from-other-domains) | Content loaded from other domains | Open | Check every domain |
| [D5](#d5-meaning-of--in-patterns) | Meaning of `*` in patterns | Open | Subdomains only |
| [D6](#d6-failure-behaviour) | Failure behaviour | Open | Block everything except login |
| [D7](#d7-policy-format) | Policy format | Open | JSON allow list |
| [D8](#d8-build-and-test-tools) | Build and test tools | Open | Depends on D1 and D2 |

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

**Recommendation:** A. The README targets software running on end-users' computers.

**Decision (2026-12-20):** A, a native Windows program with portable code.
Testing will be done mostly in Chrome on Windows. Building for more than one
platform is a requirement on [D8](#d8-build-and-test-tools).

## D3. How the extension blocks traffic

**Status:** Open. Needs a small prototype before it is final.

**Constraint:** current Chrome extensions (Manifest V3) cannot pause a request
while they wait for the application. The `webRequestBlocking` permission is
reserved for extensions installed by an organization's policy, and even then
`onBeforeRequest` needs an immediate answer. Ordinary extensions use
`declarativeNetRequest`: rules registered in advance, which Chrome applies itself.

| Option | For | Against |
|---|---|---|
| A. Block everything by rule. Send page visits to an extension "checking" page, which asks the application and, if `ALLOWED`, adds a temporary allow rule and continues | Blocks by default; the application makes every verdict; installs like any extension | Short delay on the first visit; content from a new domain is blocked the first time, so the page must be reloaded after approval |
| B. Convert the policy directly into browser rules | Fastest and simplest | Bypasses the application, which the README requires |
| C. Install by organization policy and use `webRequestBlocking` | Sees every request | Still cannot wait for the application; needs a managed browser |

**Recommendation:** A.

**Consequences of A**

- Allow rules act as a verdict cache. Clear them on logout and on policy change.
- Chrome allows up to 5000 session rules, which limits the cache size.
- "Verify every domain access" becomes "verify each domain the first time it is
  accessed in a session".

## D4. Content loaded from other domains

**Status:** Open

An allowed page often loads scripts and images from other domains, such as CDNs.

| Option | For | Against |
|---|---|---|
| A. Check every domain | Matches "block all traffic not explicitly permitted" | Allowed sites can look broken until their CDN domains are in the policy |
| B. Check only the site the user opens | Allowed sites work normally | Looser than the README; unlisted domains still receive traffic |

**Recommendation:** A. The extension should show which domains were blocked on
the current page, so that a policy is easy to correct.

## D5. Meaning of `*` in patterns

**Status:** Open

| Option | `a.example.com` | `a.b.example.com` | `example.com` |
|---|---|---|---|
| A. Subdomains only | match | match | no match |
| B. Subdomains and the domain itself | match | match | match |
| C. One level only, like TLS certificates | match | no match | no match |

**Recommendation:** A. The pattern permits only what it says; list
`example.com` separately when it is wanted.

**Also to settle:** whether `*` may appear anywhere else (`ads*.example.com`) or
alone (`*`, allow everything). Proposed: only as a leading `*.`, and reject
anything else as an invalid policy.

## D6. Failure behaviour

**Status:** Open

Cases: not logged in, failed login, web server unreachable, application missing
or crashed, invalid policy.

| Option | For | Against |
|---|---|---|
| A. Block everything except the login server | Consistent with block by default; closing the application is not a bypass | A fault cuts off browsing |
| B. Allow everything | Browsing survives faults | Any fault disables the filter |

**Recommendation:** A, with a page that states the actual cause ("not logged
in", "application not running") instead of a plain "blocked".

## D7. Policy format

**Status:** Open

| Option | For | Against |
|---|---|---|
| A. JSON allow list | Fits all three languages; can be extended through the version field | Needs a JSON library in C++ |
| B. Plain text, one pattern per line | Trivial to parse | No room for metadata or versioning |
| C. JSON with allow and deny lists | Can express exceptions | Needs precedence rules; not required by the README |

**Recommendation:** A. For example:

```json
{ "version": 1, "allow": ["example.com", "*.example.org"] }
```

## D8. Build and test tools

**Status:** Open. Options to be compared once D1 and D2 are decided, since they
determine the C++ toolchain.

**Requirement from D2:** the application must support being built for multiple
platforms. The initial version will probably include at least Linux and Windows.

## Template

```markdown
## D<n>. <Question>

**Status:** Open

| Option | For | Against |
|---|---|---|

**Recommendation:** <option and reason>

**Decision (YYYY-MM-DD):** <option and reason>
```
