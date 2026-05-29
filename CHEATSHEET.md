# Chrome DevTools to Playwright -- 1-Page Cheatsheet

## Concept mapping

| Chrome DevTools concept | Playwright equivalent |
|---|---|
| Elements panel -- inspect selector | page.locator(css) |
| Console document.querySelector | page.locator() / page.query_selector() |
| Network panel -- XHR intercept | page.on('response', handler) |
| Screenshot button | page.screenshot(path='out.png') |
| Device emulation | browser.new_context(is_mobile=True) |
| Responsive mode | browser.new_context(viewport={...}) |

---

## Core patterns

### 1. Launch and navigate

```python
from playwright.async_api import async_playwright

async with async_playwright() as pw:
    browser = await pw.chromium.launch(headless=True)
    page    = await browser.new_page()
    await   page.goto('https://example.com', wait_until='domcontentloaded')
```

### 2. Locators

```python
# CSS selector
await page.locator('article.product_pod').count()

# XPath
await page.locator('xpath=//h3/a').all_inner_texts()

# Text match
await page.get_by_text('Add to basket').click()

# Fill form
await page.locator('input[name=q]').fill('python books')
```

### 3. Wait strategies

```python
await page.wait_for_selector('.results', timeout=10_000)

async with page.expect_navigation():
    await page.click('a.next')

await page.goto(url, wait_until='networkidle')
```

### 4. Extract data

```python
titles = await page.locator('h3 > a').all_inner_texts()
href   = await page.locator('h3 > a').first.get_attribute('href')
text   = await page.inner_text('body')            # cheap LLM input
html   = await page.locator('section').inner_html()  # structured
```

### 5. Intercept network responses

```python
async def handle_response(response):
    if 'api/products' in response.url:
        data = await response.json()
        print(data)

page.on('response', handle_response)
await page.goto('https://example.com')

# Block images/fonts to speed scraping
await page.route('**/*.{png,jpg,woff2}', lambda r: r.abort())
```

### 6. Pagination

```python
while True:
    # scrape current page ...
    next_btn = page.locator('li.next > a')
    if await next_btn.count() == 0:
        break
    await next_btn.click()
    await page.wait_for_load_state('domcontentloaded')
```

### 7. Stealth mode

```python
# pip install playwright-stealth
from playwright_stealth import stealth_async
page = await context.new_page()
await stealth_async(page)   # hides headless signals
```

### 8. Custom context

```python
context = await browser.new_context(
    user_agent='Mozilla/5.0 ...',
    extra_http_headers={'Accept-Language': 'en-US'},
    viewport={'width': 1280, 'height': 900},
)
```

---

## Selector tip (DevTools shortcut)

1. Open DevTools > Elements, right-click node > Copy > Copy selector
2. Paste into page.locator('...')
3. Verify: await page.locator('<paste>').count() should return > 0

## Debug headful

```python
browser = await pw.chromium.launch(headless=False, slow_mo=500)
```

*This project scrapes books.toscrape.com -- a legal practice site.*
