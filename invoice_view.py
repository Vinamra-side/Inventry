import json
from datetime import date

fields = dict(legal="Registered business name", licence="FSSAI licence", holder="Account holder", bank="Bank name", account="Account number", ifsc="IFSC", branch="Branch address", terms="Terms and conditions")
specific = dict(ship="Shipping address", contact="Delivery contact", supply="Place of supply", payment="Payment terms", gst="Buyer GSTIN")
terms = """The price includes the product, pouch, sticker and outer corrugated boxes.
Full payment is due in advance with the purchase order.
The order will be ready for dispatch within 4–7 working days of payment.
Delivery covers the base kitchen only. Further deliveries are billed at cost."""

def view(inv, opts):
    d=json.loads(inv['details'])
    s,b=d['seller'],d['buyer']
    no=f"F{inv['b']}-INV-{inv['id']:06d}"
    def fmt(n): return f"INR {n/100:,.2f}"
    def day(x): return date.fromisoformat(x).strftime('%d %b %Y').lstrip('0')
    def taxid(x): return ('GSTIN ' if len(x)==15 else 'Tax ID ')+x if x else ''
    def tag(key,label): return label+opts[key] if opts.get(key) else ''
    def block(*parts): return [line for x in parts if x for line in x.splitlines() if line.strip()]
    seller=block(opts.get('legal') or s['name'],s['name'] if opts.get('legal') and opts['legal']!=s['name'] else '',s.get('address'),s.get('state'),taxid(s.get('taxid')),tag('licence','FSSAI licence '))
    buyer=block(b['name'],b.get('address'),b.get('state'),b.get('phone'),taxid(b.get('taxid') or opts.get('gst')),f"Customer F{inv['b']}-C{b['id']:05d}")
    ship=block(opts.get('ship') or 'No separate address recorded',opts.get('contact'))
    meta=[('Invoice date',day(inv['issued'])),('Due date',day(inv['due'])),('Payment',opts.get('payment') or ('Due on receipt' if inv['issued']==inv['due'] else 'By due date')),('Place of supply',opts.get('supply') or 'Not recorded')]
    lines=[]
    for i,l in enumerate(d['items']):
        lines.append((l['name'],tag('hsn'+str(i),'HSN '),f"{l['qty']/1000:g} {l['unit']}",fmt(l['price'])+' / '+l['unit'],fmt((l['qty']*l['price']+500)//1000)))
    total=[]
    if inv['discount']: total.extend([('Subtotal',fmt(inv['net'])),('Discount','- '+fmt(inv['discount']))])
    total.extend([('Taxable amount',fmt(inv['net']-inv['discount'])),(f"{opts.get('tax') or 'Tax'} ({inv['taxrate']/100:g}%)",fmt(inv['tax'])),('Invoice total',fmt(inv['total']))])
    paid=inv['total']-inv['credited']-inv['due_now']
    if inv['credited']: total.append(('Credits','- '+fmt(inv['credited'])))
    if paid: total.append(('Net received','- '+fmt(paid)))
    total.append(('Total due' if inv['due_now']>=0 else 'Refund due',fmt(abs(inv['due_now']))))
    bank=[(fields[k],opts[k]) for k in ('holder','bank','account','ifsc','branch') if opts.get(k)]
    return dict(no=no,order=inv['ord'],seller=seller,buyer=buyer,ship=ship,meta=meta,lines=lines,total=total,bank=bank,terms=block(opts.get('terms')))
