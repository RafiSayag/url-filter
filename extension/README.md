# Chrome extension

So far: login, fetching and refreshing the policy, logout and expiry. **It does not
filter anything yet.** The connection to the application and the blocking come next.

## Build

`podman build --output dist .` in the project folder puts it in `dist/extension`.

Without containers, with Node.js 24, in this folder: `npm ci`, then `npm run check`,
`npm test` and `npm run build`, which puts it in `build/extension`.

## Try it

1. Start the [web server](../server/README.md).
2. Copy the extension to a Windows folder, in PowerShell:

   ```
   robocopy "\\wsl.localhost\Ubuntu\home\rafi\url-filter\dist\extension" "$HOME\url-filter-extension" /MIR
   ```

3. In `chrome://extensions`, turn on Developer mode, choose "Load unpacked" and select
   that folder. After copying a new version, press the reload button there.
4. Click the extension's button and log in as one of the demo users.

## Code

| File in `src/` | Role |
|---|---|
| `background.ts` | Entry point: connects the parts to Chrome |
| `session.ts` | Login, refresh, logout and expiry. Does not use Chrome directly |
| `server.ts` | The two requests to the web server |
| `messages.ts` | Types of the messages between the popup and the background |
| `popup.ts` | The window behind the extension's button |

`static/` has the files that are copied as they are. The `key` in the manifest is a public
key that gives the extension the same ID on every computer. The private key was not kept;
it would only be needed to package the extension outside the Chrome Web Store.

## Browser tests

`browser-tests/` runs the built extension in a temporary Chrome profile, with the real web
server. With Windows Python, after installing `tests/requirements.txt`:

```
python -m pytest extension/browser-tests --extension dist/extension
```
