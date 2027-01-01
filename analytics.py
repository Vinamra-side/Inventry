from flask import g, request, abort

def rows(sql, args):
 return g.db.execute(sql,args).fetchall()
from datetime import date,datetime,timedelta,timezone
from collections import defaultdict
DAY=timedelta(days=1)
def local(s):
 return (datetime.fromisoformat(s)+timedelta(hours=5,minutes=30)).replace(tzinfo=None)


def summary():
 if not g.sales:abort(403)
 now=datetime.now(timezone.utc).replace(tzinfo=None)+timedelta(hours=5,minutes=30)
 today=now.date()
 a=request.args
 group=a.get('category','all')
 period=a.get('period','30')
 if group not in ('all','green','roasted','instant_coffee','herbal_teas','decoction','other'):abort(400)
 end=today
 if period=='custom':
  try:start,end=map(date.fromisoformat,(a.get('start',''),a.get('end','')))
  except ValueError:abort(400)
 elif period=='year':start=today.replace(month=1,day=1)
 elif period in ('1','7','30','90'):start=today-DAY*(int(period)-1)
 else:abort(400)
 days=(end-start).days+1
 if not 1<=days<=366 or end>today or start.year<1900:abort(400)
 lo=start-days*DAY
 points=[dict(day=str(lo+i*DAY),values={}) for i in range(2*days)]
 def add(d,key,qty=1):
  i=(d-lo).days
  if 0<=i<len(points):
   v=points[i]['values']
   v[key]=round(v.get(key,0)+qty,3)
 products={}
 stock=defaultdict(int)
 for p in rows('select id,name,kind,stock,held,minimum,unit from products where b=?',(g.b,)):
  kind={'instant':'instant_coffee','herbal':'herbal_teas'}.get(p['kind'],p['kind'])
  if group!='all' and group!=kind:continue
  unit='L' if p['unit']=='l' else p['unit']
  qty=p['stock']-p['held']
  stock[unit]+=p['stock']
  products[p['id']]=dict(id=p['id'],name=p['name'],category=kind,qty=qty/1000,unit=unit,threshold=p['minimum']/1000,low=qty<=p['minimum'],reorder=max(0,2*p['minimum']-qty)/1000)
 heat=[[0]*8 for _ in range(7)]
 pending=completed=0
 orders=[]
 lines=defaultdict(list)
 demand=defaultdict(int)
 for l in rows('select l.ord,l.product,l.qty,p.name,p.unit from lines l join products p on p.id=l.product where p.b=?',(g.b,)):
  lines[l['ord']].append(dict(name=l['name'],unit=l['unit'],qty=l['qty']/1000,id=l['product']))
 for o in rows('select o.id,o.stage,o.created,o.delivered,c.name from orders o join customers c on c.id=o.customer where o.b=? order by o.created desc,o.id desc',(g.b,)):
  items=lines[o['id']]
  matched=[l for l in items if l['id'] in products]
  if not matched:continue
  t=local(o['created'])
  d=t.date()
  stage=o['stage']
  if start<=d<=end and len(orders)<8:
   orders.append(dict(id=o['id'],status=stage,customer=o['name'],created=t.isoformat(),delivery_date=None,items=items))
  if stage=='cancelled':continue
  done=stage in ('delivered','closed')
  if not done:pending+=1
  add(d,'orders')
  if start<=d<=end:
   heat[d.weekday()][t.hour//3]+=1
   if done:completed+=1
  if done and o['delivered']:
   delivered=local(o['delivered']).date()
   add(delivered,'delivered')
   for l in matched:
    if today-29*DAY<=delivered<=today:demand[l['id']]+=l['qty']
    add(delivered,'sold '+l['unit'],l['qty'])
 for m in rows('select product,created,reason,qty from movements where b=? and created>=?',(g.b,str(lo-DAY))):
  p=products.get(m['product'])
  if not p:continue
  d=local(m['created']).date()
  q=m['qty']/1000
  add(d,'net '+p['unit'],q)
  reason=m['reason'] or ''
  if reason.startswith('Approved batch'):key='roasted'
  elif reason.startswith(('receive','PO ','Transfer from')):key='received'
  elif q<0 and reason.startswith(('Dispatch','Roast input','Blend input','waste')):key='consumed'
  else:continue
  add(d,key+' '+p['unit'],abs(q))
 for i,p in products.items():
  rate=demand[i]/30
  p.update(daily=rate or None,days=p['qty']/rate if rate else None)
 return dict(today=str(today),timezone='Asia/Kolkata',category=group,period=period,start=str(start),end=str(end),
  items=list(products.values()),stock={k:v/1000 for k,v in stock.items()},orders=orders,points=points[days:],previous=points[:days],pending=pending,completed=completed,heat=heat)

def dashboard_props():
 return dict(data=summary(),user=g.u['name']+' · '+g.branch['name'],links=dict(inventory='#manage' if g.role=='owner' else '/?tab=inventory',orders='/?tab=orders',deliveries='/?tab=orders&view=deliveries',insights='/?tab=reports' if g.sales else '/?tab=inventory&stock=low#catalog',new_bean='/?tab=inventory#catalogue' if g.manage else '/?tab=inventory',dashboard_data='/api/dashboard/summary',login='/login'))

