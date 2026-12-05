"""Open the GitHub Pages site in headless Chromium, click every calculator and print what happens.

Run by .github/workflows/check-pages.yml (GitHub's runners can reach the Pyodide CDN).
python scripts/check_pages.py [url]
"""
import sys
import time

from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else 'https://omristein.github.io/me-toolbox/'


def main():
    failures = 0
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.on('console', lambda m: print(f'console.{m.type}: {m.text}', flush=True))
        page.on('pageerror', lambda e: print(f'pageerror: {e}', flush=True))
        page.on('requestfailed', lambda r: print(f'request failed: {r.url} {r.failure}', flush=True))
        start = time.time()
        page.goto(URL)
        try:
            page.wait_for_selector('#tree button', timeout=120_000)
            print(f'forms shown after {time.time() - start:.1f} s', flush=True)
            page.wait_for_selector('#results td.v', timeout=120_000)
            print(f'first result after {time.time() - start:.1f} s', flush=True)
        except Exception:  # show what the page says instead of a bare timeout
            print('title:', page.locator('#title').inner_text(), flush=True)
            print('error box:', page.locator('#error').inner_text(), flush=True)
            raise
        titles = page.locator('#tree button').all_inner_texts()
        for title in titles:
            page.click(f'#tree button:text-is("{title}")')
            page.wait_for_timeout(3000)  # let the calculation finish
            error = page.locator('#error').inner_text().strip()
            rows = page.locator('#results tr').count()
            drawn = page.locator('#diagram svg').count()
            status = 'ERROR' if error or not rows or not drawn else 'ok'
            failures += status == 'ERROR'
            print(f'{status:5} {rows:3} rows  diagram={bool(drawn)}  {title}  {error}', flush=True)
        failures += check_interaction(page)
        browser.close()
    print(f'{failures} calculators failed', flush=True)
    sys.exit(1 if failures else 0)


def check_interaction(page):
    """Drag a diagram handle, then solve for a target; returns the number of failures."""
    page.click('#tree button:text-is("Compression spring")')
    page.wait_for_timeout(3000)
    before = page.input_value('[name=max_force]')
    page.locator('#diagram .handle .knob').scroll_into_view_if_needed()
    box = page.locator('#diagram .handle .knob').bounding_box()
    page.mouse.move(box['x'] + 8, box['y'] + 8)
    page.mouse.down()
    page.mouse.move(box['x'] + 8, box['y'] + 40, steps=5)
    page.mouse.up()
    after = page.input_value('[name=max_force]')
    page.click('details.own summary')  # the solver controls are folded under the advice
    page.select_option('#s-result', 'Static safety factor')
    page.fill('#s-target', '1.2')
    page.select_option('#s-input', 'wire_diameter')
    page.click('#s-go')
    page.wait_for_function("!/Solving/.test(document.getElementById('s-out').textContent)", timeout=120_000)
    solved = page.locator('#s-out').inner_text().split('\n')[0]
    print(f'drag max_force {before} -> {after}; solve: {solved}', flush=True)
    return (before == after) + (not solved.startswith('✔'))


if __name__ == '__main__':
    main()
