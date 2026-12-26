import os, sqlite3, calendar, json, shutil
from pathlib import Path
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO
from flask import Flask, render_template, request, redirect, url_for, flash, send_file, jsonify
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A3
from reportlab.lib.units import mm
from PyPDF2 import PdfReader, PdfWriter

ROOT=Path(__file__).resolve().parent
DATA=Path(os.environ.get('AJR_DATA_DIR',str(Path.home()/'.ajr_bricks'))); DATA.mkdir(parents=True,exist_ok=True)
DB=DATA/'ajr_bricks.sqlite3'
LEGACY_DB=Path.home()/'Library'/'Application Support'/'AJRBricksBilling'/'ajr_bricks.sqlite3'
if not DB.exists() and LEGACY_DB.exists(): shutil.copy2(LEGACY_DB, DB)
app=Flask(__name__); app.secret_key=os.environ.get('AJR_SECRET_KEY','change-this-secret-before-network-use')
BUSINESS={'name':'A.J.R. BRICKS','address':'36 High School Road, Panagudi - 627 109, Tirunelveli District','gstin':'33ATBPJ4497N1Z9','phone':'9994576719 / 9944271774'}
SCHEMA='''PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS customers(id INTEGER PRIMARY KEY,name TEXT NOT NULL,address TEXT,gstin TEXT,phone TEXT);
CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY,name TEXT NOT NULL,hsn TEXT,rate REAL NOT NULL DEFAULT 0,unit TEXT DEFAULT 'Nos');
CREATE TABLE IF NOT EXISTS invoices(id INTEGER PRIMARY KEY,number TEXT NOT NULL UNIQUE,inv_date TEXT NOT NULL,customer_id INTEGER,customer_name TEXT NOT NULL,customer_address TEXT,customer_gstin TEXT,vehicle TEXT,cell TEXT,tax_type TEXT NOT NULL DEFAULT 'LOCAL',subtotal REAL NOT NULL DEFAULT 0,cgst_pct REAL NOT NULL DEFAULT 0,sgst_pct REAL NOT NULL DEFAULT 0,igst_pct REAL NOT NULL DEFAULT 0,cgst REAL NOT NULL DEFAULT 0,sgst REAL NOT NULL DEFAULT 0,igst REAL NOT NULL DEFAULT 0,total REAL NOT NULL DEFAULT 0,status TEXT NOT NULL DEFAULT 'Created',notes TEXT,created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS invoice_items(id INTEGER PRIMARY KEY,invoice_id INTEGER NOT NULL,particulars TEXT NOT NULL,qty REAL NOT NULL,hsn TEXT,rate REAL NOT NULL,amount REAL NOT NULL,FOREIGN KEY(invoice_id) REFERENCES invoices(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS number_history(id INTEGER PRIMARY KEY,number TEXT NOT NULL UNIQUE,status TEXT NOT NULL,invoice_id INTEGER,note TEXT,updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reminder_history(id INTEGER PRIMARY KEY,reminder_date TEXT NOT NULL,missing_number TEXT NOT NULL,message TEXT NOT NULL,completed INTEGER NOT NULL DEFAULT 0,sent_at TEXT NOT NULL,UNIQUE(reminder_date,missing_number));
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);'''
def db():
 c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; c.executescript(SCHEMA); return c
def money(x): return float(Decimal(str(x)).quantize(Decimal('0.01'),rounding=ROUND_HALF_UP))
def next_number(c):
 r=c.execute("SELECT value FROM settings WHERE key='next_number'").fetchone()
 if r:return r['value']
 nums=[]
 for x in c.execute('SELECT number FROM number_history'):
  try: nums.append(int(x['number']))
  except: pass
 return str(max(nums,default=300)+1)
def gaps(c):
 nums=[]
 for x in c.execute('SELECT number FROM number_history'):
  try: nums.append(int(x['number']))
  except: pass
 known=set(nums); return [str(i) for i in range(min(nums),max(nums)+1) if i not in known] if nums else []
def words(n):
 o=['Zero','One','Two','Three','Four','Five','Six','Seven','Eight','Nine','Ten','Eleven','Twelve','Thirteen','Fourteen','Fifteen','Sixteen','Seventeen','Eighteen','Nineteen']; t=['','','Twenty','Thirty','Forty','Fifty','Sixty','Seventy','Eighty','Ninety']
 def u(x):
  if x<20:return o[x]
  if x<100:return t[x//10]+(' '+o[x%10] if x%10 else '')
  return o[x//100]+' Hundred'+(' and '+u(x%100) if x%100 else '')
 x=int(round(n)); parts=[]
 for v,l in [(10000000,'Crore'),(100000,'Lakh'),(1000,'Thousand'),(1,'')]:
  q,x=divmod(x,v)
  if q:parts.append(u(q)+((' '+l) if l else ''))
 return (' '.join(parts) or 'Zero')+' Rupees Only'
def make_pdf(iid):
 c=db(); inv=c.execute('SELECT * FROM invoices WHERE id=?',(iid,)).fetchone(); items=c.execute('SELECT * FROM invoice_items WHERE invoice_id=?',(iid,)).fetchall(); c.close()
 if not inv: raise ValueError('Invoice not found')
 out=BytesIO(); p=canvas.Canvas(out,pagesize=A3); w,h=A3
 left=10*mm; right=w-10*mm; top=h-10*mm; bottom=10*mm
 p.setStrokeColorRGB(.18,.18,.18); p.setFillColorRGB(.18,.18,.18); p.setLineWidth(.8)
 p.rect(left,bottom,right-left,top-bottom)
 p.setFont('Helvetica-Bold',12); p.drawString(left+7*mm,top-14*mm,'GSTIN: '+BUSINESS['gstin'])
 p.setFont('Helvetica-Bold',19); p.drawCentredString(w/2,top-27*mm,'TAX INVOICE')
 p.setFont('Helvetica-Bold',38); p.drawCentredString(w/2,top-44*mm,BUSINESS['name'])
 p.setFont('Helvetica',12); p.drawCentredString(w/2,top-53*mm,BUSINESS['address'])
 p.setFont('Helvetica-Bold',11); p.drawRightString(right-7*mm,top-14*mm,'Cell: '+BUSINESS['phone'])
 party_y=top-62*mm
 party_right=left+(right-left)*.68
 p.line(left,party_y,right,party_y); p.line(party_right,party_y-party_y*0+0,right,party_y)
 p.line(party_right,party_y-party_y*0+0,party_right,party_y-48*mm)
 p.setFont('Helvetica-Bold',13); p.drawString(left+7*mm,party_y-12*mm,'To / M/s.: '+(inv['customer_name'] or ''))
 p.setFont('Helvetica',11); p.drawString(left+7*mm,party_y-24*mm,'Address: '+(inv['customer_address'] or '')[:150])
 p.drawString(left+7*mm,party_y-36*mm,'GSTIN: '+(inv['customer_gstin'] or '')[:30])
 p.setFont('Helvetica-Bold',12); p.drawRightString(right-7*mm,party_y-12*mm,'Invoice No.: '+inv['number']); p.drawRightString(right-7*mm,party_y-24*mm,'Date: '+inv['inv_date']); p.drawRightString(right-7*mm,party_y-36*mm,'Vehicle Number: '+(inv['vehicle'] or ''))
 table_top=party_y-48*mm
 p.line(left,table_top,right,table_top)
 widths=[18*mm,92*mm,22*mm,30*mm,36*mm,44*mm]; xs=[left+5*mm]
 for width in widths: xs.append(xs[-1]+width)
 header_h=16*mm
 p.setFont('Helvetica-Bold',11); headers=['S.No.','Particulars','Qty.','HSN Code','Rate (Rs.)','Amount (Rs.)']
 for j,header in enumerate(headers):p.drawCentredString((xs[j]+xs[j+1])/2,table_top-10*mm,header)
 p.line(left+5*mm,table_top-header_h,xs[-1],table_top-header_h)
 table_bottom=bottom+74*mm
 row_h=16*mm
 p.setFont('Helvetica',11)
 for j,item in enumerate(items,1):
  yy=table_top-header_h-j*row_h
  if yy-row_h<table_bottom:break
  vals=[str(j),item['particulars'],f"{item['qty']:g}",item['hsn'] or '',f"{item['rate']:.2f}",f"{item['amount']:.2f}"]
  for k,value in enumerate(vals):
   if k in (0,2,3,4,5):p.drawCentredString((xs[k]+xs[k+1])/2,yy+4*mm,value)
   else:p.drawString(xs[k]+3*mm,yy+4*mm,value[:68])
  p.line(left+5*mm,yy,xs[-1],yy)
 for x in xs:p.line(x,table_top,x,table_bottom)
 p.line(left+5*mm,table_top,xs[-1],table_top); p.line(left+5*mm,table_bottom,xs[-1],table_bottom)
 summary_left=party_right
 p.line(summary_left,table_bottom,right,table_bottom)
 p.setFont('Helvetica-Bold',12); p.drawString(summary_left+5*mm,table_bottom-15*mm,'Subtotal'); p.drawRightString(right-7*mm,table_bottom-15*mm,f"Rs. {inv['subtotal']:.2f}")
 tax_y=table_bottom-27*mm; p.setFont('Helvetica',10)
 if inv['tax_type']=='LOCAL':
  p.drawString(summary_left+5*mm,tax_y,f"CGST ({inv['cgst_pct']:g}%)"); p.drawRightString(right-7*mm,tax_y,f"Rs. {inv['cgst']:.2f}")
  p.drawString(summary_left+5*mm,tax_y-9*mm,f"SGST ({inv['sgst_pct']:g}%)"); p.drawRightString(right-7*mm,tax_y-9*mm,f"Rs. {inv['sgst']:.2f}")
 else:
  p.drawString(summary_left+5*mm,tax_y,f"IGST ({inv['igst_pct']:g}%)"); p.drawRightString(right-7*mm,tax_y,f"Rs. {inv['igst']:.2f}")
 p.setFont('Helvetica-Bold',13); p.drawString(summary_left+5*mm,tax_y-21*mm,'TOTAL AMOUNT'); p.drawRightString(right-7*mm,tax_y-21*mm,f"Rs. {inv['total']:.2f}")
 p.line(summary_left,table_bottom,right,table_bottom); p.line(summary_left,table_bottom-43*mm,right,table_bottom-43*mm)
 p.setFont('Helvetica-Bold',11); p.drawString(left+7*mm,table_bottom-15*mm,'Rupees in words:')
 p.setFont('Helvetica',10); p.drawString(left+7*mm,table_bottom-27*mm,words(inv['total'])[:135])
 footer_top=bottom+52*mm
 p.line(left,footer_top,right,footer_top)
 p.setFont('Helvetica-Bold',11); p.drawString(left+7*mm,footer_top-12*mm,'Vehicle No.: '+(inv['vehicle'] or '')); p.drawString(left+7*mm,footer_top-24*mm,'Cell No.: '+(inv['cell'] or ''))
 p.setFont('Helvetica-Bold',11); p.drawString(left+7*mm,bottom+18*mm,'Driver Signature'); p.drawRightString(right-7*mm,bottom+18*mm,'For A.J.R. BRICKS')
 p.setFont('Helvetica',10); p.drawRightString(right-7*mm,bottom+8*mm,'Proprietor Signature')
 p.save(); out.seek(0); return out
@app.context_processor
def shared():return {'business':BUSINESS}
@app.route('/')
def home():
 c=db(); today=date.today().isoformat(); ym=date.today().strftime('%Y-%m'); total=c.execute('SELECT COUNT(*) n,COALESCE(SUM(total),0) sales FROM invoices').fetchone(); daily=c.execute('SELECT COUNT(*) FROM invoices WHERE inv_date=?',(today,)).fetchone()[0]; month=c.execute("SELECT COUNT(*) n,COALESCE(SUM(total),0) sales FROM invoices WHERE substr(inv_date,1,7)=?",(ym,)).fetchone(); latest=c.execute('SELECT * FROM invoices ORDER BY inv_date DESC,id DESC LIMIT 8').fetchall(); missing=gaps(c); c.close(); return render_template('dashboard.html',total=total,daily=daily,month=month,latest=latest,missing=missing)
@app.route('/invoice/new',methods=['GET','POST'])
def new_invoice():
 c=db()
 if request.method=='POST':
  try:
   num=request.form['number'].strip(); name=request.form['customer_name'].strip(); items=json.loads(request.form.get('items_json','[]'))
   if not num or not name or not items:raise ValueError('Invoice number, customer and at least one item are required.')
   if c.execute('SELECT 1 FROM number_history WHERE number=?',(num,)).fetchone():raise ValueError('Invoice number already exists in number history.')
   sub=money(sum(float(x['qty'])*float(x['rate']) for x in items)); typ=request.form.get('tax_type','LOCAL'); cp=float(request.form.get('cgst_pct') or 0) if typ=='LOCAL' else 0; sp=float(request.form.get('sgst_pct') or 0) if typ=='LOCAL' else 0; ip=float(request.form.get('igst_pct') or 0) if typ!='LOCAL' else 0
   cg=money(sub*cp/100); sg=money(sub*sp/100); ig=money(sub*ip/100); total=money(sub+cg+sg+ig); now=datetime.now().isoformat(timespec='seconds'); cur=c.cursor()
   cur.execute('INSERT INTO invoices(number,inv_date,customer_name,customer_address,customer_gstin,vehicle,cell,tax_type,subtotal,cgst_pct,sgst_pct,igst_pct,cgst,sgst,igst,total,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(num,request.form['inv_date'],name,request.form.get('customer_address',''),request.form.get('customer_gstin',''),request.form.get('vehicle',''),request.form.get('cell',''),typ,sub,cp,sp,ip,cg,sg,ig,total,now)); iid=cur.lastrowid
   for x in items:cur.execute('INSERT INTO invoice_items(invoice_id,particulars,qty,hsn,rate,amount) VALUES(?,?,?,?,?,?)',(iid,x['particulars'],float(x['qty']),x.get('hsn',''),float(x['rate']),money(float(x['qty'])*float(x['rate']))))
   cur.execute('INSERT INTO number_history(number,status,invoice_id,updated_at) VALUES(?,?,?,?)',(num,'Created',iid,now)); nxt=request.form.get('next_number','').strip()
   if nxt:cur.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('next_number',?)",(nxt,))
   c.commit(); c.close(); flash('Invoice saved successfully.','success'); return redirect(url_for('detail',iid=iid))
  except Exception as e:c.rollback(); flash(str(e),'error')
 customers=c.execute('SELECT * FROM customers ORDER BY name').fetchall(); products=c.execute('SELECT * FROM products ORDER BY name').fetchall(); suggested=next_number(c); c.close(); return render_template('new_invoice.html',customers=customers,products=products,suggested=suggested,today=date.today().isoformat())
@app.route('/invoice/<int:iid>')
def detail(iid):
 c=db(); inv=c.execute('SELECT * FROM invoices WHERE id=?',(iid,)).fetchone(); items=c.execute('SELECT * FROM invoice_items WHERE invoice_id=?',(iid,)).fetchall(); c.close()
 if not inv:return redirect(url_for('all_invoices'))
 return render_template('detail.html',inv=inv,items=items)
@app.route('/invoice/<int:iid>/edit',methods=['GET','POST'])
def edit_invoice(iid):
 c=db()
 inv=c.execute('SELECT * FROM invoices WHERE id=?',(iid,)).fetchone()
 if not inv:
  c.close(); return redirect(url_for('all_invoices'))
 if request.method=='POST':
  try:
   num=request.form['number'].strip(); name=request.form['customer_name'].strip()
   items=json.loads(request.form.get('items_json','[]'))
   if not num or not name or not items:raise ValueError('Invoice number, customer and at least one item are required.')
   conflict=c.execute('SELECT id FROM invoices WHERE number=? AND id<>?',(num,iid)).fetchone()
   history=c.execute('SELECT id FROM number_history WHERE number=? AND invoice_id<>?',(num,iid)).fetchone()
   if conflict or history:raise ValueError('Invoice number already exists.')
   sub=money(sum(float(x['qty'])*float(x['rate']) for x in items))
   typ=request.form.get('tax_type','LOCAL')
   cp=float(request.form.get('cgst_pct') or 0) if typ=='LOCAL' else 0
   sp=float(request.form.get('sgst_pct') or 0) if typ=='LOCAL' else 0
   ip=float(request.form.get('igst_pct') or 0) if typ!='LOCAL' else 0
   cg=money(sub*cp/100); sg=money(sub*sp/100); ig=money(sub*ip/100); total=money(sub+cg+sg+ig)
   c.execute('''UPDATE invoices SET number=?,inv_date=?,customer_name=?,customer_address=?,customer_gstin=?,vehicle=?,cell=?,tax_type=?,subtotal=?,cgst_pct=?,sgst_pct=?,igst_pct=?,cgst=?,sgst=?,igst=?,total=? WHERE id=?''',(num,request.form['inv_date'],name,request.form.get('customer_address',''),request.form.get('customer_gstin',''),request.form.get('vehicle',''),request.form.get('cell',''),typ,sub,cp,sp,ip,cg,sg,ig,total,iid))
   c.execute('DELETE FROM invoice_items WHERE invoice_id=?',(iid,))
   for x in items:c.execute('INSERT INTO invoice_items(invoice_id,particulars,qty,hsn,rate,amount) VALUES(?,?,?,?,?,?)',(iid,x['particulars'],float(x['qty']),x.get('hsn',''),float(x['rate']),money(float(x['qty'])*float(x['rate']))))
   c.execute('UPDATE number_history SET number=? WHERE invoice_id=?',(num,iid))
   c.commit(); c.close(); flash('Invoice updated successfully.','success'); return redirect(url_for('detail',iid=iid))
  except Exception as e:c.rollback(); flash(str(e),'error')
 customers=c.execute('SELECT * FROM customers ORDER BY name').fetchall(); products=c.execute('SELECT * FROM products ORDER BY name').fetchall(); item_rows=c.execute('SELECT * FROM invoice_items WHERE invoice_id=?',(iid,)).fetchall(); items=[dict(row) for row in item_rows]; c.close()
 return render_template('edit_invoice.html',inv=inv,items=items,customers=customers,products=products)
@app.route('/invoice/<int:iid>/pdf')
def pdf(iid):
 c=db(); inv=c.execute('SELECT number FROM invoices WHERE id=?',(iid,)).fetchone(); c.close()
 if not inv:return 'Not found',404
 return send_file(make_pdf(iid),mimetype='application/pdf',as_attachment=True,download_name=f"AJR_BRICKS_{inv['number']}_A3.pdf")
@app.route('/invoice/<int:iid>/print')
def print_invoice(iid):
 c=db(); inv=c.execute('SELECT * FROM invoices WHERE id=?',(iid,)).fetchone(); items=c.execute('SELECT * FROM invoice_items WHERE invoice_id=?',(iid,)).fetchall(); c.close()
 if not inv:return 'Not found',404
 print_rows=max(8,len(items))
 blank_rows=max(0,print_rows-len(items))
 return render_template('print_invoice.html',inv=inv,items=items,rupees_words=words(inv['total']),blank_rows=blank_rows)
def filtered_invoices():
 q=request.args.get('q','').strip()
 date_from=request.args.get('date_from','').strip()
 date_to=request.args.get('date_to','').strip()
 clauses=[]
 params=[]
 if q:
  clauses.append('(number LIKE ? OR customer_name LIKE ?)')
  params.extend((f'%{q}%',f'%{q}%'))
 if date_from:
  clauses.append('inv_date>=?')
  params.append(date_from)
 if date_to:
  clauses.append('inv_date<=?')
  params.append(date_to)
 where=' AND '.join(clauses) if clauses else '1=1'
 return q,date_from,date_to,where,params
@app.route('/invoices')
def all_invoices():
 q,date_from,date_to,where,params=filtered_invoices()
 c=db(); rows=c.execute(f'SELECT * FROM invoices WHERE {where} ORDER BY inv_date DESC,id DESC',params).fetchall(); c.close()
 return render_template('invoices.html',rows=rows,q=q,date_from=date_from,date_to=date_to)
@app.route('/invoices/pdf')
def invoices_pdf():
 q,date_from,date_to,where,params=filtered_invoices()
 c=db(); ids=c.execute(f'SELECT id FROM invoices WHERE {where} ORDER BY inv_date ASC,id ASC',params).fetchall(); c.close()
 if not ids:return 'No invoices found for the selected filters.',404
 writer=PdfWriter()
 for r in ids:
  writer.add_page(PdfReader(make_pdf(r['id'])).pages[0])
 out=BytesIO(); writer.write(out); out.seek(0)
 if date_from or date_to:
  filename=f"AJR_INVOICES_{date_from or 'START'}_{date_to or 'LATEST'}_A3.pdf"
 else:
  filename='AJR_INVOICES_ALL_A3.pdf'
 return send_file(out,mimetype='application/pdf',as_attachment=True,download_name=filename)
@app.route('/customers',methods=['GET','POST'])
def customers():
 c=db()
 if request.method=='POST':c.execute('INSERT INTO customers(name,address,gstin,phone) VALUES(?,?,?,?)',(request.form['name'],request.form.get('address',''),request.form.get('gstin',''),request.form.get('phone',''))); c.commit(); flash('Customer saved.','success')
 rows=c.execute('SELECT * FROM customers ORDER BY name').fetchall(); c.close(); return render_template('customers.html',rows=rows)
@app.route('/products',methods=['GET','POST'])
def products():
 c=db()
 if request.method=='POST':c.execute('INSERT INTO products(name,hsn,rate,unit) VALUES(?,?,?,?)',(request.form['name'],request.form.get('hsn',''),float(request.form.get('rate') or 0),request.form.get('unit','Nos'))); c.commit(); flash('Product saved.','success')
 rows=c.execute('SELECT * FROM products ORDER BY name').fetchall(); c.close(); return render_template('products.html',rows=rows)
@app.route('/missing',methods=['GET','POST'])
def missing():
 c=db()
 if request.method=='POST':
  try:c.execute('INSERT INTO number_history(number,status,note,updated_at) VALUES(?,?,?,?)',(request.form['number'],request.form['status'],'Manually recorded',datetime.now().isoformat(timespec='seconds'))); c.commit(); flash('Number status saved.','success')
  except sqlite3.IntegrityError:flash('That number is already recorded.','error')
 gs=gaps(c); hist=c.execute('SELECT * FROM number_history ORDER BY updated_at DESC LIMIT 100').fetchall(); c.close(); return render_template('missing.html',gaps=gs,hist=hist)
@app.route('/reports')
def reports():
 m=int(request.args.get('month',date.today().month)); y=int(request.args.get('year',date.today().year)); start=f'{y}-{m:02d}-01'; end=f'{y+1}-01-01' if m==12 else f'{y}-{m+1:02d}-01'; c=db(); rows=c.execute('SELECT * FROM invoices WHERE inv_date>=? AND inv_date<? ORDER BY inv_date,number',(start,end)).fetchall(); c.close(); return render_template('reports.html',rows=rows,month=m,year=y,total=sum(r['total'] for r in rows),month_name=calendar.month_name[m])
@app.route('/reports/pdf')
def reports_pdf():
 m=int(request.args.get('month',date.today().month)); y=int(request.args.get('year',date.today().year)); start=f'{y}-{m:02d}-01'; end=f'{y+1}-01-01' if m==12 else f'{y}-{m+1:02d}-01'; c=db(); ids=c.execute('SELECT id FROM invoices WHERE inv_date>=? AND inv_date<? ORDER BY inv_date,number',(start,end)).fetchall(); c.close(); writer=PdfWriter()
 for r in ids:writer.add_page(PdfReader(make_pdf(r['id'])).pages[0])
 out=BytesIO(); writer.write(out); out.seek(0); return send_file(out,mimetype='application/pdf',as_attachment=True,download_name=f'AJR_{calendar.month_name[m]}_{y}_A3.pdf')
@app.route('/settings',methods=['GET','POST'])
def settings():
 c=db()
 if request.method=='POST':c.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('next_number',?)",(request.form.get('next_number',''),)); c.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('reminder_day',?)",(request.form.get('reminder_day','8'),)); c.commit(); flash('Settings saved.','success')
 n=next_number(c); r=c.execute("SELECT value FROM settings WHERE key='reminder_day'").fetchone(); c.close(); return render_template('settings.html',nextn=n,reminder=r['value'] if r else '8',dbpath=str(DB))
@app.route('/backup')
def backup():
 c=db(); c.commit(); c.close(); return send_file(DB,as_attachment=True,download_name='AJR_BRICKS_BACKUP.sqlite3')
@app.route('/health')
def health():return jsonify(status='ok',database=str(DB))
if __name__=='__main__':app.run(host='127.0.0.1',port=int(os.environ.get('PORT',5000)),debug=False)
