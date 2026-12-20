# Chrome extension

So far: login, policy, logout, expiry and the connection to the application. **It does
not filter anything yet.** The blocking comes next.

## Build

`podman build --output dist .` in the project folder puts it in `dist/extension`.

Without containers, with Node.js 24, in this folder: `npm ci`, then `npm run check`,
`npm test` and `npm run build`, which puts it in `build/extension`.

## Try it

1. Start the [web server](../server/README.md).
2. Install the application and the extension, in PowerShell:

   ```
   powershell -ExecutionPolicy Bypass -File "\\wsl.localhost\Ubuntu\home\rafi\url-filter\dist\windows\install.ps1"
   ```

3. In `chrome://extensions`, turn on Developer mode, choose "Load unpacked" and select
   the folder that the script names. After installing a new version, press the reload
   button there. To install while logged in, log out first: a running application cannot
   be replaced.
4. Click the extension's button and log in as one of the demo users.

## Code

| File in `src/` | Role |
|---|---|
| `background.ts` | Entry point: connects the parts to Chrome |
| `session.ts` | Login, refresh, logout and expiry. Does not use Chrome directly |
| `application.ts` | The connection to the application: requests, timeout, reconnecting |
| `filter.ts` | Answers whether a domain is allowed, from the session and the application |
| `server.ts` | The two requests to the web server |
| `messages.ts` | Types of the messages between the popup and the background |
| `popup.ts` | The window behind the extension's button |

`static/` has the files that are copied as they are. The `key` in the manifest is a public
key that gives the extension the same ID on every computer. The private key was not kept;
it would only be needed to package the extension outside the Chrome Web Store.

## Browser tests

`browser-tests/` installs the result of the container build in a temporary folder and runs
it in a temporary Chrome profile, with the real web server on a free port. It registers
its own copy of the application with Chrome while it runs, and then puts your registration
back. With Windows Python, after installing `tests/requirements.txt`:

```
python -m pytest extension/browser-tests --package dist
```
