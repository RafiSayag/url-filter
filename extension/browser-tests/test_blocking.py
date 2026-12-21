"""Blocking, the checking page and automatic reloads, in a real Chrome."""
import time

import pytest
from chrome import wait_for
from popup import Popup

LONG = ".".join(["long" + "a" * 59, "b" * 63, "c" * 63, "d" * 5, "test"])


def domains(*names):
    return [{"domain": name} for name in names]


@pytest.fixture
def log_in(popup, server):
    """Logs in with the given policy."""
    def log_in(**lists):
        server.set_policy(**lists)
        popup.login("student", "student-demo")
        popup.expect("account")
        return popup
    return log_in


@pytest.fixture
def popup_of_tab(chrome, extension_id):
    """The popup as the user sees it on the page that was opened last."""
    return lambda: Popup(chrome, extension_id, background=True)


def open_allowed(chrome, url):
    page = chrome.open(url)
    page.wait_for_title("page")
    return page


# Pages

def test_everything_is_blocked_before_login(chrome, popup, server, site):
    server.set_policy(allow=domains("a.test"))
    page = chrome.open(site.url("a.test"))
    page.wait_for_title("Blocked: log in first")
    assert page.eval("document.getElementById('host').textContent") == "a.test"
    popup.login("student", "wrong")
    popup.expect("login", "Login failed: wrong username or password.")
    page.wait_for_title("Blocked: log in first")
    assert site.server.seen == []
    popup.login("student", "student-demo")
    page.wait_for_title("page")  # continues by itself


def test_page_from_before_the_extension(chrome, server, installation, site):
    """When Chrome starts, it can open the first page before it has loaded the extension."""
    server.set_policy(allow=domains("a.test"))
    pages = [open_allowed(chrome, site.url(host)) for host in ("a.test", "b.test")]
    popup = Popup(chrome, chrome.load_extension(installation.target / "extension"))
    for page in pages:
        page.wait_for_title("Blocked: log in first")
    popup.login("student", "student-demo")
    pages[0].wait_for_title("page")
    pages[1].wait_for_title("Blocked by policy")


def test_blocked_page(chrome, log_in, site):
    log_in(allow=domains("a.test"))
    page = chrome.open(site.url("b.test"))
    page.wait_for_title("Blocked by policy")
    assert page.eval("document.getElementById('host').textContent") == "b.test"
    assert site.server.seen == []


def test_deny_list(chrome, log_in, site):
    log_in(deny=domains("b.test"))
    open_allowed(chrome, site.url("a.test"))
    chrome.open(site.url("www.b.test")).wait_for_title("Blocked by policy")


def test_address_is_kept(chrome, log_in, site):
    log_in(allow=domains("a.test"))
    address = site.url("a.test", "/page?x=a%20b&y=http://c.test/?z=1&q=%23#part-2")
    assert open_allowed(chrome, address).eval("location.href") == address


def test_back_goes_to_the_previous_page(chrome, log_in, site):
    log_in(allow=domains("a.test", "b.test"))
    page = open_allowed(chrome, site.url("a.test"))
    page.go(site.url("b.test"))
    page.wait_until("location.hostname === 'b.test'")
    page.eval("history.back()")
    page.wait_until("location.hostname === 'a.test'")


@pytest.mark.parametrize("path", ["/redirect?to=b.test", "/page?go=b.test"])
def test_redirect_to_a_new_domain(chrome, log_in, site, path):
    log_in(allow=domains("a.test", "b.test"))
    page = chrome.open(site.url("a.test", path))
    page.wait_until("location.hostname === 'b.test' && document.title === 'page'")


def test_redirect_to_a_blocked_domain(chrome, log_in, site):
    log_in(allow=domains("a.test"))
    chrome.open(site.url("a.test", "/redirect?to=b.test")).wait_for_title("Blocked by policy")
    assert site.count("b.test") == 0


def test_web_server_is_not_open_to_pages(chrome, log_in, site):
    log_in(allow=domains("a.test"))
    chrome.open("http://localhost:8080/policy").wait_for_title("Blocked by policy")
    page = open_allowed(chrome, site.url("a.test"))
    assert page.eval("fetch('http://localhost:8080/policy', {mode: 'no-cors'}).then(() => 'open', () => 'blocked')") == "blocked"


# Credentials in an address must not be mistaken for its host

def test_approved_name_as_credentials(chrome, log_in, site):
    log_in(allow=domains("a.test"))
    open_allowed(chrome, site.url("a.test"))
    for credentials in ["a.test", f"a.test:{site.port}", "a.test:80"]:
        page = chrome.open(f"http://{credentials}@b.test:{site.port}/page")
        page.wait_for_title("Blocked by policy")
        assert page.eval("document.getElementById('host').textContent") == "b.test"
    assert site.count("b.test") == 0


def test_credentials_for_an_allowed_domain(chrome, log_in, site):
    log_in(allow=domains("a.test"))
    page = open_allowed(chrome, f"http://user:secret@a.test:{site.port}/page")
    assert page.eval("location.hostname") == "a.test"


# Content of pages

def test_allowed_content_appears_after_one_reload(chrome, log_in, site):
    log_in(allow=domains("a.test", "img1.test", "img2.test", "data.test", "frame.test", "ws.test"))
    page = chrome.open(site.url("a.test", "/page?img=img1.test&img=img2.test&fetch=data.test&frame=frame.test&ws=ws.test"))
    page.wait_until("ok.length === 3 && failed.length === 0")
    wait_for(lambda: site.count("frame.test", "/frame") and site.count("ws.test", "/socket"), "the frame and the web socket")
    time.sleep(1.5)
    assert site.count("a.test") == 2


def test_blocked_content_is_listed(chrome, log_in, popup_of_tab, site):
    log_in(allow=domains("a.test", "img.test"))
    page = chrome.open(site.url("a.test", "/page?img=img.test&img=ads.test&frame=frame.test"))
    page.wait_until("ok.includes('img.test') && failed.includes('ads.test')")
    popup = popup_of_tab()
    wait_for(lambda: sorted(popup.blocked()) == ["ads.test", "frame.test"], "the list")
    assert not popup.offers_reload()
    assert site.count("ads.test", "/image.svg") == site.count("frame.test", "/frame") == 0


def test_subdomain_of_an_approved_domain_stays_blocked(chrome, log_in, site):
    log_in(allow=[{"domain": "a.test", "subdomains": ""}])
    page = open_allowed(chrome, site.url("a.test", "/page?img=ads.a.test"))
    page.wait_until("failed.includes('ads.a.test')")
    chrome.open(site.url("ads.a.test")).wait_for_title("Blocked by policy")


def test_separate_api_domain(chrome, log_in, popup_of_tab, server, site):
    log_in(allow=[{"domain": "shop.test", "subdomains": "www"}])
    page = open_allowed(chrome, site.url("www.shop.test", "/page?fetch=api.shop.test"))
    page.wait_until("failed.includes('api.shop.test')")
    time.sleep(2)
    assert page.eval("[document.title, failed]") == ["page", ["api.shop.test"]]
    assert site.count("www.shop.test") == 1, "must not reload"
    popup = popup_of_tab()
    assert popup.blocked() == ["api.shop.test"]

    server.set_policy(allow=[{"domain": "shop.test", "subdomains": "www|api"}])
    popup.click("refresh")
    popup.expect("account", "Policy updated.")
    page.eval("void location.reload()")
    page.wait_until("ok.includes('api.shop.test')")
    wait_for(lambda: popup.blocked() == [], "an empty list")


def test_long_name(chrome, log_in, popup_of_tab, site):
    assert len(LONG) >= 200
    log_in(allow=domains("a.test"))
    page = chrome.open(site.url(LONG))
    page.wait_for_title("Blocked by policy")
    fits = "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
    assert page.eval(fits)
    page = open_allowed(chrome, site.url("a.test", f"/page?img={LONG}"))
    popup = popup_of_tab()
    wait_for(lambda: popup.blocked() == [LONG], "the list")
    assert popup.page.eval("document.body.scrollWidth <= document.body.clientWidth")


def test_long_name_allowed(chrome, log_in, site):
    log_in(allow=domains(LONG))
    open_allowed(chrome, site.url(LONG))


def test_endless_new_domains(chrome, log_in, popup_of_tab, site):
    log_in(allow=domains("a.test", "loop.test"))
    page = open_allowed(chrome, site.url("a.test", "/page?loop=loop.test"))
    popup = popup_of_tab()
    wait_for(popup.offers_reload, "the Reload button", 30)
    time.sleep(2)
    # At most three reloads. Fewer on a very busy computer, where an answer can come more than
    # 3 seconds after loading. The unit tests check the exact number.
    loads = site.count("a.test")
    assert loads <= 4
    badge = f"chrome.tabs.query({{active: true}}).then(([tab]) => chrome.action.getBadgeText({{tabId: tab.id}}))"
    assert popup.page.eval(badge) == "\u21bb"
    popup.click("reload")
    wait_for(lambda: site.count("a.test") > loads, "the reload")
    assert page.value("location.hostname") in ("a.test", None)


def test_content_that_comes_late(chrome, log_in, popup_of_tab, site):
    log_in(allow=domains("a.test", "late.test"))
    page = open_allowed(chrome, site.url("a.test", "/page?late=late.test"))
    page.wait_until("failed.includes('late.test')")
    popup = popup_of_tab()
    wait_for(popup.offers_reload, "the Reload button")
    assert site.count("a.test") == 1


def test_form_result_is_not_sent_again(chrome, log_in, popup_of_tab, site):
    log_in(allow=domains("a.test", "form-img.test"))
    page = open_allowed(chrome, site.url("a.test"))
    page.eval("document.querySelector('form').submit()")
    page.wait_until("failed.includes('form-img.test')")
    popup = popup_of_tab()
    wait_for(popup.offers_reload, "the Reload button")
    time.sleep(1)
    assert site.count("a.test", method="POST") == 1


# The end of a login

def test_logout_blocks_every_tab(chrome, log_in, site):
    popup = log_in(allow=domains("a.test", "b.test"))
    first, second = open_allowed(chrome, site.url("a.test")), open_allowed(chrome, site.url("b.test"))
    popup.click("logout")
    popup.expect("login")
    count = len(site.server.seen)
    for page in first, second:
        assert page.eval("fetch('/data').then(() => 'open', () => 'blocked')") == "blocked"
        page.eval("void location.reload()")
        page.wait_for_title("Blocked: log in first")
    assert len(site.server.seen) == count


def test_expiry_blocks(chrome, popup, server, site):
    server.set_policy(allow=domains("a.test"))
    server.stop()
    server.start(token_seconds=5)
    popup.login("student", "student-demo")
    popup.expect("account")
    page = open_allowed(chrome, site.url("a.test"))
    popup.expect("login", "Your login has expired. Please log in again.")
    page.go(site.url("a.test", "/page?again"))
    page.wait_for_title("Blocked: log in first")


def test_back_after_logout_does_not_show_the_page(chrome, log_in, site):
    popup = log_in(allow=domains("a.test"))
    page = open_allowed(chrome, site.url("a.test"))
    page.go("about:blank")
    page.wait_until("location.href === 'about:blank'")
    popup.click("logout")
    popup.expect("login")
    page.eval("history.back()")
    page.wait_for_title("Blocked: log in first")


def test_service_worker_does_not_get_around_the_filter(chrome, log_in, site):
    popup = log_in(allow=domains("worker.test"))
    page = chrome.open(site.url("worker.test", "/worker"))
    page.wait_until("window.ready")
    page.go(site.url("worker.test", "/anything"))
    page.wait_for_title("from the worker")
    popup.click("logout")
    popup.expect("login")
    page.go(site.url("worker.test", "/else"))
    page.wait_for_title("Blocked: log in first")


def test_new_policy_applies_to_approved_domains(chrome, log_in, server, site):
    popup = log_in(allow=domains("a.test"))
    page = open_allowed(chrome, site.url("a.test"))
    server.set_policy(allow=domains("b.test"))
    popup.click("refresh")
    popup.expect("account", "Policy updated.")
    page.eval("void location.reload()")
    page.wait_for_title("Blocked by policy")


def test_blocked_page_opens_after_a_refresh_allows_it(chrome, log_in, server, site):
    popup = log_in(allow=domains("a.test"))
    page = chrome.open(site.url("b.test"))
    page.wait_for_title("Blocked by policy")
    server.set_policy(allow=domains("a.test", "b.test"))
    popup.click("refresh")
    popup.expect("account", "Policy updated.")
    page.wait_until("location.hostname === 'b.test' && document.title === 'page'", "the page to open by itself")


# Faults

def test_invalid_policy_blocks_pages(chrome, log_in, popup, server, site):
    server.set_policy(allow=[{"domain": "a.test", "subdomains": "("}])
    popup.login("student", "student-demo")
    wait_for(lambda: popup.text("problem").startswith("Policy error"), "the policy error")
    page = chrome.open(site.url("a.test"))
    page.wait_for_title("Blocked: policy error")
    assert "regex" in page.eval("document.getElementById('detail').textContent")


def test_application_not_available(chrome, log_in, installation, site):
    log_in(allow=domains("a.test", "b.test"))
    open_allowed(chrome, site.url("a.test"))
    registered = installation.registered()
    installation.register([None] * len(registered))
    try:
        installation.kill()
        page = chrome.open(site.url("b.test"))
        page.wait_for_title("Blocked: application not running")
        open_allowed(chrome, site.url("a.test"))  # approved before, in another tab
    finally:
        installation.register(registered)
    page.wait_for_title("page")  # continues by itself


# Restarts

def test_restart_of_the_background_leaves_open_pages(chrome, extension_id, log_in, site):
    popup = log_in(allow=domains("a.test"))
    page = open_allowed(chrome, site.url("a.test"))
    popup.click("logout")
    popup.expect("login")
    chrome.restart_background(extension_id)
    popup.page.eval("chrome.runtime.sendMessage({type: 'status'})")
    time.sleep(1)
    assert page.eval("document.title") == "page"


def test_restart_of_the_background_keeps_approvals(chrome, extension_id, log_in, site):
    log_in(allow=domains("a.test", "b.test"))
    page = open_allowed(chrome, site.url("a.test"))
    chrome.restart_background(extension_id)
    page.eval("void location.reload()")
    page.wait_for_title("page")
    open_allowed(chrome, site.url("b.test"))
