"""Saiko local franchise workspace. Quantities in thousandths, money in paise."""

import io, os, sqlite3, secrets, time, json, re, hmac
from pathlib import Path
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from functools import wraps
from flask.sessions import SecureCookieSessionInterface
from flask import (
    Flask,
    g,
    request,
    session,
    abort,
    redirect,
    render_template,
    flash,
    send_file,
)
from werkzeug.security import generate_password_hash, check_password_hash
from blend_recipes import blend_components
from status_pages import register_errors

ROOT = Path(__file__).resolve().parent
HOME = Path(os.environ.get("SAIKO_HOME", ROOT / "instance")).resolve()
HOSTED = bool(
    os.getenv("VERCEL") or os.getenv("VERCEL_ENV")
    or os.getenv("LAMBDA_TASK_ROOT") or ROOT == Path("/var/task")
)
PG_URL = os.getenv("SAIKO_DATABASE_URL") or (os.getenv("DATABASE_URL") if HOSTED else None)
DB_ERRORS = (sqlite3.IntegrityError,)
if PG_URL:
    from postgres_store import Store, initialize, psycopg2
    DB_ERRORS += (psycopg2.IntegrityError,)

def session_key():
    if PG_URL or HOSTED:
        key = os.getenv("SECRET_KEY", "")
        return key if len(key) >= 32 else None
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    key = HOME / "session.key"
    if not key.exists():
        with key.open("xb") as f:
            f.write(secrets.token_bytes(48))
    return key.read_bytes()


class SaikoSessionInterface(SecureCookieSessionInterface):
    def should_set_cookie(self, app, session):
        # Background timer checks must not prolong a login or overwrite a newer session.
        if request.endpoint == "roast_snapshot":
            return False
        return super().should_set_cookie(app, session)


app = Flask(__name__)
app.session_interface = SaikoSessionInterface()
register_errors(app)
app.config.update(
    SECRET_KEY=session_key(),
    MAX_CONTENT_LENGTH=12 * 1024**2,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=HOSTED or os.getenv("HTTPS_ONLY") == "1",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
)


def connect():
    if PG_URL:
        return Store(PG_URL)
    if HOSTED:
        raise RuntimeError("Persistent storage required")

    db = sqlite3.connect(HOME / "saiko.sqlite", timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db


def init():
    if PG_URL:
        return initialize(PG_URL)

    db = connect()
    db.executescript((ROOT / "schema.sql").read_text())
    db.commit()
    db.close()


if not (PG_URL or HOSTED):
    init()


def run(sql, args=()):
    return g.db.execute(sql, args)


def one(sql, args=()):
    return run(sql, args).fetchone()


def rows(sql, args=()):
    return run(sql, args).fetchall()


# Deletion events are permanent audit records. Disabled logins without a
# deletion event stay in Team and may still be re-enabled.
REMOVED_BRANCHES = "select b from events where action='delete_franchise' and b is not null"
VISIBLE_LOGIN = """not exists (select 1 from events e where e.b=users.b
                   and e.action='delete_id ' || cast(users.id as text))"""


def local(table, id):
    queries = {
        "products": "SELECT * FROM products WHERE id=? AND b=?",
        "customers": "SELECT * FROM customers WHERE id=? AND b=?",
        "orders": "SELECT * FROM orders WHERE id=? AND b=?",
        "batches": "SELECT * FROM batches WHERE id=? AND b=?",
        "invoices": "SELECT * FROM invoices WHERE id=? AND b=?",
        "balances": "SELECT * FROM balances WHERE id=? AND b=?",
        "entries": "SELECT * FROM entries WHERE id=? AND b=?",
        "purchases": "SELECT * FROM purchases WHERE id=? AND b=?",
        "users": "SELECT * FROM users WHERE id=? AND b=? AND " + VISIBLE_LOGIN,
        "archive": "SELECT * FROM archive WHERE id=? AND b=?",
    }
    return one(queries[table], (id, g.b)) or abort(404)


def require(cond, msg):
    if not cond:
        raise ValueError(msg)


def field(k, optional=False):
    v = request.form.get(k, "").strip()
    require(
        (optional or v) and len(v) <= 240 and not any(ord(c) < 32 for c in v),
        "Check " + k,
    )
    return v


def number(v, factor=100, zero=False):
    try:
        n = Decimal(v)
        require(
            n.is_finite()
            and n >= 0
            and n <= 99999999
            and len(n.as_tuple().digits) <= 15
            and n.as_tuple().exponent >= -(len(str(factor)) - 1),
            "Invalid amount or precision",
        )
        require(zero or n > 0, "Enter a positive amount")
        return int(n * factor)
    except InvalidOperation:
        raise ValueError("Invalid number") from None


def qty():
    return number(field("qty"), 1000)


def amount(k="amount", zero=False):
    return number(field(k), 100, zero)


def event(action, b=None):
    run(
        "insert into events(b,actor,action) values(?,?,?)",
        (b or g.b, g.u["name"], action),
    )


def csrf():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(32)
    return session["csrf"]


app.jinja_env.globals.update(csrf=csrf, nonce=lambda: secrets.token_hex(16))
app.jinja_env.filters["money"] = lambda n: f"{n / 100:,.2f}"
app.jinja_env.filters["qty"] = lambda n: f"{n / 1000:.3f}".rstrip("0").rstrip(".")


def initialize_hosted():
    """Only a new production installation may inherit the configured owner."""
    name = os.getenv("ADMIN_USERNAME", "").strip()
    password = os.getenv("ADMIN_PASSWORD", "")
    if os.getenv("VERCEL_ENV") != "production" or not name or not password.strip():
        return False
    # Recheck under the same lock as CLI setup. Never replace an existing user.
    with g.db:
        run("begin immediate")
        if one("SELECT to_regclass('saiko_v1.users')")[0]:
            return True
        with g.db.db.cursor() as cursor:
            cursor.execute((ROOT / "schema.postgres.sql").read_text())
        branch = run(
            "insert into branches(name,state,address,taxid) values(?,?,?,?)",
            ("Saiko", "", "", ""),
        ).lastrowid
        run(
            "insert into users(b,name,pass,role) values(?,?,?,'owner')",
            (None, name, generate_password_hash(password)),
        )
    return True


@app.before_request
def guard():
    if request.endpoint == "static" or request.routing_exception is not None:
        return
    if HOSTED and not PG_URL:
        abort(503)
    if not app.secret_key:
        abort(503)
    # A signed session supplies the form token. Only submission needs storage.
    if request.endpoint == "login" and request.method in ("GET", "HEAD"):
        return
    if request.method in ("GET", "HEAD") and not session.get("uid"):
        return redirect("/login")
    if PG_URL:
        try:
            g.db = Store(PG_URL, dashboard=request.endpoint == "dashboard")
            if request.endpoint == "login" and not one("SELECT to_regclass('saiko_v1.users')")[0] and not initialize_hosted():
                abort(503)
        except psycopg2.Error:
            abort(503)
    else:
        g.db = connect()
    if request.method == "POST":
        if not session.get("csrf") or not hmac.compare_digest(
            session["csrf"].encode(), request.form.get("csrf", "").encode()
        ):
            abort(400)
        run("begin immediate")
    if request.endpoint == "login":
        return
    session.pop("branch",None)
    location = session.get("operating_location")
    if request.endpoint == "dashboard":
        raw = request.args.get("location")
        if raw and not re.fullmatch("[1-9][0-9]{0,17}",raw):
            abort(400)
        location = int(raw) if raw else None
        if request.args.get("scope") == "all" or request.args.get("tab","overview") in ("reports","overview") and request.args.get("view")!="work":
            location = None
    account = one(
        f"""select u.id as uid,u.name as username,u.role,
                  b.id,b.name,b.state,b.address,b.taxid
           from users u left join branches b
           on b.id=case when u.role='owner' then ? else u.b end and b.id not in ({REMOVED_BRANCHES})
           where u.id=? and u.active=1 and u.version=?""",
        (location, session.get("uid"), session.get("ver")),
    )
    if not account:
        return redirect("/login")
    if account["role"]=="owner":
        if location and account["id"] is None:
            abort(404)
        if request.endpoint=="dashboard":
            if location:
                session["operating_location"]=location
            else:
                session.pop("operating_location",None)
        if not location and request.endpoint not in ("dashboard","roast_snapshot","logout","do_account","do_change_password","do_branch"):
            abort(403)
    elif account["id"] is None or (request.args.get("location") and request.args["location"] != str(account["id"])):
        abort(403)
    g.role = account["role"]
    g.u = dict(id=account["uid"], name=account["username"], role=g.role)
    g.b = account["id"]
    g.branch = {k: account[k] for k in ("id", "name", "state", "address", "taxid")}
    if g.b is None:
        g.branch.update(name="All franchises",state="")
    g.manage = g.role in ("owner", "admin")
    g.sales = g.manage or g.role == "sales"
    g.ops = g.manage or g.role == "operations"


@app.teardown_request
def close(error):
    if "db" in g:
        g.db.close()


@app.after_request
def headers(r):
    if (request.method=="POST" and g.get("role")=="owner" and g.get("b")
        and r.location and r.location.startswith("/?tab=")):
        path,sep,fragment=r.location.partition("#")
        r.location=path+"&location="+str(g.b)+sep+fragment
    r.headers.update(
        {
            "Cache-Control": (
                "public, max-age=86400" if request.endpoint == "static"
                and r.status_code in (200, 304) else "no-store"
            ),
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'; object-src 'none'",
            "Referrer-Policy": "no-referrer",
        }
    )
    if request.endpoint == "dashboard" and request.args.get("tab") == "roasting":
        r.headers["Content-Security-Policy"] += "; img-src 'self' blob:"
    return r


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        ip = request.remote_addr
        now = int(time.time())
        run("delete from attempts where ts<?", (now - 600,))
        if one("select count(*) from attempts where ip=?", (ip,))[0] >= 12:
            abort(429)
        u = one(
            "select * from users where lower(name)=lower(?) and active=1",
            (request.form.get("name", ""),),
        )
        if u and check_password_hash(u["pass"], request.form.get("password", "")):
            session.clear()
            session.permanent = True
            session.update(uid=u["id"], ver=u["version"])
            if u["role"] in ("operations", "admin", "owner"):
                session["offer_notifications"] = True
            setup = u["role"] == "admin" and not billing_confirmed(u["b"])
            g.db.commit()
            return redirect("/billing-setup" if setup else "/")
        run("insert into attempts values(?,?)", (ip, now))
        g.db.commit()
        flash("Sign-in failed")
    return render_template("login.html")


@app.post("/logout")
def logout():
    run("update users set version=version+1 where id=?", (g.u["id"],))
    g.db.commit()
    session.clear()
    return redirect("/login")


def action(name, roles):
    def register(fn):
        @app.post("/do/" + name, endpoint="do_" + name)
        @wraps(fn)
        def handler():
            if g.role not in roles.split():
                abort(403)
            try:
                if request.form.get("scope") != str(g.b):
                    abort(409, "Franchise changed. Reload this page before continuing.")
                token = field("token")
                require(bool(re.fullmatch("[0-9a-f]{32}", token)), "Refresh the form")
                run("insert into requests(token) values(?)", (token,))
                result = fn()
                if name == "delete_franchise":
                    event("delete_franchise")
                elif name == "delete_id":
                    event("delete_id " + str(result["id"]))
                    result = result["name"]
                else:
                    event(name + " " + str(result or ""))
                g.db.commit()
                if name in ("delete_franchise", "delete_id"):
                    if name == "delete_franchise":
                        session.pop("operating_location", None)
                        g.b = None
                    flash(f"{result} removed from the active directory.")
                    return redirect("/?tab=team")
                if name == "change_password":
                    session["ver"] += 1
                if name == "direct_invoice" or (name == "order" and request.form.get("immediate") == "yes"):
                    flash(f"Invoice F{g.b}-INV-{result:06d} saved")
                    return redirect(f"/?tab=orders&view=invoices#i{result}")
                if name == "discard_roast":
                    flash(f"Batch #{result} discarded. No roasted stock was added.")
                    return redirect(f"/?tab=roasting#batch-{result}")
                flash(name.replace("_", " ").capitalize() + " saved")
                if name in ("start_roast", "rework", "complete_roast", "photos"):
                    return redirect(f"/?tab=roasting#batch-{result}")
                if name == "order":
                    return redirect(f"/?tab=orders&view=active#o{result}")
            except (ValueError, *DB_ERRORS) as exc:
                g.db.rollback()
                flash(
                    str(exc)
                    if isinstance(exc, ValueError)
                    else "Duplicate submission or conflicting record. Check existing records."
                )
            if name == "entry":
                invoice_id = request.form.get("id", 0, type=int)
                return redirect(f"/?tab=orders&view=payments#i{invoice_id}")
            if name in ("order", "direct_invoice") and request.form.get("tab") == "orders":
                return redirect("/?tab=orders&view=create")
            return redirect("/?tab=" + TABS.get(request.form.get("tab"), "overview"))

        return fn

    return register


ADMIN = "owner admin"
OPS = ADMIN + " operations"
SALES = ADMIN + " sales"


def settings_available():
    if not PG_URL:
        return True
    if "has_invoice_settings" not in g:
        g.has_invoice_settings = one("select to_regclass('saiko_v1.print_settings') is not null")[0]
    return g.has_invoice_settings


app.jinja_env.globals["settings_available"] = settings_available


def save_invoice_defaults(branch_id):
    from invoice_view import fields
    if "invoice_defaults" not in request.form:
        return
    require(settings_available(), "Invoice settings are unavailable")
    values = {key: request.form.get(key, "").strip() for key in fields}
    for key, value in values.items():
        limit = 1400 if key == "terms" else 300
        require(len(value) <= limit and "\x00" not in value, "Check " + fields[key])
    values["ifsc"] = values["ifsc"].upper()
    run("insert into print_settings(b,invoice,payload) values(?,0,?) on conflict(b,invoice) do update set payload=excluded.payload",
        (branch_id, json.dumps(values)))


def billing_confirmed(branch_id):
    return one("select 1 from events where b=? and action=? limit 1",
               (branch_id, "Billing setup completed")) is not None


@app.route("/billing-setup", methods=["GET", "POST"])
def billing_setup():
    if g.role != "admin":
        abort(403)
    if billing_confirmed(g.b):
        return redirect("/")
    if not settings_available():
        abort(503, "Invoice storage unavailable. Please contact the owner.")
    values = {**g.branch, **print_options({"id": 0})}
    error = None
    if request.method == "POST":
        if request.form.get("scope") != str(g.b):
            abort(409)
        values.update(request.form)
        try:
            name, state, address = (field(k) for k in ("name", "state", "address"))
            tax = field("taxid", True).upper()
            require(not tax or re.fullmatch("[0-9A-Z]{15}", tax),
                    "Enter a 15-character GSTIN or leave it blank if unregistered.")
            require(request.form.get("invoice_defaults") == "1", "Reload the setup form.")
            for key in ("holder", "bank", "branch"):
                require(request.form.get(key, "").strip(), "Complete all bank details.")
            require(re.fullmatch("[0-9A-Za-z-]+", field("account")),
                    "Check the account number and remove spaces.")
            require(re.fullmatch("[A-Z]{4}0[A-Z0-9]{6}", field("ifsc").upper()),
                    "Enter an 11-character IFSC with zero as the fifth character.")
            save_invoice_defaults(g.b)
            run("update branches set name=?,state=?,address=?,taxid=? where id=?",
                (name, state, address, tax, g.b))
            event("Billing setup completed")
            g.db.commit()
            flash("Billing details saved. Edit them anytime in Team.")
            return redirect("/")
        except (ValueError, *DB_ERRORS) as exc:
            g.db.rollback()
            error = str(exc) if isinstance(exc, ValueError) else "Check that the business name is unique."
    return render_template("billing_setup.html", values=values, error=error), 422 if error else 200


@action("branch", "owner")
def create_branch():
    branch_id = run(
        "insert into branches(name,state,address,taxid) values(?,?,?,?)",
        (field("name"), field("state"), field("address"), field("taxid", True)),
    ).lastrowid
    save_invoice_defaults(branch_id)
    return branch_id


@action("profile", ADMIN)
def profile():
    save_invoice_defaults(g.b)
    run(
        "update branches set name=?,state=?,address=?,taxid=? where id=?",
        (field("name"), field("state"), field("address"), field("taxid", True), g.b),
    )


ROLE_NAMES = {
    "owner": "Super admin",
    "admin": "Franchise admin",
    "sales": "Sales & accounts",
    "operations": "Operations",
}


def assignable():
    return ("admin", "sales", "operations") if g.role == "owner" else ("sales", "operations")


def managed_user():
    user = local("users", field("id"))
    if user["id"] == g.u["id"] or user["role"] not in assignable():
        abort(403)
    return user


def new_password():
    password = request.form.get("password", "")
    require(12 <= len(password) <= 240 and password.strip(), "Use 12–240 characters")
    return generate_password_hash(password)


@action("account", ADMIN)
def account():
    role = field("role")
    if (role=="owner") != (g.b is None):
        abort(403)
    if role not in assignable() and not (g.role == "owner" and role == "owner"):
        abort(403)
    name = field("name")
    run("insert into users(b,name,pass,role) values(?,?,?,?)", (g.b, name, new_password(), role))
    return f"{name} · {ROLE_NAMES[role]}"


@action("delete_id", ADMIN)
def delete_id():
    member = managed_user()
    require(request.form.get("held") == "yes", "Hold the delete button to confirm")
    run("""update users set active=0, version=version+1
           where id=? and b=? and role!='owner'""", (member["id"], g.b))
    return member


@action("delete_franchise", "owner")
def delete_franchise():
    if not g.b or field("id") != str(g.b):
        abort(403)
    require(request.form.get("held") == "yes", "Hold the delete button to confirm")
    run("""update users set active=0, version=version+1
           where b=? and role!='owner'""", (g.b,))
    return g.branch["name"]


@action("toggle", ADMIN)
def toggle():
    u = managed_user()
    run("update users set active=1-active, version=version+1 where id=?", (u["id"],))
    return ("disabled " if u["active"] else "enabled ") + u["name"]


@action("change_role", ADMIN)
def change_role():
    u = managed_user()
    role = field("role")
    if role not in assignable():
        abort(403)
    require(role != u["role"], "Choose a different role")
    run("update users set role=?, version=version+1 where id=?", (role, u["id"]))
    return f"{u['name']} · {ROLE_NAMES[u['role']]} → {ROLE_NAMES[role]}"


@action("reset_password", ADMIN)
def reset_password():
    u = managed_user()
    run("update users set pass=?, version=version+1 where id=?", (new_password(), u["id"]))
    return u["name"]


@action("change_password", ADMIN + " sales operations")
def change_password():
    u = one("select pass from users where id=?", (g.u["id"],))
    current = request.form.get("current", "")
    require(check_password_hash(u["pass"], current), "Incorrect current password")
    require(request.form.get("password") != current, "Choose a new password")
    run("update users set pass=?, version=version+1 where id=?", (new_password(), g.u["id"]))




@action("customer", SALES)
def customer():
    return create_customer(field("name"), field("phone"), field("address"))


def create_customer(name, raw_phone, address):
    phone = re.sub(r"[ ()+-]", "", raw_phone)
    require(not raw_phone or bool(re.fullmatch("[0-9]{7,15}", phone)), "Check phone number")
    if len(phone) == 12 and phone.startswith("91"):
        phone = phone[2:]
    if phone and one("select 1 from customers where b=? and phone=?", (g.b, phone)):
        require(
            request.form.get("shared") == "yes",
            "Phone already registered. Reuse the customer or confirm a shared phone.",
        )
    require(
        not one(
            "select 1 from customers where b=? and phone=? and lower(name)=lower(?)",
            (g.b, phone, name),
        ),
        "Use existing customer ID",
    )
    return run(
        "insert into customers(b,name,phone,address,taxid) values(?,?,?,?,?)",
        (g.b, name, phone, address, field("taxid", True)),
    ).lastrowid


@action("product", ADMIN)
def product():
    kind = field("kind")
    require(
        kind in ("green", "roasted", "instant", "decoction", "herbal", "other"),
        "Check type",
    )
    return run(
        "insert into products(b,name,kind,unit,price,minimum) values(?,?,?,?,?,?)",
        (
            g.b,
            field("name"),
            kind,
            field("unit"),
            amount("price", True),
            number(field("minimum"), 1000, True),
        ),
    ).lastrowid


def move(pid, delta, reason, b=None):
    b = b or g.b
    require(
        run(
            "update products set stock=stock+? where id=? and b=? and stock+?>=held",
            (delta, pid, b, delta),
        ).rowcount,
        "Not enough unreserved stock",
    )
    run(
        "insert into movements(b,product,qty,reason,actor) values(?,?,?,?,?)",
        (b, pid, delta, reason, g.u["name"]),
    )


@action("blend", OPS)
def blend():
    dest = local("products", field("id"))
    n = qty()
    recipe = blend_components(dest["name"], Decimal(n) / 1000)
    require(
        recipe and dest["kind"] == "roasted" and dest["unit"] == "kg",
        "Choose a mapped roasted blend in kg",
    )
    ref = secrets.token_hex(6)
    for name, part in recipe.items():
        source = one(
            "select id from products where lower(name)=lower(?) and kind='roasted' and unit='kg' and b=?",
            (name, g.b),
        )
        require(source, "Missing source " + name)
        move(source[0], -int(part * 1000), "Blend input " + ref)
    move(dest["id"], n, "Blend output " + ref)
    reserve(g.b)
    return ref


def reserve(b, priority=None):
    for line in rows(
        """select l.*,p.stock,p.held from lines l join orders o on o.id=l.ord join products p on p.id=l.product
 where o.b=? and p.b=? and o.stage='waiting' and l.reserved<l.qty order by case when l.ord=? then 0 else 1 end,l.id""",
        (b, b, priority),
    ):
        p = one("select * from products where id=?", (line["product"],))
        take = min(line["qty"] - line["reserved"], p["stock"] - p["held"])
        run("update products set held=held+? where id=?", (take, p["id"]))
        run("update lines set reserved=reserved+? where id=?", (take, line["id"]))
    run(
        """update orders set stage='ready' where b=? and stage='waiting' and not exists
 (select 1 from lines where ord=orders.id and reserved<qty)""",
        (b,),
    )


@action("stock", OPS)
def stock():
    p = local("products", field("id"))
    kind = field("kind")
    require(kind in ("receive", "waste", "count"), "Check movement")
    n = number(field("qty"), 1000, kind == "count")
    if kind == "count" and not g.manage:
        abort(403)
    move(
        p["id"],
        n - p["stock"] if kind == "count" else (-n if kind == "waste" else n),
        kind + " " + field("reason"),
    )
    reserve(g.b)
    return p["id"]


@action("purchase", ADMIN)
def purchase():
    p = local("products", field("id"))
    return run(
        "insert into purchases(b,supplier,product,qty,cost) values(?,?,?,?,?)",
        (g.b, field("supplier"), p["id"], qty(), amount()),
    ).lastrowid


@action("receive", OPS)
def receive():
    po = local("purchases", field("id"))
    require(not po["received"], "Already received")
    move(po["product"], po["qty"], "PO " + str(po["id"]))
    run("update purchases set received=1 where id=?", (po["id"],))
    reserve(g.b)
    return po["id"]


@action("transfer", "owner")
def transfer():
    p = local("products", field("id"))
    dest = one(
        f"select * from products where b=? and lower(name)=lower(?) and unit=? and kind=? and b not in ({REMOVED_BRANCHES})",
        (field("to"), p["name"], p["unit"], p["kind"]),
    )
    require(dest and dest["b"] != g.b, "Create matching product at destination first")
    n = qty()
    move(p["id"], -n, "Transfer to " + str(dest["b"]))
    move(dest["id"], n, "Transfer from " + str(g.b), dest["b"])
    reserve(dest["b"])
    return p["id"]


def resolve_customer():
    # The write lock is already held. Recheck stale browser suggestions here.
    selected = field("customer", True)
    if request.endpoint == "do_order" and "customer_name" not in request.form:
        return local("customers", field("customer"))
    require(field("franchise") == str(g.b), "Franchise changed. Refresh and try again.")
    name = " ".join(field("customer_name").split())
    matches = [
        row["id"] for row in rows("select id,name from customers where b=?", (g.b,))
        if " ".join(row["name"].split()).casefold() == name.casefold()
    ]
    if selected and selected != "new":
        require(selected in {str(i) for i in matches}, "Check the selected customer")
        return local("customers", selected)
    phone = field("phone", True)
    if matches:
        if selected != "new":
            require(len(matches) == 1, "Select the matching customer ID")
            existing = local("customers", matches[0])
            require(not phone and not field("address", True) and not field("taxid", True),
                    "Customer already exists. Refresh and select their ID.")
            return existing
        require(phone, "Enter a distinct phone number for this customer")
    cid = create_customer(name, phone, field("address", True))
    return local("customers", cid)


@action("order", SALES)
def order():
    if request.form.get("immediate") == "yes":
        return direct_invoice()
    oid = create_order(resolve_customer())
    if "due" in request.form:
        due = date.fromisoformat(field("due"))
        require(due >= date.today(), "Due date is in the past")
        discount, rate = amount("discount", True), amount("rate", True)
        totals(lines(oid), discount, rate)
        run("insert into order_terms(ord,due,discount,taxrate) values(?,?,?,?)",
            (oid, due.isoformat(), discount, rate))
    return oid


def create_order(c):
    items = request.form.getlist("product")
    require(0 < len(items) <= 100, "Select up to 100 products")
    oid = run(
        "insert into orders(b,customer,stage) values(?,?,'waiting')", (g.b, c["id"])
    ).lastrowid
    for pid, q, price in zip(
        items, request.form.getlist("qty"), request.form.getlist("price"), strict=True
    ):
        if not pid:
            continue
        p = local("products", pid)
        rate = number(price) if price else p["price"]
        n = number(q, 1000)
        require(
            rate > 0 and 500 <= rate * n <= 10**16, "Check quantity and selling price"
        )
        run(
            "insert into lines(ord,product,qty,price) values(?,?,?,?)",
            (oid, p["id"], n, rate),
        )
    require(one("select 1 from lines where ord=?", (oid,)), "Add an item")
    reserve(g.b)
    return oid


def lines(oid):
    return rows(
        "select l.*,p.name,p.unit from lines l join products p on p.id=l.product where ord=? and p.b=?",
        (oid, g.b),
    )


@action("start_roast", OPS)
def start():
    raw = local("products", field("src"))
    dest = local("products", field("dest"))
    require(
        raw["kind"] == "green"
        and dest["kind"] == "roasted"
        and raw["unit"] == dest["unit"],
        "Select green and roasted stock in the same units",
    )
    oid = field("ord", True) or None
    if oid:
        o = local("orders", oid)
        require(
            o["stage"] == "waiting"
            and one(
                "select 1 from lines where ord=? and product=? and reserved<qty",
                (oid, dest["id"]),
            ),
            "Choose a waiting order needing this product",
        )
    require(
        not blend_components(dest["name"], Decimal(1)),
        "Use the blend tool for mixed products",
    )
    n = qty()
    bid = run(
        "insert into batches(b,ord,src,dest,input,start,operator,status) values(?,?,?,?,?,?,?,'roasting')",
        (g.b, oid, raw["id"], dest["id"], n, int(time.time()), g.u["id"]),
    ).lastrowid
    move(raw["id"], -n, "Roast input #" + str(bid))
    return bid


@app.template_filter("roast_output")
def roast_output(weight):
    # Inventory uses thousandths. Round half up to hundredths as in the
    # original conversion, retaining precision for three-decimal inputs.
    step = 1 if weight % 10 else 10
    return ((weight * 85 + 50 * step) // (100 * step)) * step


@action("discard_roast", OPS)
def discard_roast():
    batch = local("batches", field("id"))
    require(request.form.get("held") == "yes", "Hold for 2 seconds to discard")
    require(batch["status"] == "roasting", "Batch is no longer roasting")
    # The input was consumed at start. Never credit it back or create output.
    note = "Discarded by " + g.u["name"]
    if batch["reason"]:
        note = batch["reason"] + " · " + note
    run("""update batches set finish=?,output=0,status='discarded',reason=?
           where id=? and b=? and status='roasting'""",
        (int(time.time()), note, batch["id"], g.b))
    return batch["id"]


@action("complete_roast", OPS)
def complete():
    batch = local("batches", field("id"))
    require(batch["status"] == "roasting", "Batch not active")
    n = roast_output(batch["input"])
    run(
        "update batches set finish=?,output=?,status='review' where id=?",
        (int(time.time()), n, batch["id"]),
    )
    return batch["id"]


@action("photos", OPS)
def photos():
    from PIL import Image, ImageOps, UnidentifiedImageError

    batch = local("batches", field("id"))
    require(batch["status"] == "review", "Complete roasting before uploading")
    files = [f for f in request.files.getlist("images") if f.filename]
    require(
        0
        < len(files)
        <= 6 - one("select count(*) from photos where batch=?", (batch["id"],))[0],
        "Up to 6 photos per batch",
    )
    for file in files:
        try:
            with Image.open(file.stream, formats=["JPEG", "PNG", "WEBP"]) as im:
                require(im.width * im.height <= 20000000, "Image too large")
                im.thumbnail((1600, 1600))
                out = io.BytesIO()
                ImageOps.exif_transpose(im).convert("RGB").save(out, "JPEG", quality=88)
        except (
            UnidentifiedImageError,
            OSError,
            Image.DecompressionBombError,
            SyntaxError,
        ):
            raise ValueError("Invalid image") from None
        run(
            "insert into photos(b,batch,image) values(?,?,?)",
            (g.b, batch["id"], out.getvalue()),
        )
    return batch["id"]


@app.get("/photo/<int:id>")
def photo(id):
    if not g.ops:
        abort(403)
    r = one("select image from photos where b=? and id=?", (g.b, id)) or abort(404)
    return send_file(io.BytesIO(r[0]), mimetype="image/jpeg")


@action("verify", OPS)
def verify():
    batch = local("batches", field("id"))
    require(batch["status"] == "review", "Batch not pending")
    require(batch["operator"] != g.u["id"], "A second person must verify")
    status = field("status")
    require(status in ("approved", "rework", "rejected"), "Invalid outcome")
    reason = field("reason", status == "approved")
    if status == "approved":
        move(batch["dest"], batch["output"], "Approved batch #" + str(batch["id"]))
        reserve(g.b, batch["ord"])
    run(
        "update batches set status=?,reason=?,reviewer=? where id=?",
        (status, reason, g.u["id"], batch["id"]),
    )
    return batch["id"]


@action("rework", OPS)
def rework():
    b = local("batches", field("id"))
    require(b["status"] == "rework", "Batch not awaiting rework")
    run("update batches set status='reprocessed' where id=?", (b["id"],))
    return run(
        """insert into batches(b,ord,src,dest,input,start,operator,status,reason)
 values(?,?,?,?,?,?,?,'roasting',?)""",
        (
            g.b,
            b["ord"],
            b["src"],
            b["dest"],
            b["output"],
            int(time.time()),
            g.u["id"],
            "Rework of " + str(b["id"]),
        ),
    ).lastrowid


def settle(oid):
    inv = one("select * from balances where ord=? and b=?", (oid, g.b))
    if inv:
        run(
            "update orders set stage=? where id=? and stage in ('delivered','closed')",
            ("delivered" if inv["due_now"] else "closed", oid),
        )


@action("advance", OPS)
def advance():
    o = local("orders", field("id"))
    oid = o["id"]
    target = field("target")
    if target == "packed":
        require(
            not one(
                "select 1 from batches where ord=? and status in ('roasting','review','rework')",
                (oid,),
            ),
            "Finish linked batches first",
        )
    require(
        {"ready": "packed", "invoiced": "dispatched", "dispatched": "delivered"}.get(
            o["stage"]
        )
        == target,
        "Refresh order status",
    )
    if target == "packed" and one("select 1 from invoices where ord=? and b=?", (oid, g.b)):
        target = "invoiced"
    if target == "dispatched":
        for line in lines(oid):
            require(line["reserved"] == line["qty"], "Stock missing")
            run(
                "update products set held=held-? where id=?",
                (line["qty"], line["product"]),
            )
            move(line["product"], -line["qty"], "Dispatch #" + str(oid))
        run("update lines set reserved=0 where ord=?", (oid,))
        run("update orders set tracking=? where id=?", (field("tracking"), oid))
    if target == "delivered":
        run(
            "update orders set proof=?,delivered=CURRENT_TIMESTAMP where id=?",
            (field("proof"), oid),
        )
    run("update orders set stage=? where id=?", (target, oid))
    settle(oid)
    return oid


@action("delivery_issue", OPS)
def delivery_issue():
    o = local("orders", field("id"))
    require(o["stage"] == "dispatched", "Must be in transit")
    run(
        "insert into exceptions(b,ord,reason) values(?,?,?)",
        (g.b, o["id"], field("reason")),
    )
    return o["id"]


@action("return_item", ADMIN)
def return_item():
    o = local("orders", field("id"))
    require(o["stage"] in ("delivered", "closed"), "Order must be delivered")
    l = one(
        "select * from lines where ord=? and id=?", (o["id"], field("line"))
    ) or abort(404)
    returned = one("select coalesce(sum(qty),0) from returns where line=?", (l["id"],))[
        0
    ]
    n = qty()
    require(n + returned <= l["qty"], "Return exceeds delivered quantity")
    disposition = field("disposition")
    require(disposition in ("restock", "discard"), "Invalid disposition")
    run(
        "insert into returns(b,line,qty,reason,disposition) values(?,?,?,?,?)",
        (g.b, l["id"], n, field("reason"), disposition),
    )
    if disposition == "restock":
        move(l["product"], n, "Return #" + str(o["id"]))
        reserve(g.b)
    return o["id"]


@action("cancel", SALES)
def cancel():
    o = local("orders", field("id"))
    require(
        o["stage"] in ("waiting", "ready", "packed")
        and not one("select 1 from invoices where ord=? and b=?", (o["id"], g.b)),
        "Only unbilled orders can be cancelled",
    )
    for l in lines(o["id"]):
        run("update products set held=held-? where id=?", (l["reserved"], l["product"]))
    run("update lines set reserved=0 where ord=?", (o["id"],))
    run("update orders set stage='cancelled' where id=?", (o["id"],))
    reserve(g.b)
    return o["id"]


def totals(items, discount, rate):
    net = sum((l["price"] * l["qty"] + 500) // 1000 for l in items)
    require(0 <= discount <= net and 0 <= rate <= 10000, "Check discount or tax")
    tax = ((net - discount) * rate + 5000) // 10000
    return net, tax, net - discount + tax


@action("invoice", SALES)
def invoice():
    o = local("orders", field("id"))
    require(o["stage"] == "packed", "Pack before billing")
    return issue_invoice(o)


@action("direct_invoice", SALES)
def direct_invoice():
    # Share the order reservation logic and the transaction with customer creation.
    o = local("orders", create_order(resolve_customer()))
    require(o["stage"] == "ready", "Insufficient stock. Use Orders to queue production.")
    return issue_invoice(o)


def issue_invoice(o):
    c = local("customers", o["customer"])
    due = date.fromisoformat(field("due"))
    require(due >= date.today(), "Due date is in the past")
    rate = amount("rate", True)
    discount = amount("discount", True)
    items = list(map(dict, lines(o["id"])))
    net, tax, total = totals(items, discount, rate)
    snapshot = json.dumps(dict(seller=dict(g.branch), buyer=dict(c), items=items))
    iid = run(
        """insert into invoices(b,ord,issued,due,net,discount,taxrate,tax,total,details)
 values(?,?,?,?,?,?,?,?,?,?)""",
        (
            g.b,
            o["id"],
            date.today().isoformat(),
            due.isoformat(),
            net,
            discount,
            rate,
            tax,
            total,
            snapshot,
        ),
    ).lastrowid
    if settings_available():
        run("insert into print_settings(b,invoice,payload) select b,?,payload from print_settings where b=? and invoice=0",(iid,g.b))
    # Direct invoices still require operations to confirm packing before dispatch.
    if o["stage"] == "packed":
        run("update orders set stage='invoiced' where id=?", (o["id"],))
    return iid


@action("entry", SALES)
def entry():
    inv = local("balances", field("id"))
    kind = field("kind")
    if kind != "payment" and not g.manage:
        abort(403)
    n = amount()
    limits = {
        "payment": inv["due_now"],
        "credit": inv["total"] - inv["credited"],
        "refund": -inv["due_now"],
    }
    require(n <= limits.get(kind, 0), "Check balance or credit limit")
    eid = run(
        "insert into entries(b,invoice,kind,amount,ref) values(?,?,?,?,?)",
        (g.b, inv["id"], kind, n, field("ref")),
    ).lastrowid
    settle(inv["ord"])
    return eid


def print_options(inv):
    if not settings_available():
        return {}
    row=one("select payload from print_settings where b=? and invoice=?",(g.b,inv['id']))
    return json.loads(row['payload']) if row else {}

@app.route("/invoices/<int:id>/print", methods=['GET','POST'])
def print_invoice(id):
    from invoice_view import fields,specific,view,terms
    if not g.sales: abort(403)
    inv=local("balances",id)
    opts=print_options(inv)
    extra=dict(specific)
    data=json.loads(inv['details'])
    if data['buyer'].get('taxid'): extra.pop('gst')
    for i,line in enumerate(data['items']): extra['hsn'+str(i)]='HSN · '+line['name']
    if request.method=='POST':
        if not g.manage or not settings_available(): abort(403)
        opts={k:request.form.get(k,'').strip() for k in [*fields,*extra,'tax']}
        if opts['tax'] not in ('Tax','IGST','CGST + SGST','CGST + UTGST') or any(len(v)>(1400 if k=='terms' else 300) for k,v in opts.items()): abort(400)
        def save(key,payload):
            run("insert into print_settings(b,invoice,payload) values(?,?,?) on conflict(b,invoice) do update set payload=excluded.payload",(g.b,key,json.dumps(payload)))
        save(id,opts)
        if request.form.get('reuse'): save(0,{k:opts[k] for k in fields})
        g.db.commit()
        return redirect(f'/invoices/{id}/print')
    return render_template('print_invoice.html',inv=inv,v=view(inv,opts),opts=opts,fields=fields,extra=extra,terms=terms)

@app.get("/pdf/<int:id>")
@app.get("/pdf/<int:id>/<int:entry_id>")
def pdf(id, entry_id=None):
    from documents import document

    if not g.sales:
        abort(403)
    inv = local("balances", id)
    e = local("entries", entry_id) if entry_id else None
    if e and e["invoice"] != id:
        abort(404)
    return send_file(
        document(inv, e, print_options(inv) if not e else {}),
        mimetype="application/pdf",
        download_name=f"Saiko-{g.b}-{id}-{entry_id or 'invoice'}.pdf",
    )


@app.get("/archive/<int:id>")
def archive_file(id):
    if not g.sales:
        abort(403)
    r = local("archive", id)
    return send_file(
        io.BytesIO(r["payload"].encode()),
        mimetype="application/json",
        as_attachment=True,
        download_name=f"legacy-{id}.json",
    )


TABS = {
    s: s
    for s in "overview orders inventory roasting billing reports team account".split()
}


def active_roasts(location):
    return rows(f"""
            select id,b,start from batches where operator=:uid and status='roasting'
              and (:loc is null or b=:loc) and b not in ({REMOVED_BRANCHES})
            order by start desc,id desc
        """, dict(uid=g.u["id"],loc=location))


@app.get("/api/roasts/active")
def roast_snapshot():
    if not g.ops:
        abort(403)
    active = active_roasts(None if g.role == "owner" else g.b)
    return {"user": str(g.u["id"]), "now": int(time.time()),
            "running": {str(r["id"]): r["start"] for r in active}}


@app.get("/")
def dashboard():
    if request.args.get("tab") == "customers":
        return redirect("/?tab=billing")
    tab = request.args.get("tab", "overview")
    if tab not in TABS:
        abort(404)
    if tab == "overview" and g.ops:
        g.offer_notifications = session.pop("offer_notifications", False)
    sales_home = g.role == 'owner' and tab == 'overview' and request.args.get('view') != 'work'
    if sales_home:
        tab = 'reports'
    view = ""
    if tab in ("orders", "billing"):
        view = "invoices" if tab == "billing" else request.args.get("view", "active")
        if request.args.get("repeat") and tab == "orders":
            view = "create"
        if view not in ("create", "active", "invoices", "payments", "history", "deliveries"):
            abort(404)
        if view in ("invoices", "payments", "create") and not g.sales:
            abort(403)
        tab = "billing" if view in ("invoices", "payments") else "orders"
    if (
        (tab in ("billing", "reports") and not g.sales)
        or (tab == "roasting" and not g.ops)
        or (tab == "team" and not g.manage)
    ):
        abort(403)

    today = date.today().isoformat()
    audit = tab == "inventory" and request.args.get("view") == "history"
    delivery = tab == "orders" and request.args.get("view") == "deliveries"
    queries = {}
    context = dict(roast_now=int(time.time()), sales_home=sales_home,view=view, tab=tab, today=today, branches=[], bills=[], products=[], orders=[])

    def read(key, sql, args=None):
        queries[key] = (sql, (g.b,) if args is None else args)

    if g.role == "owner":
        read("branches", f"select id,name,state from branches where id not in ({REMOVED_BRANCHES}) order by id", ())
    alert_location = g.b
    if tab=="reports" and g.role=="owner" and request.args.get("scope","all")!="all":
        alert_location=request.args.get("scope")
    context["notices"]=rows(f"""
        with alerts as (
            select b, count(*) low, 0 late, 0 running, 0 review, 0 rework, 0 started, 0 batchid from products
            where stock-held<=minimum and (:loc is null or b=:loc) group by b
            union all
            select b, 0, count(*), 0, 0, 0, 0, 0 from balances
            where :sales and due<:today and due_now>0 and (:loc is null or b=:loc) group by b
            union all
            select b, 0, 0,
                sum(case when status='roasting' then 1 else 0 end),
                sum(case when status='review' then 1 else 0 end),
                sum(case when status='rework' then 1 else 0 end),
                max(case when status='roasting' then start else 0 end),
                max(case when status='roasting' then id else 0 end)
            from batches where :ops and (:loc is null or b=:loc)
              and status in ('roasting','review','rework') group by b
        )
        select branches.id, branches.name, sum(low) low, sum(late) late,
               sum(running) running, sum(review) review, sum(rework) rework,
               max(started) started, max(batchid) batchid
        from alerts join branches on branches.id=alerts.b and branches.id not in ({REMOVED_BRANCHES})
        group by branches.id order by branches.name
    """,dict(loc=alert_location,sales=g.sales,ops=g.ops,today=today))
    if g.ops and tab != "roasting" and any(n["running"] for n in context["notices"]):
        context["my_timers"] = active_roasts(alert_location)
    if tab == "account":
        return render_template("desk.html",roles=ROLE_NAMES,compare=g.b is None,**context)
    key = view or ("movements" if audit else tab)
    metrics = {
        "active": ("orders", "stage not in ('cancelled','closed','delivered')",
                   [("Active orders","count(*)"),("Waiting","sum(case when stage='waiting' then 1 else 0 end)"),("Ready","sum(case when stage='ready' then 1 else 0 end)"),("Packed","sum(case when stage='packed' then 1 else 0 end)")]),
        "deliveries": ("orders","stage in ('invoiced','dispatched','delivered','closed')",
                   [("Deliveries","count(*)"),("Invoiced","sum(case when stage='invoiced' then 1 else 0 end)"),("In transit","sum(case when stage='dispatched' then 1 else 0 end)"),("Delivered","sum(case when stage in ('delivered','closed') then 1 else 0 end)")]),
        "history": ("orders","stage in ('delivered','closed','cancelled')",
                   [("Past orders","count(*)"),("Delivered","sum(case when stage='delivered' then 1 else 0 end)"),("Closed","sum(case when stage='closed' then 1 else 0 end)"),("Cancelled","sum(case when stage='cancelled' then 1 else 0 end)")]),
        "roasting": ("batches","1=1",[("Batches","count(*)"),("Roasting","sum(case when status='roasting' then 1 else 0 end)"),("In review","sum(case when status='review' then 1 else 0 end)"),("Approved","sum(case when status='approved' then 1 else 0 end)")]),
        "team": ("users","role!='owner'",[("Active members","sum(case when active=1 then 1 else 0 end)"),("Admins","sum(case when active=1 and role='admin' then 1 else 0 end)"),("Sales","sum(case when active=1 and role='sales' then 1 else 0 end)"),("Operations","sum(case when active=1 and role='operations' then 1 else 0 end)")]),
    }
    metrics["payments"] = metrics["invoices"] = ("balances","1=1",
        [("Invoices issued","count(*)"),("Net collected","sum(total-credited-due_now)"),("Outstanding","sum(case when due_now>0 then due_now else 0 end)"),("Overdue","sum(case when due<:today then case when due_now>0 then due_now else 0 end else 0 end)")])
    compare = g.role=="owner" and g.b is None and tab!="reports"
    context.update(compare=compare, comparable=True)
    if compare:
        metrics["inventory"]=("products","1=1",[("Catalogue items","count(*)"),("Above threshold","sum(case when stock-held>minimum then 1 else 0 end)"),("Low stock","sum(case when stock-held<=minimum then 1 else 0 end)"),("Out of stock","sum(case when stock-held=0 then 1 else 0 end)")])
        metrics["movements"]=("movements","1=1",[("Movements","count(*)"),("Increases","sum(case when qty>0 then 1 else 0 end)"),("Decreases","sum(case when qty<0 then 1 else 0 end)"),("Items affected","count(distinct product)")])
        metrics["overview"]=metrics["active"]
        metrics["create"]=metrics["active"]
        if tab=="team":
            context["owners"]=rows("select name from users where role='owner' and active=1 order by name")
    if g.sales and key in metrics:
        table,condition,fields=metrics[key]
        # Only fixed expressions from the definitions above enter this query.
        columns=", ".join(f"{expr} as n{i}" for i,(_,expr) in enumerate(fields))
        query=f"select b,{columns} from {table} where {condition}"
        if compare:
            query+=f" and b not in ({REMOVED_BRANCHES})"
        else:
            query+=" and b=:branch"
        grouped={r["b"]:r for r in rows(query+" group by b",dict(today=today,branch=g.b))}
        context.update(labels=[v[0] for v in fields],money_cards=tab=="billing",
                       figures=[sum(r[f"n{i}"] or 0 for r in grouped.values()) for i in range(4)])
        if compare:
            locations=rows(f"select id,name,state from branches where id not in ({REMOVED_BRANCHES}) order by id")
            context.update(branches=locations,comparison=[(b,[grouped[b["id"]][f"n{i}"] or 0 for i in range(4)] if b["id"] in grouped else [0]*4) for b in locations])
            return render_template("desk.html",roles=ROLE_NAMES,assignable=assignable(),**context)
    if (tab in ("overview", "inventory", "roasting") and not audit) or view == "create":
        if g.sales or tab != "overview":
            read("products", "select * from products where b=? order by name" if g.sales else
                 "select id,name,kind,unit,stock,held,minimum from products where b=? order by name")
    if tab in ("overview", "orders", "roasting", "inventory") and not audit and view != "create":
        condition = ""
        if tab in ("inventory", "roasting"):
            condition = " and o.stage='waiting'"
        elif view == "history":
            condition = " and o.stage in ('closed','cancelled','delivered')"
        elif view == "active" and not request.args.get("stage"):
            condition = " and o.stage not in ('closed','cancelled','delivered')"
        elif delivery:
            condition = " and o.stage in ('invoiced','dispatched','delivered','closed')"
        if not g.sales:
            if tab == "overview":
                condition = " and o.stage in ('waiting','ready','invoiced','dispatched')"
            read("orders", """select o.*,c.name from orders o join customers c on c.id=o.customer
                 where o.b=?""" + condition + (" order by o.id" if tab=="overview" else " order by o.id desc"))
        else:
            read("orders", """select o.*,c.name,t.due as planned_due,t.discount as planned_discount,
             t.taxrate as planned_rate,exists(select 1 from invoices i where i.ord=o.id) as billed
             from orders o left join order_terms t on t.ord=o.id join customers c
             on c.id=o.customer where o.b=?""" + condition + " order by o.id desc")
    if g.sales:
        if tab in ("overview", "billing", "orders"):
            read("bills", """select i.id,i.ord,i.issued,i.due,i.total,i.due_now,i.credited,c.name,o.customer
                 from balances i join orders o on i.ord=o.id join customers c on o.customer=c.id
                 where i.b=? order by i.id desc""")
    if tab == "orders":
        read("items", ("select l.*,p.name,p.unit" if g.sales else
             "select l.id,l.ord,l.product,l.qty,l.reserved,p.name,p.unit") + """ from lines l join products p
             on p.id=l.product where p.b=? order by l.id""")
        if view == "active":
            read("production", """select id,ord,status from batches where b=? and ord is not null
                 and status in ('roasting','review','rework') order by id desc""")
        read("issues", "select * from exceptions where b=?")
        read("returns", """select r.*,l.ord,p.name from returns r join lines l
             on r.line=l.id join products p on p.id=l.product where r.b=?""")
    if tab == "overview" and g.role == "operations":
        context["shift_date"] = date.fromisoformat(today).strftime("%A, %d %B %Y")
        read("shift_stock", """select name,stock-held free,unit from products
            where b=? and stock-held<=minimum order by stock-held<=0 desc,name limit 6""")
        read("shift_batches", """select r.id,r.status,p.name from batches r
            join products p on p.id=r.dest and p.b=r.b
            where r.b=? and (r.status in ('roasting','rework') or
            (r.status='review' and r.operator!=?)) order by r.id""",(g.b,g.u['id']))
    elif tab == "overview" and g.ops:
        read("reviews", "select id,operator from batches where b=? and status='review'")
    if tab == "team":
        context["defaults"] = print_options({"id": 0})
        if g.role == "owner":
            read("owners", "select name from users where role='owner' and active=1 order by name", ())
            read("network", f"""select b.id,b.name,b.state,
                (select count(*) from users where users.b=b.id and role='admin' and active=1) admins,
                (select count(*) from users where users.b=b.id and role in ('sales','operations') and active=1) staff,
                (select count(*) from orders where orders.b=b.id and stage not in ('cancelled','closed','delivered')) pending,
                (select count(*) from products where products.b=b.id and stock-held<=minimum) low_stock
                from branches b where b.id not in ({REMOVED_BRANCHES}) order by b.state,b.name""", ())
        read("users", f"""select id,name,role,active from users where b=? and role!='owner' and {VISIBLE_LOGIN}
             order by case when role='admin' then 0 else 1 end,active desc,name""")
        read("events", "select * from events where b=? order by id desc limit 100")
    if tab == "inventory":
        read("moves", """select m.*,p.name from movements m join products p
             on m.product=p.id where m.b=? order by m.id desc limit 200""")
        if g.ops and not audit:
            read("purchases", """select po.id,po.supplier,po.qty,po.received,p.name from purchases po join products p
                 on po.product=p.id where po.b=? and po.received=0 order by po.id desc""")
    if tab == "roasting":
        context["roast_now"] = int(time.time())
        read("batches", """select r.*,p.name,p.unit,s.name raw,u.name staff from batches r
             join products p on r.dest=p.id join products s on r.src=s.id
             join users u on u.id=r.operator where r.b=? order by r.id desc""")
        read("photos", "select id,batch from photos where b=?")
    if view == "create":
        read("customers", "select id,name,phone,address,taxid from customers where b=? order by name")
    if view == "payments":
        read("entries", "select * from entries where b=? order by id desc")
    if view == "history" and g.sales:
        if PG_URL:
            # Never send complete historical invoice payloads on list pages.
            read("archive", """select id,source_id as source,customer,invoice as number,status,
                doc->'saiko_customer_id' as customer_id,
                json_build_object('date',bill->'date','status',bill->'status',
                    'total',bill->'total','balance',bill->'balance','currency_code',bill->'currency_code',
                    'line_items',bill->'line_items') as bill
                from (select id,source_id,customer,invoice,status,doc,doc->'external_payload' bill
                      from (select id,source_id,customer,invoice,status,payload::jsonb doc
                            from archive where b=? offset 0) docs offset 0) invoices
                order by source_id desc""")
        else:
            read("history", "select * from archive where b=? order by source_id desc")
    stock_page = g.role == "owner" and tab == "inventory" and not audit
    if tab == "reports" or stock_page:
        days = request.args.get("days", 30, type=int)
        if days not in (7, 30, 90, 182, 365):
            abort(400)
        context["days"] = days
        since = (date.today() - timedelta(days=days - 1)).isoformat()
        scope = request.args.get("scope", "all" if g.role == "owner" else str(g.b))
        if stock_page:
            scope = str(g.b)
        if g.role != "owner" and scope != str(g.b):
            abort(403)
        if scope != "all" and not re.fullmatch(r"[1-9][0-9]{0,17}", scope):
            abort(400)
        selected = None if scope == "all" else int(scope)
        context.update(scope=selected, since=since)
        if sales_home:
            read("trend", f"""select issued,sum(total-credited) amount from balances
                 where issued between ? and ? and (? is null or b=?) and b not in ({REMOVED_BRANCHES}) group by issued order by issued""",
                 (since,today,selected,selected))
        else:
            read("report", f"""select b.name location,p.name,p.unit,sum(l.qty) sold,
             sum((l.price*l.qty+500)/1000) gross,p.stock,p.held
             from lines l join orders o on o.id=l.ord join products p on l.product=p.id and p.b=o.b
             join branches b on b.id=o.b and b.id not in ({REMOVED_BRANCHES})
             where (? is null or o.b=?) and o.stage in ('delivered','closed')
             and o.delivered>=? and o.delivered<? group by b.id,p.id order by gross desc""",
             (selected,selected,since,(date.today()+timedelta(days=1)).isoformat()))
        if not stock_page:
            read("summary", f"""with scoped as (
             select b, total-credited sales,due_now,credited,issued>=? current_period
             from balances where issued between ? and ? and (? is null or b=?))
             select b.id,b.name,b.state,count(case when i.current_period then 1 end) count,
             sum(case when i.current_period then sales else 0 end) sales,
             sum(case when not i.current_period then sales else 0 end) previous,
             sum(case when i.current_period then credited else 0 end) credits,
             sum(case when i.current_period then sales-due_now else 0 end) collected,
             sum(case when i.current_period and due_now>0 then due_now else 0 end) outstanding,
             sum(case when i.current_period and due_now<0 then -due_now else 0 end) refundable
             from branches b left join scoped i on i.b=b.id
             where b.id not in ({REMOVED_BRANCHES}) and (? is null or b.id=?) group by b.id order by sales desc,b.id""",
             (since,(date.today()-timedelta(days=2*days-1)).isoformat(),today,
              selected,selected,selected,selected))

    if PG_URL:
        context.update(g.db.page(queries))
    else:
        for key, (sql, args) in queries.items():
            context[key] = rows(sql, args)
        if "history" in context:
            context["archive"] = []
            for row in context.pop("history"):
                record = json.loads(row["payload"])
                invoice = record.get("external_payload")
                context["archive"].append(dict(
                    id=row["id"], source=row["source_id"], customer=row["customer"],
                    number=row["invoice"], status=row["status"],
                    customer_id=record.get("saiko_customer_id"),
                    bill=invoice if isinstance(invoice, dict) else {},
                ))
    if tab == "reports":
        if not context["summary"] and selected is not None:
            abort(404)
        context["totals"] = {key: sum(r[key] for r in context["summary"])
                             for key in ("sales","count","previous","credits","collected","outstanding","refundable")}
    if sales_home:
        start = date.fromisoformat(since)
        step = (days+30)//31
        amounts = {r['issued']:r['amount'] for r in context['trend']}
        bars = []
        for offset in range(0,days,step):
            dates = [start+timedelta(days=d) for d in range(offset,min(days,offset+step))]
            label = dates[0].strftime('%d %b %Y')
            if len(dates)>1:
                label += " – "+dates[-1].strftime('%d %b %Y')
            bars.append(dict(label=label,amount=sum(amounts.get(str(d),0) for d in dates)))
        context.update(bars=bars, peak=max(1,max(r['amount'] for r in bars)))
    net = {}
    for line in (context.get("items", []) if g.sales else []):
        net[line["ord"]] = net.get(line["ord"], 0) + (line["qty"] * line["price"] + 500) // 1000
    if g.sales and tab == "overview":
        context["stock_preview"] = sorted(
            context["products"], key=lambda p: (p["stock"]-p["held"] > p["minimum"], p["stock"]-p["held"])
        )[:6]
    if tab == "roasting" and not compare:
        context["my_timers"] = [r for r in context["batches"]
                                if r["status"] == "roasting" and r["operator"] == g.u["id"]]
    context["net"] = net
    return render_template("desk.html", roles=ROLE_NAMES, assignable=assignable(), **context)


from analytics import dashboard_props, summary
app.add_url_rule("/api/dashboard/summary","dashboard_summary",summary)
app.jinja_env.globals.update(dashboard_props=dashboard_props)

if __name__ == "__main__":
    from waitress import serve

    serve(app, host="127.0.0.1", port=8080, max_request_body_size=12582912)
