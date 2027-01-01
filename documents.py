import io, json
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit


def document(inv, entry=None, opts=None):
    if entry is None: return invoice_pdf(inv,opts or {})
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

def invoice_pdf(inv,opts):
    from invoice_view import view
    v=view(inv,opts)
    out=io.BytesIO()
    c=Canvas(out,pagesize=A4)
    c.setTitle(v['no'])
    ink='#221c25'
    pink='#96215e'
    y=790
    def write(x,pos,s,sz=10,bold=False,right=False,color=ink):
        c.setFont('Helvetica-Bold' if bold else 'Helvetica',sz)
        c.setFillColor(color)
        (c.drawRightString if right else c.drawString)(x,pos,s)
    def rule(color='#d6cbd2'):
        c.setStrokeColor(color)
        c.line(38,y,557,y)
    def finish():
        write(38,28,'Thanks for your business.',9)
        write(557,28,v['no']+'   /   '+str(c.getPageNumber()),9,True,True)
        c.showPage()
    def space(n):
        nonlocal y
        if y-n<48:
            finish()
            write(38,800,'SAIKO   /   INVOICE',10,True,False,pink)
            write(557,800,v['no'],10,True,True)
            y=770
    def grid(columns,step=14):
        nonlocal y
        cells=[]
        for x,w,lines in columns:
            cell=[]
            for s,sz,b,r,col in lines:
                font='Helvetica-Bold' if b else 'Helvetica'
                for part in simpleSplit(s.replace('₹','INR '),font,sz,w):
                    buf=''
                    for char in part:
                        if c.stringWidth(buf+char,font,sz)>w:
                            cell.append((x,buf,sz,b,r,col))
                            buf=''
                        buf+=char
                    cell.append((x,buf,sz,b,r,col))
            cells.append(cell)
        count=max(map(len,cells))
        space(min(650,count*step))
        for i in range(count):
            space(step)
            for cell in cells:
                if i<len(cell):
                    x,*args=cell[i]
                    write(x,y,*args)
            y-=step
    def label(s):return (s.upper(),8,True,False,pink)
    def val(s,b=False,r=False,sz=10):return (s,sz,b,r,ink)
    # Precompressed Saiko artwork works in the browser runtime without Pillow.
    from pathlib import Path
    c.addLiteral(Path(__file__).with_name("invoice-logo.txt").read_text("ascii"))
    grid([(140,246,[(v['seller'][0],16,True,False,pink)]+[val(x) for x in v['seller'][1:]]),(557,156,[val('Invoice',True,True,17),val(v['no'],True,True),val('Order #'+str(v['order']),False,True)])],17)
    y-=3
    rule(pink)
    y-=19
    grid([(38+132*i,122,[label(k),val(x)]) for i,(k,x) in enumerate(v['meta'])])
    y-=5
    rule()
    y-=19
    grid([(x,246,[label(k)]+[val(t,i==0) for i,t in enumerate(ls)]) for x,k,ls in [(38,'Bill to',v['buyer']),(304,'Ship to',v['ship'])]])
    y-=12
    for i,(name,hsn,q,r,a) in enumerate(v['lines']):
        if not i or y<110:
            space(63)
            for x,t in [(38,'Description'),(300,'Quantity'),(429,'Rate'),(557,'Amount')]:write(x,y,t,9,True,x!=38,pink)
            y-=8
            rule()
            y-=16
        grid([(38,184,[val(name,True),val(hsn,sz=9)]),(300,72,[val(q,False,True)]),(429,120,[val(r,False,True)]),(557,120,[val(a,False,True)])])
        y-=4
        rule()
        y-=16
    space(len(v['total'])*19+10)
    for i,(k,x) in enumerate(v['total']):
        last=i==len(v['total'])-1
        if last:
            y+=4
            rule(pink)
            y-=18
        grid([(258,132,[val(k,last,False,12 if last else 10)]),(557,162,[val(x,last,True,12 if last else 10)])],19)
    for title,ls in [('Bank details',[k+'   '+x for k,x in v['bank']]),('Terms and conditions',v['terms'])]:
        if ls:
            space(38+len(ls)*14)
            y-=2
            rule()
            y-=17
            grid([(38,519,[label(title)]+[val(x,sz=9) for x in ls])])
            y-=7
    finish()
    c.save()
    out.seek(0)
    return out
