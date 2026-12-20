"""The connection to the installed application, in a real Chrome."""
import pytest
from chrome import wait_for
from popup import Popup

NOT_RUNNING = "Filtering application not running. New sites are blocked."
ALLOWED, BLOCKED = {"verdict": "ALLOWED"}, {"verdict": "BLOCKED"}


def test_verdicts(logged_in):
    assert logged_in.check("https://wikipedia.org/wiki/Main_Page?a=b") == ALLOWED
    assert logged_in.check("http://en.wikipedia.org/") == ALLOWED
    assert logged_in.check("https://example.org/") == BLOCKED
    assert logged_in.check("https://wikipedia.org.example.org/") == BLOCKED


def test_many_checks_at_once(logged_in):
    verdicts = logged_in.page.eval("""Promise.all(Array.from({length: 200}, (_, i) =>
        chrome.runtime.sendMessage({type: 'check', url: `https://s${i}.${i % 2 ? 'example.com' : 'example.org'}/`})))""")
    assert verdicts == [BLOCKED, ALLOWED] * 100


def test_not_logged_in(popup, installation):
    assert popup.check("https://wikipedia.org/") == {"cause": "NOT_LOGGED_IN"}
    assert installation.processes() == []


def test_one_process_from_login_to_logout(logged_in, installation):
    logged_in.check("https://wikipedia.org/")
    assert len(installation.processes()) == 1
    logged_in.click("logout")
    logged_in.expect("login")
    wait_for(lambda: installation.processes() == [], "the application to exit")
    assert logged_in.check("https://wikipedia.org/") == {"cause": "NOT_LOGGED_IN"}


def test_new_policy_is_used(logged_in, server):
    assert logged_in.check("https://example.org/") == BLOCKED
    server.change_users(lambda data: data["users"]["student"].update(role="admin"))
    logged_in.click("refresh")
    logged_in.expect("account", "Policy updated.")
    assert logged_in.check("https://example.org/") == ALLOWED


def test_invalid_policy(popup, server):
    popup.login("broken", "broken-demo")
    wait_for(lambda: popup.text("problem").startswith("Policy error, everything is blocked: "), "the policy error")
    assert popup.view() == "account"
    assert popup.check("https://example.com/")["cause"] == "POLICY_ERROR"

    server.change_users(lambda data: data["users"].update(broken={**data["users"]["student"],
                                                                  "password_hash": data["users"]["broken"]["password_hash"]}))
    popup.click("refresh")
    popup.expect("account", "Policy updated.")
    assert popup.check("https://example.com/") == ALLOWED


def test_application_crashes(logged_in, installation):
    assert logged_in.check("https://example.com/") == ALLOWED
    installation.kill()
    logged_in.expect("account", problem=NOT_RUNNING)
    logged_in.expect("account")  # started again without the user
    assert logged_in.check("https://example.com/") == ALLOWED


def test_application_not_installed(popup, installation):
    registered = installation.registered()
    installation.register(None)
    try:
        popup.login("student", "student-demo")
        popup.expect("account", problem=NOT_RUNNING)
        assert popup.check("https://example.com/") == {"cause": "APPLICATION_NOT_RUNNING"}
    finally:
        installation.register(registered)
    popup.expect("account")
    assert popup.check("https://example.com/") == ALLOWED


def test_restart_of_the_background(chrome, extension_id, logged_in, installation):
    logged_in.check("https://example.com/")
    chrome.call("Target.closeTarget", {"targetId": chrome.background(extension_id)})
    wait_for(lambda: chrome.background(extension_id) is None, "the background to stop")
    assert Popup(chrome, extension_id).check("https://example.com/") == ALLOWED
    wait_for(lambda: len(installation.processes()) == 1, "only the new application to be left")


@pytest.mark.parametrize("url", ["http://[::1]/", "no address"])
def test_addresses_that_cannot_be_checked(logged_in, url):
    answer = logged_in.check(url)
    assert answer["cause"] == "CHECK_FAILED" and answer["message"]
    logged_in.expect("account")


def test_install_again_and_uninstall(installation):
    installation.run_script()
    assert installation.executable.exists()
    registered = installation.registered()
    installation.run_script("-Uninstall")
    try:
        assert installation.registered() is None
        assert list((installation.home / "url-filter").iterdir()) == []
    finally:
        installation.run_script()
    assert installation.registered() == registered
