"""The browser for the tests that open a page, with pytest-playwright.

It is the same one as in the tests of web/pages. Before the first run:
    uv run --locked playwright install chromium
"""

import os

import pytest


@pytest.fixture(scope="session")
def needs():
    """Skip a test that misses something here, but fail in GitHub Actions.

    There CI is set, and nobody would see that nothing was tested.
    """

    def miss(what):
        (pytest.fail if os.getenv("CI") else pytest.skip)(f"Requires {what}")

    return miss


@pytest.fixture(scope="session")
def browser_type_launch_args(browser_type_launch_args):
    named = os.getenv("PLAYWRIGHT_MCP_EXECUTABLE_PATH")
    return browser_type_launch_args | ({"executable_path": named} if named else {})


@pytest.fixture(scope="session")
def browser(launch_browser, needs):
    from playwright.sync_api import Error

    try:
        browser = launch_browser()
    except Error as error:
        if "playwright install" not in str(error):
            raise
        needs("uv run --locked playwright install chromium")
    yield browser
    browser.close()
