import sys, pathlib, json

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import os, tempfile, threading, secrets, io

tmp = tempfile.TemporaryDirectory()
os.environ["SAIKO_HOME"] = tmp.name
for name in ("SAIKO_DATABASE_URL","DATABASE_URL","VERCEL","VERCEL_ENV","LAMBDA_TASK_ROOT"):
    os.environ.pop(name,None)
from app import app, connect, generate_password_hash
from werkzeug.serving import make_server
from playwright.sync_api import sync_playwright
from PIL import Image

db = connect()
pw = secrets.token_urlsafe()
with db:
    db.execute("insert into branches values(1,'Test Roastery','','','')")
    db.execute(
        "insert into users(b,name,pass,role) values(1,'demo',?,'owner')",
        (generate_password_hash(pw),),
    )
    db.execute("insert into customers(b,name,phone,address,taxid) values(1,'Alex','9999999999','Delhi','')")
    db.execute(
        "insert into archive(b,source_id,customer,invoice,status,payload) values(1,8,'Alex','INV-08','historical',?)",
        (json.dumps({"saiko_customer_id": 1, "external_payload": {
            "date": "2026-09-23", "status": "paid", "currency_code": "INR",
            "total": 125, "balance": 0, "line_items": [
                {"name": "Coffee", "quantity": 1, "unit": "kg", "item_total": 125}
            ]}}),),
    )
    for k in ["green", "roasted", "instant"]:
        db.execute(
            "insert into products(b,name,kind,unit,price,stock,minimum) values(1,?,?,'kg',12500,20000,1000)",
            (k, k),
        )
server = make_server("127.0.0.1", 0, app)
threading.Thread(target=server.serve_forever, daemon=True).start()
with sync_playwright() as w:
    b = w.chromium.launch(
        executable_path=os.environ["CHROMIUM_PATH"], chromium_sandbox=True
    )
    p = b.new_page(viewport={"width": 390, "height": 844})
    p.set_default_timeout(3000)
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.goto("http://127.0.0.1:%s/login" % server.server_port)
    p.fill("[name=name]", "demo")
    p.fill("[name=password]", pw)
    p.click("#reveal")
    assert p.get_attribute("[name=password]", "type") == "text"
    p.click("#reveal")
    assert p.get_attribute("[name=password]", "type") == "password"
    p.click("button[type=submit]")
    for t in [
        "Overview",
        "Inventory",
        "Orders & Invoices",
        "Reports",
        "Team",
        "Deliveries",
        "Stock history",
        "Roasting",
    ]:
        p.click("#menu")
        p.locator("nav").get_by_text(t, exact=True).click()
        if t in ("Deliveries", "Stock history"):
            assert p.inner_text("h1") == t
        if t == "Inventory":
            assert p.is_visible("form[action='/do/start_roast']")
            p.click('a[href="#catalogue"]')
            assert p.is_visible("form[action='/do/product']")
        if t == "Team":
            assert p.locator("form[action='/do/profile']").count() == 1
        if t == "Orders & Invoices":
            assert not p.locator("nav").get_by_text("Billing",exact=True).count()
            p.click(".primary-order")
            assert not p.locator("form[action='/do/profile']").count()
            assert p.locator("#compose button[type=submit], #compose button:not([type])").last.is_enabled()
            p.click("a:text('Back to orders')")
            p.wait_for_selector(".glide-track [data-selected]")
            def aligned():
                p.wait_for_function("""() => {
                    const track=document.querySelector('.glide-track');
                    const selected=track?.querySelector('[data-selected]');
                    if (!selected || track.querySelectorAll('[data-selected]').length!==1) return false;
                    const pill=track.querySelector('.glide-indicator').getBoundingClientRect();
                    const tab=selected.getBoundingClientRect();
                    return pill.width>0 && Math.abs(tab.left-pill.left)<1.5 &&
                        Math.abs(tab.width-pill.width)<1.5 &&
                        tab.left>=-1 && tab.right<=innerWidth+1;
                }""")
            aligned()
            p.click(".glide-track a:text('History')")
            p.wait_for_selector(".glide-track a[aria-current]:text('History')")
            aligned()
            p.set_viewport_size({"width":320,"height":640})
            aligned()
            p.set_viewport_size({"width":390,"height":844})
            p.locator(".glide-track [data-selected]").press("Home")
            assert p.evaluate("document.activeElement.dataset.key") == "active"
            p.emulate_media(reduced_motion="reduce")
            assert p.eval_on_selector(".glide-indicator","el=>getComputedStyle(el).transitionDuration") == "0s"
            p.emulate_media(reduced_motion="no-preference")
            p.get_by_text("Invoice items (1)").click()
            assert "Coffee · 1 kg · INR 125" in p.locator("#legacy-1").inner_text()
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth"), t
    p.select_option("[name=src]", "1")
    p.select_option("[name=dest]", "2")
    p.fill("[name=qty]", "1")
    p.click('button:text("Start roasting")')
    p.fill('[action="/do/complete_roast"] [name=qty]', "0.9")
    p.click('button:text("Complete roasting")')
    buf = io.BytesIO()
    Image.new("RGB", (10, 10)).save(buf, "JPEG")
    p.set_input_files(
        "input[type=file]",
        dict(name="beans.jpg", mimeType="image/jpeg", buffer=buf.getvalue()),
    )
    p.click('button:text("Upload images")')
    p.wait_for_selector("main img")
    assert p.eval_on_selector("main img", "img=>img.naturalWidth") > 0
    p.click("#menu")
    p.locator("nav").get_by_text("Orders").click()
    p.click(".primary-order")
    p.fill("[name=customer_name]", "alex")
    assert p.input_value("[name=customer]") == "1"
    p.select_option("[name=product]", "2")
    p.fill("[name=qty]", "1")
    p.click("#add")
    p.locator("[name=product]").nth(1).select_option("3")
    p.locator("[name=qty]").nth(1).fill("2")
    p.fill("[name=discount]", "25")
    p.fill("[name=rate]", "5")
    assert "375.00" in p.inner_text("#subtotal")
    assert "17.50" in p.inner_text("#tax-amount")
    p.click('button:text("Place order")')
    p.click('button:text("Confirm packed quantities")')
    p.click('summary:text("Review and issue")')
    assert "367.50" in p.inner_text("output"), p.inner_text("output")
    p.click('button:text("Issue invoice")')
    p.click('a:text("View balance")')
    assert "367.50" in p.inner_text("main")

    assert not p.locator("nav").get_by_text("Customers", exact=True).count()
    p.fill("[name=amount]", "50")
    p.fill("[name=ref]", "part-1")
    p.click("button:text('Post entry')")
    p.click("a.period:text('Partial')")
    assert "317.50" in p.inner_text("#i1")
    p.click(".primary-order")
    p.fill("[name=customer_name]", "Market Cafe")
    assert "New customer" in p.inner_text("#match")
    p.locator("#companies [role=option]").last.click()
    assert p.is_hidden("#companies")
    p.fill("#contact [name=phone]", "8888888888")
    p.select_option("#compose [name=product]", "3")
    p.fill("#compose [name=qty]", "2")
    assert "250.00" in p.inner_text("#total")
    p.check("[name=immediate]")
    p.click("#compose button:text('Create invoice')")
    p.wait_for_selector("#i2")
    p.fill("#search", "nonexistent")
    assert p.is_hidden("#i2") and "No matches" in p.inner_text(".search-status")
    p.fill("#search", "market")
    assert p.is_visible("#i2") and p.is_hidden("#i1")
    assert "Market Cafe" in p.text_content("#i2")
    p.context.add_init_script("window.print = () => window.printCount = (window.printCount || 0) + 1")
    with p.expect_popup() as popup:
        p.click("#i2 .print-invoice")
    invoice = popup.value
    invoice.wait_for_load_state()
    assert invoice.evaluate("window.printCount") == 1
    invoice.click("nav button")
    assert invoice.evaluate("window.printCount") == 2
    assert invoice.evaluate("document.documentElement.scrollWidth<=innerWidth")
    invoice.emulate_media(media="print")
    assert not invoice.is_visible("nav")
    assert "Market Cafe" in invoice.inner_text("main")
    assert "INR 250.00" in invoice.inner_text("footer")
    invoice.close()

    p.click(".primary-order")
    p.fill("[name=customer_name]", "MARKET  cafe")
    assert "8888888888" in p.inner_text("#match")
    assert p.input_value("[name=customer]") == "2"
    p.fill("#company", "")
    p.press("#company","Escape")
    p.click("#browse")
    assert p.locator("#companies [role=option]").count() == 2
    p.fill("#company","mraket caf")
    assert p.locator("#companies strong").first.inner_text() == "Market Cafe"
    p.press("#company","ArrowDown")
    p.press("#company","Enter")
    assert p.input_value("#company") == "Market Cafe"
    assert p.input_value("[name=customer]") == "2"
    p.fill("#company","999999")
    p.locator("#companies [role=option]").first.click()
    assert p.input_value("#company") == "Alex"
    p.fill("#company","F1-C00002")
    assert p.locator("#companies strong").first.inner_text() == "Market Cafe"
    p.press("#company","Escape")
    assert p.is_hidden("#companies")
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
    assert not errors, errors
    print("BROWSER OK")
    b.close()
server.shutdown()
