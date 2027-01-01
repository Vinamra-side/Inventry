-- Dedicated namespace. Never modify legacy tables in public.
CREATE SCHEMA IF NOT EXISTS saiko_v1;
SET LOCAL search_path TO saiko_v1;
CREATE TABLE IF NOT EXISTS branches(id BIGSERIAL PRIMARY KEY,name TEXT NOT NULL UNIQUE,state TEXT,address TEXT,taxid TEXT);
CREATE TABLE IF NOT EXISTS users(id BIGSERIAL PRIMARY KEY,b BIGINT REFERENCES branches,name TEXT UNIQUE,pass TEXT,role TEXT CHECK(role IN ('owner','admin','sales','operations')),active BIGINT DEFAULT 1,version BIGINT DEFAULT 0);
CREATE TABLE IF NOT EXISTS attempts(ip TEXT,ts BIGINT);
CREATE TABLE IF NOT EXISTS customers(id BIGSERIAL PRIMARY KEY,b BIGINT REFERENCES branches,name TEXT,phone TEXT,address TEXT,taxid TEXT,unique(b,phone,name));
CREATE TABLE IF NOT EXISTS products(id BIGSERIAL PRIMARY KEY,b BIGINT REFERENCES branches,name TEXT,kind TEXT,unit TEXT,price BIGINT,stock BIGINT DEFAULT 0,held BIGINT DEFAULT 0,minimum BIGINT,unique(b,name),check(stock>=held AND held>=0));
CREATE TABLE IF NOT EXISTS orders(id BIGSERIAL PRIMARY KEY,b BIGINT REFERENCES branches,customer BIGINT REFERENCES customers,stage TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP,tracking TEXT,proof TEXT,delivered TEXT);
CREATE TABLE IF NOT EXISTS lines(id BIGSERIAL PRIMARY KEY,ord BIGINT REFERENCES orders,product BIGINT REFERENCES products,qty BIGINT CHECK(qty>0),reserved BIGINT DEFAULT 0,price BIGINT,unique(ord,product),check(reserved between 0 and qty));
CREATE TABLE IF NOT EXISTS batches(id BIGSERIAL PRIMARY KEY,b BIGINT REFERENCES branches,ord BIGINT REFERENCES orders,src BIGINT REFERENCES products,dest BIGINT REFERENCES products,input BIGINT,output BIGINT,start BIGINT,finish BIGINT,operator BIGINT REFERENCES users,reviewer BIGINT REFERENCES users,status TEXT,reason TEXT);
CREATE TABLE IF NOT EXISTS photos(id BIGSERIAL PRIMARY KEY,b BIGINT REFERENCES branches,batch BIGINT REFERENCES batches,image BYTEA);
CREATE TABLE IF NOT EXISTS invoices(id BIGSERIAL PRIMARY KEY,b BIGINT REFERENCES branches,ord BIGINT UNIQUE REFERENCES orders,issued TEXT,due TEXT,net BIGINT,discount BIGINT,taxrate BIGINT,tax BIGINT,total BIGINT,details TEXT);
CREATE TABLE IF NOT EXISTS entries(id BIGSERIAL PRIMARY KEY,b BIGINT REFERENCES branches,invoice BIGINT REFERENCES invoices,kind TEXT,amount BIGINT,ref TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP,UNIQUE(b,kind,ref));
CREATE TABLE IF NOT EXISTS movements(id BIGSERIAL PRIMARY KEY,b BIGINT REFERENCES branches,product BIGINT REFERENCES products,qty BIGINT,reason TEXT,actor TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS events(id BIGSERIAL PRIMARY KEY,b BIGINT REFERENCES branches,actor TEXT,action TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS purchases(id BIGSERIAL PRIMARY KEY,b BIGINT REFERENCES branches,supplier TEXT,product BIGINT REFERENCES products,qty BIGINT,cost BIGINT,received BIGINT DEFAULT 0);
CREATE TABLE IF NOT EXISTS archive(id BIGSERIAL PRIMARY KEY,b BIGINT REFERENCES branches,source_id BIGINT,customer TEXT,invoice TEXT,status TEXT,payload TEXT, UNIQUE(b,source_id));
CREATE TABLE IF NOT EXISTS requests(token TEXT PRIMARY KEY,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS order_branch ON orders(b,stage);
CREATE INDEX IF NOT EXISTS item_product ON lines(product);
CREATE INDEX IF NOT EXISTS payment_invoice ON entries(invoice);
CREATE OR REPLACE VIEW balances AS
 SELECT i.*, i.total-coalesce(sum(CASE WHEN e.kind='refund' THEN -e.amount ELSE e.amount END),0)::bigint due_now,
 coalesce(sum(CASE WHEN e.kind='credit' THEN e.amount ELSE 0 END),0)::bigint credited
 FROM invoices i LEFT JOIN entries e ON i.id=e.invoice GROUP BY i.id;
CREATE TABLE IF NOT EXISTS returns(id BIGSERIAL PRIMARY KEY,b BIGINT REFERENCES branches,line BIGINT REFERENCES lines,qty BIGINT CHECK(qty>0),reason TEXT,disposition TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS exceptions(id BIGSERIAL PRIMARY KEY,b BIGINT REFERENCES branches,ord BIGINT REFERENCES orders,reason TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE UNIQUE INDEX IF NOT EXISTS saiko_username ON users(lower(name));
CREATE UNIQUE INDEX IF NOT EXISTS saiko_product_name ON products(b,lower(name));

CREATE TABLE IF NOT EXISTS order_terms(
    ord BIGINT PRIMARY KEY REFERENCES orders(id),
    due TEXT NOT NULL, discount BIGINT NOT NULL, taxrate BIGINT NOT NULL
);

-- Invoice zero stores franchise defaults. Positive IDs hold invoice snapshots.
CREATE TABLE IF NOT EXISTS print_settings(
    b BIGINT NOT NULL REFERENCES branches(id),
    invoice BIGINT NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY(b, invoice)
);

ALTER TABLE branches ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMPTZ;
ALTER TABLE users ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMPTZ;
