URL Filter
==========

Blocks all web traffic in Chrome or Edge until you log in, and then every domain that your policy
does not allow.

1. Install the files:

     Windows, in PowerShell, in this folder:
       powershell -ExecutionPolicy Bypass -File install.ps1

     Linux:
       sh install.sh

2. Open chrome://extensions in Chrome, or edge://extensions in Edge. Turn on Developer mode,
   choose "Load unpacked" and select the folder that the script names. To filter both
   browsers, do this in each.

3. Click the URL Filter button in the browser's toolbar and log in.

No website opens in this browser profile until you log in. Logging in needs your
organization's web server. For a demonstration, run the one in the project's "server" folder.

To update, log out, run the script of the new version, and press the reload button of URL
Filter on the extensions page.

To uninstall, run the script with -Uninstall (Windows) or --uninstall (Linux), and remove
the extension on the extensions page.

URL Filter has the MIT licence. The "licences" folder has it, and the licences of the libraries
in the application.
