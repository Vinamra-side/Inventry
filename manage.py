"""Local maintenance commands. Never serve this file over HTTP."""

import argparse, getpass, json, sqlite3, os
from pathlib import Path
from app import PG_URL, init, connect, generate_password_hash, number


def setup(db):
    if db.execute("select 1 from users").fetchone():
        raise SystemExit("Already initialized")
    name = input("Owner username: ").strip()
    password = getpass.getpass("Password (12+ characters): ")
    if not name or len(password) < 12 or password != getpass.getpass("Confirm: "):
        raise SystemExit("Invalid input")
    values = [
        input(k + ": ").strip()
        for k in ("Business name", "State", "Address", "Tax ID (optional)")
    ]
    if not all(values[:3]):
        raise SystemExit("Missing business details")
    with db:
        db.execute("begin immediate")
        if db.execute("select 1 from users").fetchone():
            raise SystemExit("Already initialized")
        b = db.execute(
            "insert into branches(name,state,address,taxid) values(?,?,?,?)", values
        ).lastrowid
        db.execute(
            "insert into users(b,name,pass,role) values(?,?,?,'owner')",
            (b, name, generate_password_hash(password)),
        )


def archive(db, b, data):
    if not db.execute("select 1 from branches where id=?", (b,)).fetchone():
        raise ValueError("Unknown franchise")
    with db:
        for p in data.get("beans", []):
            count = number(str(p["current_stock"]), 1000, True)
            pid = db.execute(
                "insert into products(b,name,kind,unit,stock,minimum,price) values(?,?,?,?,?,?,0)",
                (
                    b,
                    p["name"],
                    p.get("bean_type") or p["item_type"],
                    p["unit"],
                    count,
                    number(str(p["low_stock_threshold"]), 1000, True),
                ),
            ).lastrowid
            db.execute(
                "insert into movements(b,product,qty,reason,actor) values(?,?,?,'Opening balance','migration')",
                (b, pid, count),
            )
        for o in data["orders"]:
            db.execute(
                "insert into archive(b,source_id,customer,invoice,status,payload) values(?,?,?,?,?,?)",
                (
                    b,
                    o["id"],
                    o["customer_name"],
                    o.get("invoice_number"),
                    o["status"],
                    json.dumps(o),
                ),
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["setup", "backup", "import", "password"])
    parser.add_argument("--file", type=Path)
    parser.add_argument("--branch", type=int)
    args = parser.parse_args()
    if PG_URL and args.action == "backup":
        parser.error("Use pg_dump --schema=saiko_v1 for PostgreSQL backups")
    if PG_URL and args.action == "setup":
        init()
    db = connect()
    if args.action == "setup":
        setup(db)
    elif args.action == "password":
        name = input("Username: ")
        pw = getpass.getpass("New password: ")
        if len(pw) < 12 or pw != getpass.getpass("Confirm: "):
            raise SystemExit("Invalid input")
        with db:
            if not db.execute(
                "update users set pass=?,version=version+1 where name=?",
                (generate_password_hash(pw), name),
            ).rowcount:
                raise SystemExit("Unknown user")
    elif args.action == "backup":
        if not args.file:
            parser.error("--file required")
        os.close(os.open(args.file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        out = sqlite3.connect(args.file)
        db.backup(out)
        out.close()
    else:
        if not args.file or not args.branch:
            parser.error("--file and --branch required")
        archive(db, args.branch, json.loads(args.file.read_text(encoding="utf8")))
    db.close()
