# Verification Plan

How we show that the product does what [design.md](design.md) says. The
application comes first and is covered in most detail.

## 1. Approach

- The application is tested from the outside: a Python script starts the real
  executable, sends framed messages and checks the replies (D1, D8).
- Expected results are data files in `tests/cases/`, not code. Adding a case does
  not need programming.
- The same tests run against every build:

| Build | Runs in | Purpose |
|---|---|---|
| Linux | Container, WSL and GitHub Actions | Main test run |
| Linux with sanitizers | Container and WSL | Finds memory errors and undefined behaviour |
| Windows | Windows, here and in GitHub Actions | Tests the executable that users get |
| Linux and Windows, built without containers | GitHub Actions | Shows that the project builds with each system's own tools |

## 2. Test case files

| File | Content | Expected |
|---|---|---|
| `matching.json` | Valid policies, each with several domains | `ALLOWED` or `BLOCKED` per domain |
| `invalid_policies.json` | One fault per policy | `INVALID_POLICY` with the given `detail` |
| `invalid_domains.json` | Names that are not valid domains | `INVALID_DOMAIN` / `BAD_NAME` |
| `invalid_requests.json` | Faulty request messages as raw text | `INVALID_REQUEST` with the given `detail` and `id` |

`"schema_detects": false` marks faults that the schema cannot find.

## 3. Application

### Matching

| Area | Examples |
|---|---|
| Domain boundary | `badexample.com` and `example.com.evil.test` do not match `example.com` |
| Subdomain regex | Left out, empty, any, selected, exclusion; must match the whole part |
| Normalization | Upper case and a trailing dot, in the request and in the policy |
| Several entries | Any match is enough; overlapping entries |
| Allow and deny | The same domains in both modes; empty lists |
| Special names | IPv4 address, encoded international name, single label, longest name |

### Policy validation

Every `INVALID_POLICY` detail in the design has at least one case. A fault after a
matching entry must still be reported.

### Framing and process behaviour

These need exact bytes or process control, so they are written as code:

| Test | Expected |
|---|---|
| Several requests on one connection | One reply each, in order, with the right `id` |
| Two frames sent at once; one frame sent in small pieces | Same replies as when sent normally |
| Valid request after a faulty one | Error, then a normal verdict |
| Alternating policies on one connection | No effect of earlier requests |
| Bytes that are not valid UTF-8 | `INVALID_REQUEST` / `BAD_JSON`, then continues |
| Message containing bytes `0x0A`, `0x0D` and `0x1A` in its length or body | Unchanged on Windows, which alters them in text mode |
| End of input between frames | Exit code 0 |
| End of input inside the length or the body | Exit code 1 |
| Frame of exactly 1 MiB | Normal reply |
| Frame longer than 1 MiB | `INVALID_REQUEST` / `BAD_JSON`, exit code 1 |
| Started with the arguments that Chrome passes | Works normally |
| Any test | Nothing but frames on stdout |

### Speed

Up to 100 checks with a policy of 1000 regex entries. The time is reported, not
judged. Results with PCRE2: about 3 ms per check on Linux and 5.4 ms on
Windows, with the policy read again in every request.

### Hostile input

Very long texts, deeply nested JSON, and the longest and most nested regexes that are
accepted must give a reply, not a crash. Regexes that take exponential time must be
stopped well before the extension's limit of 5 seconds, and must not affect other domains.
Ordinary regexes must stay within the step limit for the longest names.

## 4. Policy schema

`docs/policy.schema.json` and the application define the same format.
`tests/test_policy_schema.py` runs the policies from section 2 through the schema, and
the application tests use the same files, so a difference between the two fails.

## 5. Web server

| Area | Cases |
|---|---|
| Login | Correct; wrong password; unknown user gives the same answer; malformed body |
| Token | Valid; missing; altered; expired; signed with another secret; user removed since |
| Policy | By role; custom; each demo user gets the expected policy |
| Refresh | Same `ETag` gives 304; changed policy or role gives 200 with a new `ETag` |
| Startup | Unknown role; user with both or neither of `role` and `policy`; repeated field in the users file |
| Changes while running | New policy or role is used; a faulty file is reported and ignored |
| Storage | Passwords are stored only as hashes |
| `add_user.py` | Role; own policy; faulty policy, unknown role, existing user, unusable username or password are refused |
| Demo users | Their policies give the expected verdicts in the application |
| Demo server archive | On Linux and Windows, in a folder with a space: the first start installs the packages, and a demo user can log in; the second start installs nothing |

## 6. Extension

Unit tests cover the decisions that do not need Chrome: state changes, when to
reload, when to clear approvals, and discarding late answers.

Behaviour in Chrome is tested in `extension/browser-tests/`, with the real web server, and the
application and extension installed from the archive for that system. GitHub Actions runs it on
Windows and Linux, in Chrome and in Edge. The reload count during redirects and after a restart of the background is
covered by the unit tests only. The list, based on the D3 prototype:

| Situation | Expected |
|---|---|
| Not logged in | Every page blocked: "is blocked", log in first |
| Login failed, or server not running | Still blocked, with the cause |
| Allowed page | Opens; its content appears after the automatic reload |
| Domain blocked by the policy | "is blocked by your policy"; blocked content is listed in the popup |
| Approved domain with a blocked subdomain | The subdomain stays blocked |
| Page on `www` whose API is on `api`, with a policy that allows only `www` | The page opens; its API calls fail without causing a reload; the popup lists the `api` domain |
| The same page after `api` is added to the policy and the policy is refreshed | The API calls work after the automatic reload |
| Site with a name of about 200 characters | Opens like any other; its name fits in the checking page and the popup |
| Page that always requests new domains | Stops after three reloads and offers "Reload" |
| Page that redirects during loading | The reload count continues |
| Application not installed, or closed during use | New domains blocked with the cause; recovers when it is back |
| User with an invalid policy | Everything blocked: "Your policy has an error", with the reason |
| Refresh: unchanged, changed, server not running | As described in D9; a page blocked before a refresh that allows it opens by itself |
| Logout, and token expiry | Everything blocked again, in every open tab and window |
| Domain approved in one tab | Opens in another tab without a new check |
| Chrome stops and restarts the background code | Login, approvals and reload counts are kept |
| Address with a username, such as `http://approved.test@other.test/` | Judged by the real host |
| Page that was opened before Chrome loaded the extension | Replaced by the checking page |
| Back button, or a site's service worker, after logout | "is blocked", log in first |
| Page that is the result of a form | Never reloaded automatically |
| The web server's address, opened by the user or by a page | Filtered like any other |

### Manual check

Chrome removes an extension that a test has installed when it starts again, so this needs an
installation through `chrome://extensions`:

| Steps | Expected | Result |
|---|---|---|
| Log in, open an allowed site, close all Chrome windows, start Chrome again with that site as the first page | Logged out; the site is replaced by "is blocked", log in first | Passed on 2026-12-20, version 0.2.0 |
| Then press F5 on that page | "is blocked", log in first | Passed on 2026-12-20, version 0.2.0 |
| The same steps in Edge, which has its own settings for staying active after its windows are closed | The same | Passed on 2026-12-20, version 0.2.0 |

## 7. Not verified

Items in [limitations.md](limitations.md) are known gaps, and are not tested unless
listed above.
