"""Run with Stage 2 URL and optional Chromium executable path."""
import sys
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


url, *browser_path = sys.argv[1:]
sys.argv[1:] = [url, "", ""]
from check import RESET, advisory, base, call, release


call("/_test/reset", 204, None, RESET)
release("heron", "1")
release("wren", "1.0.0")
for index in range(54):
    advisory("heron" if index % 2 else "wren", None, None, f"A{index:02}")
base.scan("Z", 0, [dict(ecosystem="heron", package="lib", version="1.0"),
                   dict(ecosystem="wren", package="lib", version="1.0.0+scan")])
call("/advisories/A00/exploited", 200, "feed", {"day":8})
origin = urlsplit(url).netloc
with sync_playwright() as playwright:
    options = {"executable_path": browser_path[0]} if browser_path else {}
    browser = playwright.chromium.launch(**options)
    page = browser.new_page()
    external = []
    page.on("request", lambda request: external.append(request.url)
            if urlsplit(request.url).netloc not in ("", origin) else None)
    response = page.goto(url + "/dashboard")
    assert response.status == 200
    token = page.get_by_test_id("dashboard-token")
    open_dashboard = page.get_by_test_id("dashboard-open")
    error = page.get_by_test_id("dashboard-error")
    summary = page.get_by_test_id("summary-day")
    rows = page.get_by_test_id("exposures").locator(":scope > *")
    fleet = page.locator('[data-testid^="summary-"]:visible, [data-testid^="exposure-"]:visible')
    expect(fleet).to_have_count(0)
    token.fill("team")
    open_dashboard.click()
    expect(error).to_be_visible()
    assert error.inner_text().strip()
    expect(fleet).to_have_count(0)
    token.fill("ops")
    open_dashboard.click()
    expect(summary).to_have_text("8")
    expect(error).to_be_hidden()

    def show_summary():
        for field, value in call("/summary").items():
            expect(page.get_by_test_id("summary-" + field.replace("_", "-"))).to_have_text(str(value))

    def show_rows(ecosystem=""):
        query = "&ecosystem=" + ecosystem if ecosystem else ""
        exposures = call("/exposures?limit=50" + query)["exposures"]
        expect(rows).to_have_count(len(exposures))
        for index, item in enumerate(exposures):
            prefix = f'exposure-{item["deployment_id"]}/{item["advisory_id"]}'
            expect(rows.nth(index)).to_have_attribute("data-testid", prefix)
            fields = {
                "package": item["ecosystem"] + " " + item["package"],
                "version": item["version"],
                "due": str(item["fix_by"]),
                "state": "exploited" if item["exploited"] else "overdue" if item["overdue"] else "open",
            }
            for label, value in fields.items():
                expect(page.get_by_test_id(prefix + "-" + label)).to_have_text(value)

    show_summary()
    show_rows()
    select = page.get_by_test_id("exposures-ecosystem")
    assert sorted(select.locator("option").evaluate_all("(options) => options.map(o => o.value)")) == [
        "", "crane", "heron", "plain", "wren"]
    select.select_option("heron")
    show_rows("heron")
    call("/plans", 201, body={"day":9, "slots":0})
    page.get_by_test_id("dashboard-refresh").click()
    expect(summary).to_have_text("9")
    expect(select).to_have_value("heron")
    expect(token).to_have_value("ops")
    show_summary()
    show_rows("heron")
    token.fill("unknown")
    open_dashboard.click()
    expect(error).to_be_visible()
    expect(fleet).to_have_count(0)
    assert not external, external
    browser.close()
