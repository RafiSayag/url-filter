# URL Filtering Service

This project was given as an interview homework, to demonstrate capabilities 
and learning capacity of the candidate.
The task is to create a URL Filtering service that is accessed through a 
chrome extension.

## Getting started

You need Windows with Chrome, and WSL with Podman (or Docker) and Python 3.

**The extension blocks every website in its Chrome profile until you log in.** Use a
separate profile to keep your normal one working.

1. In WSL, in this folder, build and test everything:

   ```
   podman build --output dist .
   ```

2. Start the web server and leave it running:

   ```
   python3 -m venv .venv
   .venv/bin/pip install -r server/requirements.txt
   .venv/bin/python server/web_server.py
   ```

3. Copy `dist/url-filter-windows.zip` to a Windows folder, extract it, and follow the
   `README.txt` inside.
4. Log in as one of the [demo users](server/README.md#demo-users). As `student`,
   `wikipedia.org` opens and `example.org` is blocked.

On Linux, use `dist/url-filter-linux.tar.gz`. Its extension has not been tested in Chrome on
Linux.

## Documents

| Document | Content |
|---|---|
| [docs/design.md](docs/design.md) | How it works: interfaces, states, errors. Start here |
| [docs/decisions.md](docs/decisions.md) | The options considered, and why each was chosen |
| [docs/verification.md](docs/verification.md) | What is tested, and how |
| [docs/limitations.md](docs/limitations.md) | What it does not do |
| [extension/README.md](extension/README.md), [server/README.md](server/README.md) | Working on each component |

## Assumptions

* Project is written by a Senior Software Engineer with 15 years of experience.
* The experience is mostly in the field of Real-Time Embedded, 
and focuses on C++ and python.
* The experience is pre-AI era, and lacks the experimentation with modern AI 
tools to implement features.

## Homework Purpose

* Learn and experiment with using modern AI tools for Software Development.
* Prove ability to perform end-to-end shipping of features, with the 
target destination is mostly end-users (running on users' computers).
* Show the initial learning curve for both AI tools 
and new type of applications.
* Include all the development cycles, including Design, Implementation, and Verification.


## Project Requirements

* Write an application that connects to an organization and 
performs URL Filtering for the end-user.
* The end-user will install a Chrome Extension that will block all traffic 
until the user logs in, and then apply the user's policy.
* The extension will communicate with a web server and authenticate using a Username and Password.
* Upon authentication, the extension will receive a policy for this specific user.
* The policy describes either the domains permitted to the user or the domains 
blocked for the user.
* The extension will verify every domain access against a 
locally running application.
* The application will receive in every request the Policy and a Domain, and 
the response will be either BLOCKED or ALLOWED.
* The project will also include a mock of the Web Server that 
handles authentication.
* Extension will likely need elevated permissions to 
communicate with application.

## Current assumptions

* The policy is in the domain level, no need for consideration beyond it.
* A policy entry is a domain with an optional regex for its subdomains 
(the interviewer confirmed domain level and regex for subdomains).
* The web server doesn't maintain sessions. Login returns a signed token (JWT), 
which the extension uses to fetch the user's policy.
* The web server isn't the focus of the task, and just needs to be good 
enough for mock and verification purposes.
* The application will be written in C++, the extension in TypeScript and 
the Web Server in python.


## Steps

* Create an initial Claude Code environment on top of a local folder.
* Create a full design of the entire project. Focus on the defined APIs.
* Write verification plan for the application.
    1. Create a set of policies and domains to check against
    2. Find edge-state cases to test (for example no login, or login failed)
* Implement and verify the application
* Implement the Web Server
* Implement and verify the Chrome Extension

