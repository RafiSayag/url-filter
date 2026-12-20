# Prototype: block, ask and reload (D3)

Throwaway code that tests decision [D3](../../docs/decisions.md#d3-how-the-extension-blocks-traffic).
The application and the login are faked inside the extension. Do not build the
product on it.

## Result (2026-12-20, Chrome 159 on Windows, headless)

The cycle works; all 16 checks passed. What the prototype showed:

- The block-all rule also stops the extension's own requests. One rule must exempt
  requests that the extension itself makes to the web server.
- Chrome on Windows reaches a server in WSL through `localhost`.
- Approving a domain must not approve its subdomains, so allow rules match the
  exact scheme and host. That takes two rules per domain (`http` and `https`), so
  the 5000-rule limit means about 2500 domains.
- A form sent to an unchecked domain arrives as a plain `GET`, without its data.

Real sites with an empty deny list, so that every domain is checked and allowed.
This is the worst case for reloads:

| Site | First visit: reloads / domains checked | Second visit |
|---|---|---|
| wikipedia.org | 0 / 1 | 0 / 0 |
| github.com | 3 / 9 | 0 / 0 |
| stackoverflow.com | 1 / 8 | 1 / 2 |
| bbc.com | 3 / 19, limit reached | 3 / 37, limit reached |
| ynet.co.il | 3 / 71, limit reached | 2 / 6 |

Sites with many advertising and tracking domains keep asking for new ones, so they
reload repeatedly. One run per site; numbers vary.

## Run the tests

In WSL, in this folder: `python3 site.py`

In Windows, with Windows Python: `python run_tests.py`, or `python run_tests.py real`
to include the public sites. It uses a temporary Chrome profile.

## Try it by hand

Use a separate Chrome profile, because the extension blocks all traffic until you
log in. Copy the `extension` folder to a Windows folder, open `chrome://extensions`,
turn on Developer mode, choose "Load unpacked" and select the copy. Then set the
login state and the policy in the extension's popup.
