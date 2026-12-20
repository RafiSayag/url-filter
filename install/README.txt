URL Filter
==========

Blocks all web traffic in Chrome until you log in, and then every domain that your policy
does not allow.

1. Install the files:

     Windows, in PowerShell, in this folder:
       powershell -ExecutionPolicy Bypass -File install.ps1

     Linux:
       sh install.sh

2. In Chrome, open chrome://extensions, turn on Developer mode, choose "Load unpacked" and
   select the folder that the script names.

3. Click the URL Filter button in Chrome's toolbar and log in.

No website opens in this Chrome profile until you log in. Logging in needs your
organization's web server. For a demonstration, run the one in the project's "server" folder.

To update, log out, run the script of the new version, and press the reload button of URL
Filter in chrome://extensions.

To uninstall, run the script with -Uninstall (Windows) or --uninstall (Linux), and remove
the extension in chrome://extensions.

The "licences" folder has the licences of the libraries in the application.
