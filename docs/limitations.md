# Known Limitations

What the product does not do, or does imperfectly, by design. The reasons are in
[decisions.md](decisions.md). Most come from the design; those measured in
the D3 prototype say so.

## Not covered by the filter

- **Other programs.** Only web requests made by pages in Chrome are filtered, not
  other applications or Chrome's own background traffic.
- **Other browsers.** The filter protects only the browser it is installed in. It has
  been tested in Chrome and Edge. The install scripts do not register the application for others.
- **A moved or deleted installation folder.** The browser runs the application from where it was
  unpacked. Without it, everything new stays blocked.
- **Other Chrome profiles.** The extension must be installed in each profile.
- **Pages that are already open.** After a logout or a policy change they stay
  visible; only their new requests are affected.
- **The first moments after Chrome starts.** Chrome can open a page before it has loaded the
  extension. The page is replaced as soon as the extension runs, but it can be visible for a
  moment, and its first requests are sent.
- **WebRTC.** Direct audio, video and data connections bypass the extension's rules.
- **Incognito windows**, unless the user enables the extension there.
- **A user who disables or removes the extension.** Preventing that needs a
  browser managed by the organization. Turning off Chrome's Developer mode also disables
  an extension that was installed with "Load unpacked".
- **Anything finer than a domain.** Paths and query strings are not considered.

## Effects of checking a domain on first use (D3)

- The first visit to a domain in a session is slightly delayed by the "checking" page.
- A page that uses new domains is briefly incomplete, then reloads by itself.
- If the automatic reload limit is reached, or the page is the result of a form, the user
  must reload the page. The same goes for a very busy computer, where the answer for a new
  domain can come more than 3 seconds after the page has loaded.
- A page from a site's service worker, or from memory after a logout, can be visible for a
  moment before the checking page replaces it.
- Submitting a form to a domain that has not been checked yet loses the form data
  (confirmed in the prototype).
- A verdict is reused until logout or a policy change. The application is not
  asked again for every request.
- About 2500 approved domains can be remembered, because Chrome allows up to 5000
  session rules and each domain needs two. After that, each new one replaces the oldest, whose
  content is blocked and checked again the next time it is used.

## Effects of checking every domain (D4)

- An allowed site can look broken until the other domains it depends on, such as
  CDNs, are added to the policy.

## Effects of the policy format (D5)

- Allowing a shared hosting domain, such as `github.io`, without a `subdomains`
  regex allows every site hosted under it.
- A badly written regex can need too many steps for some domains. Those domains are
  blocked with an error, unless an entry before it in the list already matched.
- The step limit is per regex, so a policy with very many slow regexes for the same domain
  can still take more than 5 seconds. That counts as an application failure.
- A policy must fit, together with the rest of the request, in a message of 1 MiB.
  With a larger one, no domain can be checked, so everything stays blocked.

## IP addresses

- Sites opened by an IPv6 address are always blocked, even with a deny list.
- IPv4 addresses are compared like names. An allow list can contain them, but only
  one by one, not as ranges.

## Effects of deny lists (D7)

- Users visit more new domains than with an allow list, so the first-use checks
  and reloads are more noticeable. In the prototype, sites with many advertising
  domains reloaded three times, and still asked for a manual reload.
- A missing or misspelled domain is allowed, and nobody is told.
- Opening a blocked site by its IPv4 address can get around the filter. With an
  allow list, an unlisted address is blocked.

## Policy integrity

- The policy is not signed. A skilled user could alter it between the web server
  and the application.

## Effects of the login and policy API (D6, D9)

- A policy changed on the server takes effect only when the user presses "Refresh
  Policy" or logs in again, so at the latest after the token expires. Users whose
  access was reduced have no reason to refresh.
- A token cannot be cancelled before it expires.
- A fault in the application, or no access to the web server at login, stops
  browsing.
- Nothing limits the number of login attempts.
- The web server must run on the user's own computer, because its address is fixed.
- The demo server needs Python 3.10 or newer, and an internet connection on its first start.
- The web server is a mock and uses plain HTTP on localhost. A real product needs
  HTTPS, because the password and the token travel to the server.
