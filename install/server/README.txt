URL Filter demo server
======================

A stand-in for an organization's login server, to try URL Filter with. It checks usernames and
passwords, and gives the extension each user's policy. It is for demonstrations only.

It needs Python 3.10 or newer, and an internet connection the first time it starts.

Start it in this folder:

  Windows, in PowerShell:
    powershell -ExecutionPolicy Bypass -File start-server.ps1

  Linux:
    sh start-server.sh

The first start installs the packages that the server needs in the folder .venv here, which
takes a minute. Then the server listens on http://localhost:8080, where the extension expects
it. Keep the window open while you use the extension, and press Ctrl+C to stop the server.


Demo users
----------

The password is the user name followed by "-demo".

  student    Allow list: wikipedia.org opens, example.org does not
  employee   Deny list: youtube.com is blocked, most other sites open
  admin      Empty deny list: everything opens
  custom     Own policy with a regex: github.com opens, api.github.com does not
  broken     Own policy with an invalid regex: everything is blocked, with the reason


More
----

Users and policies are in server/users.json. The running server picks up changes to it; if a
change is faulty, it says so and keeps the previous content. To add a user, after the first
start:

  Windows:  .venv\Scripts\python server\add_user.py dana --role student
  Linux:    .venv/bin/python server/add_user.py dana --role student

Use --policy FILE instead of --role to give a user a policy of their own. Options of the
start scripts: --port N, --users FILE, --token-seconds N. Logins end when the server
restarts, unless the environment variable URL_FILTER_SECRET holds a secret of at least
32 characters.

To remove the server, delete this folder.

The server has the MIT licence, which is in licence.txt. The packages in .venv come with their
own licences.
