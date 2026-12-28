"""Run with python scripts/test_inspections.py and Playwright."""
from pathlib import Path
from shutil import which
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=which('chromium'))
    for width in (320, 1280):
        page = browser.new_page(viewport={'width': width, 'height': 850}, service_workers='block')
        errors = []
        page.on('pageerror', lambda error: errors.append(error))
        page.set_default_timeout(2500)
        page.clock.set_fixed_time('2027-01-20T12:00:00')
        root = Path(__file__).resolve().parents[1]
        page.route("**/*", lambda r: r.fulfill(path=root/"index.html") if r.request.url=="http://localhost/" else r.abort())
        page.goto("http://localhost/")
        def tab(name):
            page.locator(f'[data-act=tab][data-v="{name}"]:visible').first.click()
        tab('inspections')
        assert page.locator('.audit-table tbody tr').count() == 34
        year = page.locator('.audit-year')
        cells = year.locator('[data-act=audit-cell]')
        total = cells.count()
        for mode in ('건물별','점검별','월별','기본'):
            page.locator(f'[data-act=audit-view][data-id="{mode}"]').click()
            assert page.locator('[data-occurrence]').count() == 34
            number = 0
            for value in page.locator('.audit-table tbody tr').evaluate_all("rs=>rs.map(r=>r.querySelector('.audit-num')?.textContent || '')"):
                if not value:
                    number = 0
                else:
                    number += 1
                    assert int(value) == number
            assert bool(page.locator('.audit-group').count()) == (mode != '기본')
        year.evaluate("e=>e.scrollIntoView()")
        assert year.evaluate("e=>e.clientWidth === e.scrollWidth")
        cells.first.click()
        assert cells.count() == total and year.locator('[aria-pressed=true]').count() == 1
        assert page.locator('[data-occurrence]').count() == 2
        year.locator('[data-act=audit-month]').first.click()
        assert page.locator('[data-occurrence]').count() == 3
        assert year.locator('[aria-pressed=true]').count() == 1
        year.locator('[data-act=audit-month]').first.click()
        assert page.locator('.audit-views button').count() == 4
        year.evaluate("e=>e.scrollIntoView()")
        page.locator('.audit-scroll').evaluate("e=>e.scrollIntoView()")
        assert 0 <= year.bounding_box()['y'] <= 30
        page.locator('.site-progress button').first.click()
        assert page.locator('.audit-table tbody tr').count() < 34
        page.locator('[data-act=audit-edit]').first.click()
        page.fill('[name=date1]', '2027-01-15')
        page.click('dialog .primary')
        page.reload()
        tab('month')
        page.click('.cell[data-date="2027-01-15"] .chip')
        assert '기한 경과' in page.locator('[data-act=audit-go]:visible').first.inner_text()
        page.locator('[data-act=audit-go]:visible').first.click()
        row = page.locator('.audit-table tbody tr').first
        row.locator('input').first.check()
        assert '미지급 1' in page.locator('.site-progress button').first.inner_text()
        tab('month')
        page.locator('summary:visible').filter(has_text='미이행·미지급').first.click()
        page.locator('[data-act=audit-go]:visible').first.click()
        row.locator('input').nth(1).check()
        assert page.locator('.audit .inspection-list').count() == 0
        assert page.evaluate('document.body.scrollWidth') <= width
        assert not errors, errors
        print(width, 'PASS')
        page.close()
    browser.close()
