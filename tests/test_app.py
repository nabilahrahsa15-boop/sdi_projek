import json
import logging
import os
import subprocess
import sys
from pathlib import Path
from datetime import date, timedelta

def payload(**kw):
    today=date.today()
    d={"borrower_name":"Ayu","borrower_identity":"20240001","tool_id":"1","quantity":"2","borrow_date":today.isoformat(),"expected_return_date":(today+timedelta(days=5)).isoformat(),"study_program":"Sistem Informasi","purpose":"Keperluan akademik","csrf_token":"test-csrf"}; d.update(kw); return d

def test_importing_app_does_not_initialize_a_database(tmp_path):
    database=tmp_path/"import-only.sqlite3"
    env=os.environ.copy()
    env["DATABASE_PATH"]=str(database)
    result=subprocess.run([sys.executable,"-c","import app"],cwd=Path(__file__).resolve().parents[1],env=env,capture_output=True,text=True)
    assert result.returncode==0,result.stderr
    assert not database.exists()

def test_borrow_success(client):
    r=client.post("/borrow",data=payload(),follow_redirects=True)
    assert r.status_code==200 and b"berhasil dicatat" in r.data and b"Ayu" in r.data
    assert b">3 <small>/ 5 eksemplar</small>" in client.get("/tools").data

def test_insufficient_stock(client):
    r=client.post("/borrow",data=payload(quantity="99"),follow_redirects=True)
    assert b"stok tidak mencukupi" in r.data and b"Ayu" not in client.get("/activity").data

def test_required_fields(client):
    r=client.post("/borrow",data=payload(borrower_name=""),follow_redirects=True)
    assert b"wajib diisi" in r.data and b"Ayu" not in client.get("/activity").data

def test_borrow_form_has_grouped_accessible_sections_and_existing_hooks(client):
    response=client.get("/borrow?tool=1")
    assert response.status_code==200
    for marker in [b"Identitas peminjam",b"Informasi buku",b"Waktu peminjaman",b"Tujuan peminjaman",b'id="borrowForm"',b'id="bookSelect"',b'id="quantityInput"',b'id="borrowDate"',b'id="returnDate"',b'id="selectedPreview"',b'name="csrf_token"']:
        assert marker in response.data
    for field in [b'name="borrower_name"',b'name="borrower_identity"',b'name="study_program"',b'name="tool_id"',b'name="quantity"',b'name="borrow_date"',b'name="expected_return_date"',b'name="purpose"']:
        assert field in response.data

def test_borrow_rejects_invalid_quantity_and_date_order_without_mutation(client,app):
    import sqlite3
    from datetime import date, timedelta
    today=date.today()
    base={"borrow_date":today.isoformat(),"expected_return_date":(today-timedelta(days=1)).isoformat()}
    bad_date=client.post("/borrow",data=payload(**base),follow_redirects=True)
    assert b"tanggal kembali harus sesudah tanggal pinjam" in bad_date.data
    bad_quantity=client.post("/borrow",data=payload(quantity="0"),follow_redirects=True)
    assert b"Jumlah minimal 1" in bad_quantity.data
    with sqlite3.connect(app.config["DATABASE"]) as db:
        assert db.execute("SELECT stock FROM tools WHERE id=1").fetchone()[0]==5
        assert db.execute("SELECT count(*) FROM borrowings").fetchone()[0]==0

def test_return_once_and_restore_stock(client,app):
    client.post("/borrow",data=payload())
    active_detail=client.get("/activity/1")
    assert b"Dipinjam" in active_detail.data and b"data-return-url=" in active_detail.data
    client.post("/activity/1/return",data={"csrf_token":"test-csrf"})
    returned_activity=client.get("/activity")
    returned_detail=client.get("/activity/1")
    assert b"Dikembalikan" in returned_activity.data and b"Dikembalikan" in returned_detail.data
    assert b"data-return-url=" not in returned_detail.data
    import sqlite3
    with sqlite3.connect(app.config["DATABASE"]) as db: assert db.execute("SELECT stock FROM tools WHERE id=1").fetchone()[0]==5
    response=client.post("/activity/1/return",data={"csrf_token":"test-csrf"},follow_redirects=True)
    assert b"sudah dikembalikan" in response.data
    with sqlite3.connect(app.config["DATABASE"]) as db: assert db.execute("SELECT stock FROM tools WHERE id=1").fetchone()[0]==5

def test_persistence(tmp_path):
    from app import create_app
    path=str(tmp_path/"durable.sqlite3"); a=create_app({"TESTING":True,"DATABASE":path,"SECRET_KEY":"test","ADMIN_USERNAME":"admin","ADMIN_PASSWORD":"test-password"})
    ca=a.test_client()
    with ca.session_transaction() as session: session["admin_id"]=1; session["csrf_token"]="test-csrf"
    ca.post("/borrow",data=payload()); b=create_app({"TESTING":True,"DATABASE":path,"SECRET_KEY":"test","ADMIN_USERNAME":"admin","ADMIN_PASSWORD":"test-password"})
    c=b.test_client()
    with c.session_transaction() as session: session["admin_id"]=1; session["csrf_token"]="test-csrf"
    assert b"Ayu" in c.get("/activity").data

def test_monitoring_and_smoke(client):
    assert client.get("/health").json["status"]=="ok"
    assert client.get("/ready").json["database"]=="ok"
    assert client.get("/version").json["version"]=="1.1.0"
    assert "p95_latency_ms" in client.get("/metrics").json
    assert client.get("/health").headers["X-Request-ID"]
    assert client.post("/borrow",data=payload(),follow_redirects=True).status_code==200

def test_metrics_rates_handle_zero_and_count_server_errors(app,client):
    app.add_url_rule("/_test/metrics-error",view_func=lambda: ("test failure",503),endpoint="test_metrics_error")
    empty=client.get("/metrics").json
    assert empty["requests"]==0 and empty["errors"]==0
    assert empty["error_rate"] is None and empty["success_rate"] is None
    assert empty["scope"]=="worker-local" and empty["worker_pid"]>0
    assert client.get("/login").status_code==200
    assert client.get("/_test/metrics-error").status_code==503
    assert client.get("/does-not-exist").status_code==404
    measured=client.get("/metrics").json
    assert measured["requests"]==3 and measured["errors"]==1
    assert measured["error_rate"]==0.3333 and measured["success_rate"]==0.6667
    assert measured["error_definition"]=="HTTP 5xx"
    assert measured["denominator"]==measured["requests"]

def test_request_log_is_json_with_required_fields(app,client,caplog):
    request_id="test-request-123"
    with caplog.at_level(logging.INFO,logger=app.logger.name):
        response=client.get("/health",headers={"X-Request-ID":request_id})
    record=next(item for item in caplog.records if item.name==app.logger.name and item.getMessage()=="request")
    handler=next(item for item in app.logger.handlers if isinstance(item,logging.StreamHandler))
    event=json.loads(handler.format(record))
    assert response.headers["X-Request-ID"]==request_id
    assert event["request_id"]==request_id and event["route"]=="/health"
    assert event["status"]==200 and isinstance(event["duration_ms"],(int,float))

def test_catalog_search_category_and_availability(client):
    response=client.get("/tools?q=Python&category=Teknologi")
    assert b"BK-006" in response.data
    assert b"BK-001" not in response.data
    client.post("/borrow",data=payload(tool_id="1",quantity="5"))
    out=client.get("/tools?availability=out")
    assert b"BK-001" in out.data and b"book-laskar-pelangi.svg" in out.data

def test_activity_search_and_date_filters(client):
    from datetime import date
    today=date.today().isoformat()
    client.post("/borrow",data=payload(borrower_name="Nadia",borrower_identity="NIM-7788"))
    found=client.get(f"/activity?q=NIM-7788&date_from={today}&date_to={today}")
    assert b"Nadia" in found.data
    assert b"Ayu" not in found.data

def test_overdue_filter_and_status_badge(client):
    from datetime import date, timedelta
    yesterday=(date.today()-timedelta(days=1)).isoformat()
    client.post("/borrow",data=payload(borrow_date=yesterday,expected_return_date=yesterday))
    from datetime import date
    tomorrow=(date.today()+timedelta(days=1)).isoformat()
    client.post("/borrow",data=payload(borrower_name="Budi",tool_id="2",borrow_date=date.today().isoformat(),expected_return_date=tomorrow))
    overdue=client.get("/activity?status=Terlambat")
    assert b"Terlambat" in overdue.data and b"Ayu" in overdue.data
    assert b"Budi" not in overdue.data and b"status-badge late" in overdue.data


def test_login_success_and_failure(app):
    client=app.test_client(); page=client.get("/login"); assert page.status_code==200
    with client.session_transaction() as session: token=session["csrf_token"]
    bad=client.post("/login",data={"username":"admin","password":"salah","csrf_token":token})
    assert b"tidak sesuai" in bad.data
    with client.session_transaction() as session: token=session["csrf_token"]
    good=client.post("/login",data={"username":"admin","password":"test-password","csrf_token":token})
    assert good.status_code==302 and good.location.endswith("/")

def test_protected_pages_and_csrf(app):
    client=app.test_client()
    assert client.get("/").status_code==302 and client.get("/tools").status_code==302
    assert client.get("/borrow").status_code==302 and client.get("/activity").status_code==302
    logged=app.test_client(); logged.get("/login")
    with logged.session_transaction() as session: session["admin_id"]=1
    response=logged.post("/activity/1/return")
    assert response.status_code==400

def test_borrowing_detail(client):
    client.post("/borrow",data=payload()); response=client.get("/activity/1")
    assert response.status_code==200 and b"Sistem Informasi" in response.data and b"Keperluan akademik" in response.data


def test_old_database_migrates_without_losing_rows(tmp_path):
    import sqlite3
    from app import create_app
    path=str(tmp_path/"legacy.sqlite3")
    with sqlite3.connect(path) as db:
        db.executescript("CREATE TABLE tools(id INTEGER PRIMARY KEY,code TEXT UNIQUE NOT NULL,name TEXT NOT NULL,category TEXT NOT NULL,description TEXT NOT NULL,stock INTEGER NOT NULL CHECK(stock>=0),created_at TEXT DEFAULT CURRENT_TIMESTAMP); CREATE TABLE borrowings(id INTEGER PRIMARY KEY,borrower_name TEXT NOT NULL,borrower_identity TEXT NOT NULL,tool_id INTEGER NOT NULL REFERENCES tools(id),quantity INTEGER NOT NULL CHECK(quantity>0),borrow_date TEXT NOT NULL,expected_return_date TEXT NOT NULL,actual_return_date TEXT,status TEXT NOT NULL CHECK(status IN ('Dipinjam','Dikembalikan')),created_at TEXT DEFAULT CURRENT_TIMESTAMP); INSERT INTO tools(code,name,category,description,stock) VALUES('OLD-1','Alat Lama','Uji','Data lama',4); INSERT INTO borrowings(borrower_name,borrower_identity,tool_id,quantity,borrow_date,expected_return_date,status) VALUES('Rina','NIM1',1,1,'2026-12-01','2026-12-02','Dipinjam');")
    create_app({"TESTING":True,"DATABASE":path,"SECRET_KEY":"test"})
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT name FROM tools WHERE code='OLD-1'").fetchone()[0]=="Alat Lama"
        assert db.execute("SELECT borrower_name,study_program,purpose FROM borrowings WHERE id=1").fetchone()==("Rina","","")

