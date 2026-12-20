#!/bin/sh
# Tells Chrome and Edge, for the current user, that the filtering application is in this
# folder. With --uninstall, undoes it. Copies nothing.
set -eu

folder=$(cd "$(dirname "$0")" && pwd)

# For both browsers, also if one is not installed: it may be later
for browser in google-chrome microsoft-edge; do
    hosts=$HOME/.config/$browser/NativeMessagingHosts
    if [ "${1:-}" = --uninstall ]; then
        rm -f "$hosts/com.url_filter.app.json"
        continue
    fi
    mkdir -p "$hosts"
    # On Linux, the path must be absolute
    cat > "$hosts/com.url_filter.app.json" <<JSON
{
  "name": "com.url_filter.app",
  "description": "URL filtering application",
  "path": "$folder/url-filter",
  "type": "stdio",
  "allowed_origins": ["chrome-extension://dnnlnagmhdjbhcloacbiabhlgnnleppd/"]
}
JSON
done

if [ "${1:-}" = --uninstall ]; then
    echo "Uninstalled. Remove the extension in chrome://extensions or edge://extensions, then delete this folder."
    exit 0
fi

echo "Installed. Keep this folder where it is."
echo 'In chrome://extensions or edge://extensions, turn on Developer mode, choose "Load unpacked" and select:'
echo "    $folder/extension"
echo "If the extension is already loaded from there, press its reload button instead."
