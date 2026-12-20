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

## When to reload: two rules compared

Both rules reload once per batch of new domains. "Quiet" reloads after 400 ms
without new answers. "Load" also waits until the page has finished loading, for at
most 10 seconds. Reloads per visit in separate runs, with the limit raised to 10:

| Site | Visit | Quiet | Load |
|---|---|---|---|
| github.com | First | 3 | 3, 3 |
| github.com | Second | 0 | 0, 0 |
| stackoverflow.com | First | 1, 1, 2 | 1, 1, 1 |
| stackoverflow.com | Second | 2, 2, 1 | 1, 2, 1 |
| bbc.com | First | 3, 2, 2 | 2, 2, 10 |
| bbc.com | Second | 3, 2, 5 | 1, 4, 4 |
| ynet.co.il | First | 10, 7, 9 | 3, 0, 6 |
| ynet.co.il | Second | 5, 2, 4 | 4, 2, 4 |

- "Load" helps on the first visit to ynet.co.il. Elsewhere there is no clear
  difference: the reloads come from real chains of domains.
- It makes the last reload later on some sites: 4.7 s against 5.4 and 7.0 s on
  github.com.
- The sample is small and the sites change between visits. The ynet.co.il visit with
  0 reloads checked only 25 domains instead of 74 to 90. Several ynet.co.il visits were
  still reloading when the 45-second measurement ended, so their counts are minimums.
- A page that redirects to another address, as bbc.com did to bbc.co.uk, starts a
  new reload count. The product should count per tab and visit instead.

## Run the tests

In WSL, in this folder: `python3 site.py`

In Windows, with Windows Python: `python run_tests.py`, or `python run_tests.py real`
to include the public sites. It uses a temporary Chrome profile. The other
arguments are described at the top of the script.

## Try it by hand

Use a separate Chrome profile, because the extension blocks all traffic until you
log in. Copy the `extension` folder to a Windows folder, open `chrome://extensions`,
turn on Developer mode, choose "Load unpacked" and select the copy. Then set the
login state and the policy in the extension's popup.
