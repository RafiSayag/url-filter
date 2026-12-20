#!/bin/sh
# Installs the URL filter for the current user, or updates it. With --uninstall, removes it.
set -eu

source=$(cd "$(dirname "$0")" && pwd)
target=$HOME/.local/share/url-filter

# Prints the files in which Chrome and Edge look for the application
manifests() {
    for browser in google-chrome microsoft-edge; do
        echo "$HOME/.config/$browser/NativeMessagingHosts/com.url_filter.app.json"
    done
}

# Removes only what this script installs
rm -rf "$target/application" "$target/extension"

if [ "${1:-}" = --uninstall ]; then
    manifests | while read -r manifest; do rm -f "$manifest"; done
    echo "Uninstalled. Remove the extension in chrome://extensions or edge://extensions."
    exit 0
fi

mkdir -p "$target/application"
install -m 755 "$source/url-filter" "$target/application/url-filter"
cp -r "$source/extension" "$target/extension"

# For both browsers, also if one is not installed: it may be later. On Linux, the path must
# be absolute.
manifests | while read -r manifest; do
    mkdir -p "$(dirname "$manifest")"
    cat > "$manifest" <<JSON
{
  "name": "com.url_filter.app",
  "description": "URL filtering application",
  "path": "$target/application/url-filter",
  "type": "stdio",
  "allowed_origins": ["chrome-extension://dnnlnagmhdjbhcloacbiabhlgnnleppd/"]
}
JSON
done

echo "Installed in $target"
echo 'In chrome://extensions or edge://extensions, turn on Developer mode, choose "Load unpacked" and select:'
echo "    $target/extension"
echo "If the extension is already loaded from there, press its reload button instead."
