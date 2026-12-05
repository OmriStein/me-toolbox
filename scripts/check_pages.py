"""Open the GitHub Pages site in headless Chromium, click every calculator and print what happens.

Run by .github/workflows/check-pages.yml (GitHub's runners can reach the Pyodide CDN).
python scripts/check_pages.py [url]
"""
import sys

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
        page.goto(URL)
        try:
            page.wait_for_selector('#tree button', timeout=120_000)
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
        browser.close()
    print(f'{failures} calculators failed', flush=True)
    sys.exit(1 if failures else 0)


if __name__ == '__main__':
    main()
