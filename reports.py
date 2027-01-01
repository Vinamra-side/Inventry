"""Run daily from the host scheduler. Generate private, local JSON snapshots."""

import json
from datetime import date, timedelta
from app import HOME, connect, REMOVED_BRANCHES


def periods(day):
    if day.weekday() == 0:
        yield "week", day - timedelta(days=7)
    if day.day == 1:
        for months, label in [
            (1, "month"),
            (3, "quarter"),
            (6, "half-year"),
            (12, "year"),
        ]:
            if (day.month - 1) % months == 0:
                y, m = divmod(day.year * 12 + day.month - 1 - months, 12)
                yield label, date(y, m + 1, 1)


def generate(db, day, folder):
    folder.mkdir(exist_ok=True, mode=0o700)
    for label, start in periods(day):
        for (b,) in db.execute(f"select id from branches where id not in ({REMOVED_BRANCHES})"):
            args = (b, start.isoformat(), day.isoformat())
            invoices = db.execute(
                "select id,issued,total,credited,due_now from balances where b=? and issued>=? and issued<?",
                args,
            )
            products = db.execute(
                """select p.name,p.unit,sum(l.qty) delivered_thousandths from lines l join products p on p.id=l.product join orders o on o.id=l.ord where o.b=? and o.delivered>=? and o.delivered<? group by p.id""",
                args,
            )
            report = dict(
                franchise=b,
                period=label,
                start=start.isoformat(),
                end_exclusive=day.isoformat(),
                invoices_paise=list(map(dict, invoices)),
                items=list(map(dict, products)),
            )
            out = folder / f"{b}-{start}-{label}.json"
            if not out.exists():
                tmp = out.with_suffix(".tmp")
                tmp.write_text(json.dumps(report, indent=2), encoding="utf8")
                tmp.replace(out)


if __name__ == "__main__":
    generate(connect(), date.today(), HOME / "reports")
