# Browser extension

Blocks all web traffic until the user logs in, and then every domain that the user's policy
does not allow. [design.md](../docs/design.md), section 6, describes how.

## Build

`podman build --output dist .` in the project folder puts it in `dist/windows/extension`
and in the archives.

Without containers, with Node.js 24, in this folder: `npm ci`, then `npm run check`,
`npm test` and `npm run build`, which puts it in `build/extension`.

## Try it

1. Start the [web server](../server/README.md).
2. Extract `dist/url-filter-windows.zip` to a Windows folder, not a WSL one, and in the extracted
   folder, run:

   ```
   powershell -ExecutionPolicy Bypass -File install.ps1
   ```

3. In `chrome://extensions` or `edge://extensions`, turn on Developer mode, choose "Load unpacked" and select
   the folder that the script names. For a new version, log out, because a
   running application cannot be replaced. Then extract it over the old one and press the reload
   button there.
4. Click the extension's button and log in as one of the demo users.

**From step 3 on, this Chrome profile can't open any website until you log in.** Use a separate
profile to keep your normal one working. To stop filtering, turn the extension off on
that page.

## Code

| File in `src/` | Role |
|---|---|
| `background.ts` | Entry point: connects the parts to Chrome |
| `session.ts` | Login, refresh, logout and expiry. Does not use Chrome directly |
| `application.ts` | The connection to the application: requests, timeout, reconnecting |
| `filter.ts` | Answers whether an address is allowed, and approves it in Chrome |
| `rules.ts` | Chrome's filtering rules, and the list of approved domains |
| `queue.ts` | Runs changes one at a time, in order |
| `visits.ts` | Per tab: blocked domains, and when to reload |
| `checking.ts` | The page shown in place of an address that is not approved |
| `server.ts` | The two requests to the web server |
| `messages.ts` | Types of the messages between the popup and the background |
| `popup.ts` | The window behind the extension's button |

`static/` has the files that are copied as they are. `common.css` has the colours of all pages,
for light and dark. The PNG icons are drawn from `icons/icon.svg`; after changing it, export
them again in the same sizes.

The `key` in the manifest is a public
key that gives the extension the same ID on every computer. The private key was not kept;
it would only be needed to package the extension outside the Chrome Web Store.

## Browser tests

`browser-tests/` installs the result of the container build in a temporary folder and runs
it in a temporary Chrome profile, with the real web server on a free port. It registers
its own copy of the application with Chrome while it runs, and then puts your registration
back. It works on Windows and Linux. After installing `tests/requirements.txt`:

```
python -m pytest extension/browser-tests --package dist
```

Add `--browser edge` to run them in Edge instead of Chrome.
