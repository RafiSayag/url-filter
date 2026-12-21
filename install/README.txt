URL Filter
==========

Blocks all web traffic in Chrome or Edge until you log in, and then every domain that your policy
does not allow.

1. Put this folder where it can stay: the browser runs the application from here. On Windows, use
   a folder on this computer, not a network folder. Then, in this folder:

     Windows, in PowerShell:
       powershell -ExecutionPolicy Bypass -File install.ps1

     Linux:
       sh install.sh

2. Open chrome://extensions in Chrome, or edge://extensions in Edge. Turn on Developer mode,
   choose "Load unpacked" and select the folder that the script names. To filter both
   browsers, do this in each.

3. Click the URL Filter button in the browser's toolbar and log in.

No website opens in this browser profile until you log in. Logging in needs your
organization's login server. For a demonstration, download url-filter-demo-server.zip from the
same release page, and follow the README.txt inside. Start it before you log in.

To update, log out, replace the files in this folder with the new ones, and press the reload
button of URL Filter on the extensions page. If you move the folder, run the script again and
load the extension from the new place.

To uninstall, run the script with -Uninstall (Windows) or --uninstall (Linux), remove the
extension on the extensions page, and delete this folder.

URL Filter has the MIT licence. The "licences" folder has it, and the licences of the libraries
in the application.
