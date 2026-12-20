"""Login and policy, in a real Chrome with the real web server."""
import json
import time

from chrome import Page, wait_for
from popup import Popup

EXTENSION_ID = "dnnlnagmhdjbhcloacbiabhlgnnleppd"  # fixed by the key in the manifest


def stored(popup):
    return popup.page.eval("chrome.storage.session.get().then((x) => x.session)")


def test_extension_id_is_fixed(extension_id):
    assert extension_id == EXTENSION_ID


def test_popup_shows_the_version(popup):
    assert popup.text("version") == "Version " + popup.page.eval("chrome.runtime.getManifest().version")


def test_login_and_logout(logged_in):
    assert logged_in.text("user") == "student"
    session = stored(logged_in)
    assert session["policy"]["allow"][0] == {"domain": "example.com"}
    assert "student-demo" not in json.dumps(session)
    assert logged_in.page.eval("document.getElementById('password').value") == ""
    logged_in.click("logout")
    logged_in.expect("login", "")
    assert stored(logged_in) == {"state": "LOGGED_OUT"}


def test_wrong_password(popup):
    popup.login("student", "wrong")
    popup.expect("login", "Login failed: wrong username or password.")
    assert popup.page.eval("document.getElementById('message').className") == "error"


def test_empty_fields_are_not_sent(popup):
    popup.login("student", "")
    time.sleep(1)
    popup.expect("login", "")


def test_server_not_running(popup, server):
    server.stop()
    popup.login("student", "student-demo")
    popup.expect("login", "Can't reach the login server. Is it running?")
    server.start()
    popup.login("student", "student-demo")
    popup.expect("account", "")


def test_refresh(logged_in, server):
    logged_in.click("refresh")
    logged_in.expect("account", "Policy is up to date.")

    server.change_users(lambda data: data["users"]["student"].update(role="admin"))
    logged_in.click("refresh")
    logged_in.expect("account", "Policy updated.")
    assert stored(logged_in)["policy"] == {"version": 1, "deny": []}

    server.stop()
    logged_in.click("refresh")
    logged_in.expect("account", "Couldn't refresh. The current policy stays in use.")


def test_user_removed(logged_in, server):
    server.change_users(lambda data: data["users"].pop("student"))
    logged_in.click("refresh")
    logged_in.expect("login", "The server ended your login. Please log in again.")


def test_expiry(chrome, extension_id, popup, server):
    server.stop()
    server.start(token_seconds=3)
    popup.login("student", "student-demo")
    popup.expect("account", "")
    time.sleep(3)
    Popup(chrome, extension_id).expect("login", "Your login has expired. Please log in again.")


def test_login_survives_a_restart_of_the_background(chrome, extension_id, logged_in):
    chrome.restart_background(extension_id)
    popup = Popup(chrome, extension_id)
    popup.expect("account", "")
    assert popup.text("user") == "student"


def test_unexpected_failure_is_shown(chrome, extension_id, popup):
    background = Page(chrome, chrome.background(extension_id))
    background.eval("chrome.storage.session.set = () => Promise.reject(new Error('no space')); true")
    popup.login("student", "student-demo")
    popup.expect("login", "Something went wrong: Error: no space")
