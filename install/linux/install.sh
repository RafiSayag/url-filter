#!/bin/sh
# Installs the URL filter for the current user, or updates it. With --uninstall, removes it.
set -eu

source=$(cd "$(dirname "$0")" && pwd)
target=$HOME/.local/share/url-filter
hosts=$HOME/.config/google-chrome/NativeMessagingHosts
manifest=$hosts/com.url_filter.app.json

# Removes only what this script installs
rm -rf "$target/application" "$target/extension"

if [ "${1:-}" = --uninstall ]; then
    rm -f "$manifest"
    echo "Uninstalled. Remove the extension in chrome://extensions."
    exit 0
fi

mkdir -p "$target/application" "$hosts"
install -m 755 "$source/url-filter" "$target/application/url-filter"
cp -r "$source/../extension" "$target/extension"

# Tells Chrome where the application is. On Linux, the path must be absolute.
cat > "$manifest" <<JSON
{
  "name": "com.url_filter.app",
  "description": "URL filtering application",
  "path": "$target/application/url-filter",
  "type": "stdio",
  "allowed_origins": ["chrome-extension://dnnlnagmhdjbhcloacbiabhlgnnleppd/"]
}
JSON

echo "Installed in $target"
echo 'In chrome://extensions, turn on Developer mode, choose "Load unpacked" and select:'
echo "    $target/extension"
echo "If the extension is already loaded from there, press its reload button instead."
