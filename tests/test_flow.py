import io, os, secrets, tempfile, unittest
from PIL import Image

tmp = tempfile.TemporaryDirectory()
os.environ["SAIKO_HOME"] = tmp.name
for name in ("SAIKO_DATABASE_URL","DATABASE_URL","VERCEL","VERCEL_ENV","LAMBDA_TASK_ROOT"):
    os.environ.pop(name,None)
from app import app, connect, generate_password_hash, init, totals
from manage import archive


class Flow(unittest.TestCase):
    def setUp(self):
        import pathlib

        pathlib.Path(tmp.name, "saiko.sqlite").unlink(missing_ok=True)
        init()
        app.config.update(TESTING=True, SESSION_COOKIE_SECURE=False)
        self.db = connect()
        self.c = app.test_client()
        self.password = secrets.token_urlsafe()
        with self.db:
            self.db.executemany(
                "insert into branches(name,state,address,taxid) values(?,?,?,?)",
                [("A", "Delhi", "1 Park", ""), ("B", "Goa", "2 Park", "")],
            )
            hashed = generate_password_hash(self.password)
            for name, role, b in [
                ("owner", "owner", 1),
                ("ops", "operations", 1),
                ("sales", "sales", 1),
                ("other", "admin", 2),
            ]:
                self.db.execute(
                    "insert into users(b,name,pass,role) values(?,?,?,?)",
                    (b, name, hashed, role),
                )
        self.login("owner")

    def tearDown(self):
        self.db.close()

    def login(self, user):
        self.c.get("/login")
        with self.c.session_transaction() as s:
            csrf = s["csrf"]
        res = self.c.post(
            "/login",
            data=dict(csrf=csrf, name=user, password=self.password),
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)
        with self.c.session_transaction() as s:
            self.assertIn("uid", s)

        self.branch = self.scalar("select b from users where name='%s'" % user)
        if user == 'owner':
            self.assertIn(b'Sales overview',res.data)
            self.select_location(1)
        return res

    def select_location(self, branch):
        self.branch=branch
        self.assertEqual(self.c.get(f"/?tab=inventory&location={branch}").status_code,200)

    def post(self, action, code=302, fail=False, **kw):
        with self.c.session_transaction() as s:
            kw["csrf"] = s["csrf"]
        kw.setdefault("scope", self.branch)
        kw.setdefault("token", secrets.token_hex(16))
        res = self.c.post("/do/" + action, data=kw)
        self.assertEqual(res.status_code, code, action)
        if code == 302:
            with self.c.session_transaction() as s:
                msg = s.get("_flashes", [])[-1][1]
                self.assertEqual(msg.endswith(" saved"), not fail, (action, msg))

    def scalar(self, q):
        return self.db.execute(q).fetchone()[0]

    def seed(self):
        self.post("customer", name="Alex", address="1 test", phone="9999999999")
        for k in ["green", "roasted", "instant"]:
            self.post("product", name=k, unit="kg", kind=k, price="100", minimum="1")
        self.post("stock", id=1, kind="receive", qty=10, reason="test")
        self.post("stock", id=3, kind="receive", qty=4, reason="test")
        self.post(
            "order",
            customer=1,
            product=["2", "3"],
            qty=["2", "1"],
            price=["100", "200"],
        )

    def tabs(self):
        for t in [
            "overview",
            "orders",
            "billing",
            "inventory",
            "team",
            "roasting",
            "reports",
        ]:
            self.assertEqual(self.c.get("/?tab=" + t).status_code, 200)

        self.select_location(1)

    def test_end_to_end(self):
        self.seed()
        self.assertEqual(self.scalar("select stage from orders"), "waiting")
        self.tabs()
        self.login("ops")
        self.post("start_roast", src=1, dest=2, ord=1, qty=3)
        self.post("photos", id=1, fail=True)
        self.post("complete_roast", id=1)
        self.assertEqual(self.scalar("select output from batches where id=1"),2550)
        self.post("complete_roast", id=1, qty=2.5, fail=True)
        self.post("photos", id=1, images=(io.BytesIO(b"bad"), "a.jpg"), fail=True)
        pic = io.BytesIO()
        Image.new("RGB", (5, 5)).save(pic, "JPEG")
        pic.seek(0)
        self.post("photos", id=1, images=(pic, "a.jpg"))
        self.assertEqual(self.c.get("/photo/1").mimetype, "image/jpeg")
        self.post("verify", id=1, status="approved", fail=True)
        self.login("owner")
        self.post("verify", id=1, status="approved")
        self.assertEqual(self.scalar("select stage from orders"), "ready")
        self.post("advance", id=1, target="packed")
        self.tabs()
        self.post("invoice", id=1, discount="10", rate="5", due="2099-01-01")
        self.assertEqual(self.scalar("select total from invoices"), 40950)
        self.post("invoice", id=1, discount=0, rate=0, due="2099-01-01", fail=True)
        self.post("entry", id=1, amount=100, kind="payment", ref="p1")
        self.post("entry", id=1, amount=100, kind="payment", ref="p1", fail=True)
        self.post("advance", id=1, target="dispatched", tracking="track")
        self.post("advance", id=1, target="dispatched", tracking="track", fail=True)
        self.assertEqual(self.scalar("select stock from products where id=2"), 550)
        self.post("advance", id=1, target="delivered", proof="received")
        self.assertEqual(self.scalar("select stage from orders"), "delivered")
        self.post("entry", id=1, amount="309.50", kind="payment", ref="p2")
        self.assertEqual(self.scalar("select stage from orders"), "closed")
        self.post("entry", id=1, amount=10, kind="credit", ref="correction")
        self.assertEqual(self.scalar("select due_now from balances"), -1000)
        self.post("entry", id=1, amount=10, kind="refund", ref="r1")
        self.post(
            "return_item", id=1, line=1, qty=1, reason="return", disposition="restock"
        )
        self.assertEqual(self.scalar("select stock from products where id=2"), 1550)
        self.post(
            "return_item",
            id=1,
            line=1,
            qty=2,
            reason="repeat",
            disposition="restock",
            fail=True,
        )
        for path in ("/pdf/1", "/pdf/1/1", "/pdf/1/3", "/pdf/1/4"):
            self.assertTrue(self.c.get(path).data.startswith(b"%PDF"))
        self.tabs()
        self.login("other")
        self.post(
            "return_item",
            id=1,
            line=1,
            qty=1,
            reason="return",
            disposition="restock",
            code=404,
        )
        self.assertEqual(self.scalar("select stock from products where id=2"), 1550)
        self.post(
            "return_item",
            id=1,
            line=1,
            qty=2,
            reason="repeat",
            disposition="restock",
            code=404,
        )
        for path in ("/pdf/1", "/invoices/1/print", "/photo/1"):
            self.assertEqual(self.c.get(path).status_code, 404)
        self.post("entry", id=1, kind="payment", ref="no", amount=1, code=404)

    def test_first_franchise_billing(self):
        path = "/billing-setup"
        for role in ("owner", "ops", "sales"):
            self.login(role)
            self.assertEqual(self.c.get(path).status_code, 403)
        page = self.login("other")
        self.assertEqual(page.request.path, path)
        self.assertIn(b'2 Park', page.data)
        self.assertIn(b'Account number', page.data)
        with self.c.session_transaction() as s:
            csrf = s["csrf"]
        data = dict(csrf=csrf, scope=2, invoice_defaults="1", name="B", state="Goa",
                    address="10 Lane", taxid="30ABCDE1234F1Z2", legal="B Coffee",
                    holder="B Coffee", bank="Test bank", account="00123456",
                    branch="Goa", ifsc="abcd0123456", terms="Pay on receipt")
        for overrides, status in [({"csrf":""},400), ({"scope":1},409),
                                  ({"taxid":"123"},422), ({"ifsc":"invalid"},422),
                                  ({"name":"A"},422)]:
            self.assertEqual(self.c.post(path, data={**data, **overrides}).status_code,status)
        self.assertEqual(self.scalar("select count(*) from print_settings"),0)
        self.assertEqual(self.c.post(path,data=data).location, "/")
        self.assertEqual(self.scalar("select address from branches where id=1"),"1 Park")
        self.assertEqual(self.scalar("select address from branches where id=2"),"10 Lane")
        self.assertEqual(self.c.get(path).location, "/")
        self.assertEqual(self.login("other").request.path, "/")
        self.assertIn(b"00123456", self.c.get("/?tab=team").data)
        self.seed()
        self.post("direct_invoice",customer_name="Store",franchise=2,price="125",
                  product=1,qty=1,discount=0,rate=5,due="2099-01-01")
        self.post("profile",name="B",state="Goa",address="Changed",
                  invoice_defaults="1",account="99999")
        printed = self.c.get("/invoices/1/print").data
        for value in (b"00123456",b"ABCD0123456",b"30ABCDE1234F1Z2",b"10 Lane"):
            self.assertIn(value,printed)
        self.assertNotIn(b"99999",printed)

    def test_hold_to_delete(self):
        def remove(kind, target, status, held="yes"):
            with self.c.session_transaction() as s:
                csrf = s["csrf"]
            r = self.c.post("/do/delete_"+kind, data=dict(id=target,scope=self.branch,
                token=secrets.token_hex(16),csrf=csrf,held=held,tab="team"))
            self.assertEqual(r.status_code,status)
            return r
        self.seed()
        remove("id",1,403)
        remove("id",4,404)
        remove("franchise",2,403)
        remove("id",2,302,"")
        remove("franchise",1,302,"")
        self.assertEqual(self.scalar("select count(*) from users where active=1"),4)
        self.assertEqual(self.scalar("select count(*) from branches where id not in (select b from events where action='delete_franchise')"),2)
        self.login("ops")
        remove("id",3,403)
        ops=self.c
        self.c=app.test_client()
        self.login("owner")
        self.post("account",name="manager",role="admin",password=self.password)
        self.login("manager")
        remove("franchise",1,403)
        remove("id",1,403)
        remove("id",2,302)
        self.assertEqual(ops.get("/").location,"/login")
        self.post("toggle",id=2,code=404)
        self.assertEqual(self.scalar("select count(*) from events where action='delete_id 2'"),1)
        manager=self.c
        self.c=app.test_client()
        self.login("owner")
        self.assertEqual(remove("franchise",1,302).location,"/?tab=team")
        self.assertEqual(manager.get("/").location,"/login")
        self.assertEqual(self.c.get("/?tab=team&location=1").status_code,404)
        self.assertEqual(self.scalar("select count(*) from orders"),1)
        self.assertEqual(self.scalar("select count(*) from users where active=1"),2)
        self.assertNotIn(b"location=1",self.c.get("/?tab=team").data)
        self.select_location(2)
        remove("franchise",2,302)
        self.assertEqual(self.c.get("/").status_code,200)
        self.assertIn(b"Add franchise",self.c.get("/?tab=team").data)

    def test_status_screens(self):
        from unittest.mock import patch
        for path in ("/missing", "/?tab=unknown", "/?tab=orders&view=unknown"):
            r = self.c.get(path)
            self.assertEqual(r.status_code, 404)
            self.assertIn(b"Page not found", r.data)
            self.assertEqual(r.headers["Cache-Control"],"no-store")
        self.assertEqual(app.test_client().get("/missing").status_code,404)
        wrong_method = self.c.get("/do/account")
        self.assertEqual(wrong_method.status_code,405)
        self.assertIn("POST",wrong_method.headers["Allow"])
        with self.c.session_transaction() as s:
            csrf=s["csrf"]
        conflict=self.c.post("/do/account",data=dict(csrf=csrf,scope=2,name="sensitive123"))
        self.assertEqual(conflict.status_code,409)
        self.assertIn(b"Return to Team",conflict.data)
        self.assertNotIn(b"sensitive123",conflict.data)
        self.assertNotIn(b"Try again",conflict.data)
        self.select_location(1)
        api=self.c.get('/api/dashboard/summary?period=bad')
        self.assertEqual(api.status_code,400)
        self.assertEqual(api.get_json()['status'],400)
        with patch.dict(app.config,PROPAGATE_EXCEPTIONS=False), patch.object(app,'log_exception'), \
             patch.dict(app.view_functions,dashboard=lambda: 1/0):
            page=self.c.get("/")
            self.assertEqual(page.status_code,500)
            self.assertIn(b"Something went wrong",page.data)
            self.assertNotIn(b"ZeroDivisionError",page.data)
        self.login("ops")
        denied=self.c.get("/?tab=team")
        self.assertEqual(denied.status_code,403)
        self.assertIn(b"Access restricted",denied.data)

    def test_roast_priority_and_camera(self):
        self.seed()
        self.login("ops")
        for i in range(2):
            self.post("start_roast", src=1, dest=2, qty=1, tab="inventory")
        self.post("complete_roast", id=2)
        page = self.c.get("/?tab=roasting")
        self.assertIn("img-src 'self' blob:", page.headers["Content-Security-Policy"])
        self.assertLess(page.data.index(b'id="batch-1"'), page.data.index(b'New batch'))
        self.assertLess(page.data.index(b'New batch'), page.data.index(b'id="batch-2"'))
        self.assertEqual(page.data.count(b'id="batch-1"'), 1)
        self.assertIn(b'capture="environment"', page.data)
        self.assertNotIn(b'Show start time in notifications', page.data)
        self.assertNotIn(b'roast-alert-settings', page.data)
        self.assertNotIn(b'notification-offer', page.data)
        account = self.c.get("/?tab=account")
        self.assertIn(b'class="roast-strip"', account.data)
        self.assertIn(b'Roast #1 <strong role="timer"', account.data)
        self.assertNotIn(b'Roast #2 <strong role="timer"', account.data)
        pic = io.BytesIO()
        Image.new("RGB", (5, 5)).save(pic, "JPEG")
        pic.seek(0)
        self.post("photos", id=2, images=[(pic, "camera.jpg"), (io.BytesIO(), "")])
        self.assertEqual(self.scalar("select count(*) from photos where batch=2"),1)
        self.assertEqual(self.scalar("select status from batches where id=1"),"roasting")

    def test_active_clock_and_alert_recovery(self):
        self.seed()
        self.login("ops")
        self.post("start_roast", src=1, dest=2, qty=1)
        for tab in ("roasting", "account", "inventory", "overview"):
            page = self.c.get("/?tab=" + tab).data
            self.assertIn(b'data-running="1"', page)
            self.assertRegex(page, rb'data-end="">[0-9]{2}:[0-9]{2}:[0-9]{2}</strong>')
            self.assertIn(b"/static/notifications.js", page)
        self.assertIn(b"Send test notification", self.c.get("/?tab=account").data)
        self.post("complete_roast", id=1)
        self.assertNotIn(b"data-running=", self.c.get("/?tab=roasting").data)

    def test_roast_snapshot_access_and_lifecycle(self):
        path = "/api/roasts/active"
        self.assertEqual(app.test_client().get(path).status_code, 302)
        self.seed()
        self.login("ops")
        self.post("start_roast", src=1, dest=2, qty=1)
        res = self.c.get(path)
        self.assertEqual(res.json["running"], {"1":self.scalar("select start from batches")})
        self.assertEqual(res.headers["Cache-Control"], "no-store")
        self.assertNotIn("Set-Cookie", res.headers)
        self.login("owner")
        self.assertEqual(self.c.get(path).json["running"], {})
        self.login("sales")
        self.assertEqual(self.c.get(path).status_code, 403)
        self.login("ops")
        self.post("complete_roast", id=1)
        self.assertEqual(self.c.get(path).json["running"], {})

    def test_notification_access(self):
        for user in ("ops", "owner"):
            first = self.login(user)
            self.assertIn(b'id="notification-offer"', first.data)
            self.assertNotIn(b'id="notification-offer"', self.c.get("/").data)
            settings = self.c.get("/?tab=account")
            self.assertIn(b'id="notification-settings"', settings.data)
            self.assertIn(b'role="switch"', settings.data)
            self.assertIn(b'/do/change_password', settings.data)
        self.assertNotIn(b'id="notification-offer"', self.login("sales").data)
        self.assertNotIn(b'id="notification-settings"', self.c.get("/?tab=account").data)

    def test_discard_and_roast_bell(self):
        self.seed()
        self.login("ops")
        self.post("start_roast", src=1, dest=2, ord=1, qty=3)
        self.assertIn(b"Roast #1",self.c.get("/").data)
        self.assertIn(b"Hold to discard roast",self.c.get("/?tab=roasting").data)
        self.login("sales")
        self.assertNotIn(b"Roast #1",self.c.get("/").data)
        self.post("discard_roast",id=1,held="yes",code=403)
        self.login("other")
        self.post("discard_roast",id=1,held="yes",code=404)
        self.login("ops")
        self.post("discard_roast",id=1,fail=True)
        self.assertEqual(self.scalar("select status from batches"),"roasting")
        with self.c.session_transaction() as s:
            csrf = s["csrf"]
        result = self.c.post("/do/discard_roast",data=dict(csrf=csrf,token=secrets.token_hex(16),
                         scope=1,held="yes",id=1),follow_redirects=True)
        self.assertIn(b"Discarded by ops", result.data)
        self.assertNotIn(b"Hold to discard roast",result.data)
        self.assertNotIn(b"Roast #1",self.c.get("/").data)
        self.assertEqual(self.scalar("select status from batches"),"discarded")
        self.assertEqual(self.scalar("select output from batches"),0)
        self.assertTrue(self.scalar("select finish>=start from batches"))
        self.assertEqual(self.scalar("select stock from products where id=1"),7000)
        self.assertEqual(self.scalar("select stock from products where id=2"),0)
        self.assertEqual(self.scalar("select stage from orders"),"waiting")
        self.post("discard_roast",id=1,held="yes",fail=True)
        self.post("complete_roast",id=1,fail=True)
        self.post("start_roast",src=1,dest=2,ord=1,qty=2)
        self.post("complete_roast",id=2)
        self.post("discard_roast",id=2,held="yes",fail=True)
        self.assertIn(b"Roasts in review",self.c.get("/").data)

    def test_direct_invoice(self):
        self.seed()
        self.assertEqual(self.c.get("/?tab=customers").location, "/?tab=billing")
        self.login("sales")
        args = dict(franchise=1, price="125", product=1, qty=1,
                    discount=5, rate=5, due="2099-01-01")
        token = secrets.token_hex(16)
        self.post("direct_invoice", customer_name="New Shop", token=token, **args)
        self.post("direct_invoice", customer_name="New Shop", token=token, fail=True, **args)
        self.assertEqual(self.scalar("select total from invoices"), 12600)
        with self.db:
            self.db.execute("update branches set name='Renamed business' where id=1")
        preview = self.c.get("/invoices/1/print")
        self.assertEqual(preview.status_code, 200)
        for value in (b"F1-INV-000001", b"New Shop", b"126.00", b"1 Jan 2099"):
            self.assertIn(value, preview.data)
        self.assertNotIn(b"Renamed business", preview.data)
        for view in ("invoices", "payments", "active"):
            self.assertIn(b'/invoices/1/print', self.c.get("/?tab=orders&location=1&view=" + view).data)
        self.assertEqual(self.scalar("select stage from orders where id=2"), "ready")
        self.assertEqual(self.scalar("select held from products where id=1"), 1000)
        self.post("cancel", id=2, fail=True)
        self.post("direct_invoice", customer_name="  NEW   shop ", **args)
        self.assertEqual(self.scalar("select count(*) from customers"), 2)
        self.assertEqual(self.scalar("select count(distinct customer) from orders where id>1"), 1)
        self.post("direct_invoice", customer_name="Other", fail=True, **dict(args, qty=500))
        self.assertEqual(self.scalar("select count(*) from customers"), 2)
        self.assertEqual(self.scalar("select count(*) from invoices"), 2)
        self.assertEqual(self.scalar("select count(*) from orders"), 3)
        self.assertEqual(self.scalar("select held from products where id=1"), 2000)
        self.login("ops")
        self.assertEqual(self.c.get("/invoices/1/print").status_code, 403)
        self.post("direct_invoice", code=403)
        self.post("advance", id=2, target="dispatched", tracking="a", fail=True)
        self.post("advance", id=2, target="packed")
        self.assertEqual(self.scalar("select stage from orders where id=2"), "invoiced")
        self.post("advance", id=2, target="dispatched", tracking="b")
        self.assertEqual(self.scalar("select stock from products where id=1"), 9000)
        self.assertEqual(self.scalar("select held from products where id=1"), 1000)

    def test_similar_names(self):
        self.seed()
        args = dict(franchise=1, customer_name="Alex", price=100, product=1, qty=1,
                    discount=0, rate=0, due="2099-01-01")
        self.post("direct_invoice", customer="new", phone="9999999999", fail=True, **args)
        self.post("direct_invoice", customer="new", phone="8888888888", **args)
        self.post("direct_invoice", fail=True, **args)
        self.post("direct_invoice", customer=2, **args)
        self.assertEqual(self.scalar("select count(*) from customers"), 2)
        self.assertEqual(self.scalar("select count(*) from orders where customer=2"), 2)
        self.select_location(2)
        self.post("direct_invoice", customer=2, fail=True, **args)
        self.post("direct_invoice", customer=2, fail=True, **dict(args, franchise=2))
        self.assertEqual(self.scalar("select count(*) from customers where b=2"), 0)

    def test_loading_and_empty_states(self):
        self.login("ops")
        stock = self.c.get("/?tab=inventory").data
        self.assertIn(b'id="page-loading" hidden', stock)
        self.assertIn(b'Ask a franchise admin', stock)
        self.assertNotIn(b'id="analytics"', stock)
        self.assertIn(b'Start a batch above', self.c.get("/?tab=roasting").data)
        self.login("sales")
        self.assertIn(b'Loading analytics', self.c.get("/").data)
        self.assertIn(b'Create an order to reserve stock', self.c.get("/?tab=orders").data)

    def test_workspace_views(self):
        self.seed()
        self.post("order", customer=1, product=2, qty=2, price=100,
                  due="2099-01-01", discount=20, rate=5)
        self.assertEqual(self.scalar("select discount from order_terms where ord=2"), 2000)
        self.assertEqual(self.scalar("select stage from orders where id=2"), "waiting")
        self.post("cancel", id=2)
        self.assertNotIn(b'id="o2"', self.c.get("/?tab=orders&location=1").data)
        self.assertIn(b'id="o2"', self.c.get("/?tab=orders&location=1&view=history").data)
        self.login("ops")
        for view in ("create", "payments", "invoices"):
            self.assertEqual(self.c.get("/?tab=orders&location=1&view=" + view).status_code, 403)
        for view in ("active", "history"):
            res = self.c.get("/?tab=orders&location=1&view=" + view)
            self.assertEqual(res.status_code, 200)
            self.assertNotIn(b"Imported order archive", res.data)

    def test_franchise_team(self):
        page = self.c.get("/?tab=team").data
        self.assertIn(b"Franchise comparison", page)
        self.select_location(2)
        self.post("account", scope=1, code=409, name="wrong", role="sales", password=self.password)
        self.assertEqual(self.scalar("select count(*) from users where name='wrong'"), 0)
        self.post("account", scope=2, name="new", role="admin", password=self.password)
        self.assertEqual(self.scalar("select b from users where name='new'"), 2)
        self.login("new")
        self.assertNotIn(b"Manage A", self.c.get("/?tab=team").data)
        self.assertEqual(self.c.get("/?tab=inventory&location=1").status_code,403)
        for role in ("owner", "admin"):
            self.post("account", name="test", role=role, password=self.password, code=403)
        self.post("account", name="worker", role="sales", password=self.password)
        uid = self.scalar("select id from users where name='worker'")
        for action in ("toggle", "reset_password", "change_role"):
            self.post(action, id=2, code=404)
            self.post(action, id=4, code=403)
        self.post("change_role", id=uid, role="admin", code=403)
        manager = self.c
        self.c = app.test_client()
        self.login("worker")
        self.assertEqual(self.c.get("/?tab=team").status_code, 403)
        self.assertEqual(self.c.get("/?tab=roasting").status_code, 403)
        self.post("reset_password", id=uid, code=403)
        worker, self.c = self.c, manager
        self.post("change_role", id=uid, role="operations")
        self.assertEqual(worker.get("/").location, "/login")
        self.c = worker
        self.login("worker")
        self.assertIn(b"Work queue", self.c.get("/").data)
        self.assertEqual(self.c.get("/?tab=reports").status_code, 403)
        self.c = manager
        self.post("reset_password", id=uid, password="tiny", fail=True)
        self.assertEqual(worker.get("/").status_code, 200)
        self.post("reset_password", id=uid, password=secrets.token_urlsafe())
        self.assertEqual(worker.get("/").location, "/login")
        self.post("toggle", id=uid)
        self.assertEqual(self.scalar("select active from users where name='worker'"), 0)

    def test_personal_password(self):
        self.post("toggle", id=1, code=403)
        self.post("reset_password", id=1, code=403)
        self.login("ops")
        other = self.c
        self.c = app.test_client()
        self.login("ops")
        password = secrets.token_urlsafe()
        self.post("change_password", current="incorrect", password=password, fail=True)
        self.post("change_password", current=self.password, password=password)
        self.assertEqual(self.c.get("/").status_code, 200)
        self.assertEqual(other.get("/").location, "/login")
        self.assertFalse(self.scalar("select count(*) from events where instr(action,'%s')" % password))
        self.password = password
        self.c = app.test_client()
        self.login("ops")

    def test_operations_queue(self):
        self.seed()
        self.login("ops")
        page = self.c.get("/").data
        self.assertIn(b"Work queue",page)
        self.assertNotIn(b"dashboard-data",page)
        self.assertNotIn(b"/do/change_password",page)
        self.assertIn(b"/do/change_password",self.c.get("/?tab=account").data)
        self.assertEqual(self.c.get("/api/dashboard/summary").status_code,403)
        self.assertNotIn(b"data-price=",self.c.get("/?tab=inventory").data)

    def test_guard(self):
        self.seed()
        self.assertEqual(self.c.post("/do/stock").status_code, 400)
        self.login("sales")
        self.post("stock", code=403)
        self.post("account", code=403)
        self.login("ops")
        self.post("invoice", code=403)
        self.assertEqual(self.c.get("/?tab=billing").status_code, 403)
        self.login("other")
        self.post("stock", id=1, kind="receive", qty=10, reason="test", code=404)
        self.assertNotIn(b"Alex", self.c.get("/?tab=billing").data)
        self.assertEqual(self.scalar("select stock from products where id=1"), 10000)

    def test_switching_pages_keeps_alerts_scoped(self):
        self.post("product", name="Low test", kind="green", unit="kg", price=100, minimum=1)
        for tab in ("overview", "inventory", "roasting", "team", "reports", "orders", "billing"):
            page = self.c.get("/?tab=" + tab)
            self.assertEqual(page.status_code, 200)
            self.assertIn("Low stock <strong>1", page.get_data(as_text=True))
        self.select_location(2)
        self.assertNotIn("Low stock <strong>1", self.c.get("/?tab=team&location=2").get_data(as_text=True))
        self.assertNotIn(b"Low test", self.c.get("/?tab=inventory&location=2").data)

    def test_stock(self):
        self.seed()
        self.post("order", customer=1, product=3, qty=4, price=100)
        self.assertEqual(self.scalar("select held from products where id=3"), 4000)
        self.post("stock", id=3, kind="waste", qty=1, reason="error", fail=True)
        self.post("cancel", id=1)
        self.assertEqual(self.scalar("select stage from orders where id=2"), "ready")
        self.post(
            "customer", phone="+91 9999999999", name="Alex", address="new", fail=True
        )
        self.post("order", customer=1, product=1, qty="-5", price=1, fail=True)
        self.assertEqual(self.scalar("select count(*) from orders"), 2)

    def test_import(self):
        archive(
            self.db,
            1,
            {
                "orders": [
                    dict(
                        id=8,
                        customer_name="Alex",
                        status="delivered",
                        invoice_number="AA",
                    )
                ]
            },
        )
        self.assertEqual(self.c.get("/archive/1").json["invoice_number"], "AA")
        self.assertEqual(self.scalar("select count(*) from orders"), 0)

    def test_rounding(self):
        self.assertEqual(totals([dict(price=101, qty=500)], 0, 500), (51, 3, 54))

    def test_rework_and_duplicate_submission(self):
        self.seed()
        token = secrets.token_hex(16)
        self.post("start_roast", src=1, dest=2, ord=1, qty=3, token=token)
        self.post("start_roast", src=1, dest=2, ord=1, qty=3, token=token, fail=True)
        self.post("complete_roast", id=1, qty="2.5")
        self.login("ops")
        self.post("verify", id=1, status="rework", reason="light")
        self.post("rework", id=1)
        self.post("complete_roast", id=2, qty=2)
        self.login("owner")
        self.post("verify", id=2, status="approved")
        self.assertEqual(self.scalar("select stock from products where id=1"), 7000)
        self.assertEqual(self.scalar("select held from products where id=2"), 2000)

    def test_branch_and_reports(self):
        from reports import generate, periods
        from datetime import date
        from pathlib import Path

        self.post(
            "product", name="Test", kind="instant", unit="kg", price="120", minimum=1
        )
        self.post("purchase", id=1, supplier="S", qty=10, amount=50)
        self.post("receive", id=1)
        self.post("receive", id=1, fail=True)
        self.select_location(2)
        self.post(
            "product", name="Test", kind="instant", unit="kg", price="100", minimum=1
        )
        self.select_location(1)
        self.post("transfer", id=1, to=2, qty=4)
        self.assertEqual(self.scalar("select stock from products where b=2"), 4000)
        day = date(2024, 1, 1)
        self.assertEqual(len(list(periods(day))), 5)
        folder = Path(tmp.name) / "reports"
        generate(self.db, day, folder)
        self.assertEqual(len(list(folder.glob("*.json"))), 10)

    def test_blend(self):
        for name in ["100% Arabica Blend", "100% Robusta Blend", "60/40 AA Blend"]:
            self.post(
                "product", name=name, kind="roasted", unit="kg", price=100, minimum=1
            )
        for id in [1, 2]:
            self.post("stock", id=id, kind="receive", qty=2, reason="stock")
        self.post("blend", id=3, qty=1)
        self.assertEqual(self.scalar("select stock from products where id=1"), 1400)
        self.assertEqual(self.scalar("select stock from products where id=2"), 1600)
