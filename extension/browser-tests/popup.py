import json

from chrome import wait_for


class Popup:
    """The extension's popup, opened in a tab."""

    def __init__(self, chrome, extension_id, background=False):
        self.page = chrome.open(f"chrome-extension://{extension_id}/popup.html", background)
        wait_for(lambda: self.view() != "none", "the popup to show the status")

    def view(self):
        return self.page.eval("""(() => {
            const shown = (id) => !document.getElementById(id).hidden;
            return shown('login') ? 'login' : shown('account') ? 'account' : 'none';
        })()""")

    def text(self, id):
        return self.page.eval(f"document.getElementById('{id}').textContent")

    def login(self, username, password):
        self.page.eval(f"""(() => {{
            document.getElementById('username').value = {json.dumps(username)};
            document.getElementById('password').value = {json.dumps(password)};
            document.getElementById('login').requestSubmit();
        }})()""")

    def blocked(self):
        """The domains listed as blocked on the page in the active tab."""
        return self.page.eval("""document.getElementById('blocked-section').hidden ? []
            : [...document.querySelectorAll('#blocked li')].map((item) => item.textContent)""")

    def offers_reload(self):
        return self.page.eval("!document.getElementById('reload-section').hidden")

    def click(self, id):
        self.page.eval(f"document.getElementById('{id}').click()")

    def expect(self, view, message="", problem=""):
        def actual():
            return self.view(), self.text("message"), self.text("problem")
        try:
            wait_for(lambda: actual() == (view, message, problem), message or problem or view)
        except TimeoutError:
            assert actual() == (view, message, problem)

    def check(self, url):
        """Asks the background the way the checking page does."""
        return self.page.eval(f"chrome.runtime.sendMessage({{type: 'check', url: {json.dumps(url)}}})")
