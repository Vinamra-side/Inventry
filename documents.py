import io, json
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit


def document(inv, entry=None):
    data = json.loads(inv["details"])
    out = io.BytesIO()
    c = Canvas(out, pagesize=A4)
    no = f"F{inv['b']}-INV-{inv['id']:06d}"
    c.setTitle(no)
    y = 800

    def row(label, right="", bold=False):
        nonlocal y
        font = "Helvetica-Bold" if bold else "Helvetica"
        for part in simpleSplit(str(label), font, 11, 360):
            if y < 60:
                c.showPage()
                y = 800
                c.drawString(42, y, no)
                y -= 35
            c.setFont(font, 11)
            c.drawString(42, y, part)
            if right:
                c.drawRightString(550, y, right)
            right = ""
            y -= 18

    def money(n):
        return f"INR {n / 100:,.2f}"

    title = {
        "credit": "Credit note",
        "payment": "Payment receipt",
        "refund": "Refund receipt",
    }
    row(
        title[entry["kind"]] + " #" + str(entry["id"]) if entry else "INVOICE", no, True
    )
    row("Order #" + str(inv["ord"]), inv["issued"])
    for label, party in [("From", data["seller"]), ("Bill to", data["buyer"])]:
        y -= 10
        row(label + " - " + party["name"], "", True)
        if party.get("address"):
            row(party["address"])
        contact = party.get("state") or party.get("phone")
        if contact:
            row(contact)
        if party["taxid"]:
            row("Tax ID " + party["taxid"])
    row("Customer F%d-C%05d" % (inv["b"], data["buyer"]["id"]))
    y -= 15
    if entry:
        row("Reference " + entry["ref"])
        row(entry["created"] + " UTC", money(entry["amount"]), True)
    else:
        row("Items", "Line amount", True)
        for l in data["items"]:
            row(
                f"{l['name']}   {l['qty'] / 1000:g} {l['unit']} x {money(l['price'])}",
                money((l["qty"] * l["price"] + 500) // 1000),
            )
        y -= 14
        row("Subtotal", money(inv["net"]))
        row("Discount", money(inv["discount"]))
        row(f"Tax {inv['taxrate'] / 100:g}%", money(inv["tax"]))
        row("Invoice total", money(inv["total"]), True)
        row("Due " + inv["due"])
    c.save()
    out.seek(0)
    return out
