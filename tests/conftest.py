import pytest
from native_client import NativeClient

notes = []


def pytest_addoption(parser):
    parser.addoption("--app", action="append", default=[], metavar="PATH",
                     help="application executable to test; can be given several times")
    parser.addoption("--server-package", metavar="FOLDER",
                     help="the demo server's folder from the container build, to test its start script")


def pytest_generate_tests(metafunc):
    if "app_path" in metafunc.fixturenames:
        paths = metafunc.config.getoption("--app")
        missing = pytest.param(None, marks=pytest.mark.skip(reason="no --app given"))
        metafunc.parametrize("app_path", paths or [missing], scope="session")


@pytest.fixture
def app(app_path):
    """A freshly started application."""
    client = NativeClient(app_path)
    yield client
    client.kill()


@pytest.fixture
def note():
    """Adds a line to the summary at the end of the test run."""
    return notes.append


def pytest_terminal_summary(terminalreporter):
    for line in notes:
        terminalreporter.write_line(line)
