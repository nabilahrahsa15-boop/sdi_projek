import json, logging, os, sqlite3, time, uuid
from datetime import date, datetime, timedelta, timezone
from functools import wraps
from secrets import compare_digest, token_urlsafe
from flask import Flask, abort, flash, g, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

SEED = [
("BK-001","Laskar Pelangi","Fiksi","Novel karya Andrea Hirata tentang persahabatan dan pendidikan.",5),
("BK-002","Bumi","Fiksi","Novel fantasi karya Tere Liye.",3),
("BK-003","Laut Bercerita","Fiksi","Novel karya Leila S. Chudori.",6),
("BK-004","Atomic Habits","Pengembangan Diri","Panduan membangun kebiasaan baik karya James Clear.",4),
("BK-005","Filosofi Teras","Filsafat","Pengantar filsafat Stoikisme karya Henry Manampiring.",5),
("BK-006","Pemrograman Python","Teknologi","Buku pengantar pemrograman Python.",3),
("BK-007","Bumi Manusia","Sastra","Novel karya Pramoedya Ananta Toer.",4),
("BK-008","Dasar-Dasar Akuntansi","Pendidikan","Buku pengantar akuntansi dasar.",2)]
BOOK_COVERS = {"BK-001":"book-laskar-pelangi.svg","BK-002":"book-bumi.svg","BK-003":"book-laut-bercerita.svg","BK-004":"book-atomic-habits.svg","BK-005":"book-filosofi-teras.svg","BK-006":"book-python.svg","BK-007":"book-bumi-manusia.svg","BK-008":"book-akuntansi.svg"}
TOOL_IMAGES = BOOK_COVERS
class JSONFormatter(logging.Formatter):
    def format(self, record):
        return json.dumps({"time":datetime.now(timezone.utc).isoformat().replace("+00:00","Z"),"service":"sistem-peminjaman-buku",
          "level":record.levelname,"message":record.getMessage(),**getattr(record,"fields",{})})

def load_local_env():
    path=os.path.join(os.path.dirname(os.path.abspath(__file__)),".env")
    try:
        with open(path,encoding="utf-8") as env_file:
            for raw in env_file:
                line=raw.strip()
                if not line or line.startswith("#") or "=" not in line: continue
                key,value=line.split("=",1); key=key.strip(); value=value.strip().strip("\"'")
                if key and key not in os.environ: os.environ[key]=value
    except FileNotFoundError: pass

def create_app(config=None):
    load_local_env()
    app=Flask(__name__)
    app.config.update(SECRET_KEY=os.getenv("SECRET_KEY") or os.urandom(32),
      DATABASE=os.getenv("DATABASE_PATH",os.path.join(app.instance_path,"borrowings.sqlite3")),
      APP_VERSION=os.getenv("APP_VERSION","1.1.0"),GIT_COMMIT=os.getenv("GIT_COMMIT","unknown"),
      ADMIN_USERNAME=os.getenv("ADMIN_USERNAME",""),ADMIN_PASSWORD=os.getenv("ADMIN_PASSWORD",""),
      SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
      SESSION_COOKIE_SECURE=os.getenv("SESSION_COOKIE_SECURE","false").lower() == "true")
    if config: app.config.update(config)
    if not app.testing and (not isinstance(app.config["SECRET_KEY"],(str,bytes)) or len(app.config["SECRET_KEY"])<32):
        raise RuntimeError("SECRET_KEY must contain at least 32 characters outside tests.")
    if bool(app.config["ADMIN_USERNAME"]) != bool(app.config["ADMIN_PASSWORD"]):
        raise RuntimeError("Set both ADMIN_USERNAME and ADMIN_PASSWORD to initialize an admin.")
    if app.config["ADMIN_PASSWORD"] and len(app.config["ADMIN_PASSWORD"])<12:
        raise RuntimeError("ADMIN_PASSWORD must contain at least 12 characters.")
    os.makedirs(os.path.dirname(os.path.abspath(app.config["DATABASE"])),exist_ok=True)
    app.logger.handlers.clear()
    h = logging.StreamHandler()
    h.setFormatter(JSONFormatter())
    app.logger.addHandler(h)
    app.logger.setLevel(logging.INFO)
    app.extensions["metrics"]={"count":0,"errors":0,"durations":[]}
    def db():
        c=sqlite3.connect(app.config["DATABASE"],timeout=10); c.row_factory=sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON"); return c
    with db() as c:
        c.executescript("""CREATE TABLE IF NOT EXISTS tools(id INTEGER PRIMARY KEY,code TEXT UNIQUE NOT NULL,name TEXT NOT NULL,
          category TEXT NOT NULL,description TEXT NOT NULL,stock INTEGER NOT NULL CHECK(stock>=0),created_at TEXT DEFAULT CURRENT_TIMESTAMP);
          CREATE TABLE IF NOT EXISTS borrowings(id INTEGER PRIMARY KEY,borrower_name TEXT NOT NULL,borrower_identity TEXT NOT NULL,
          tool_id INTEGER NOT NULL REFERENCES tools(id),quantity INTEGER NOT NULL CHECK(quantity>0),purpose TEXT NOT NULL DEFAULT '',borrow_date TEXT NOT NULL,
          expected_return_date TEXT NOT NULL,actual_return_date TEXT,status TEXT NOT NULL CHECK(status IN ('Dipinjam','Dikembalikan')),
          created_at TEXT DEFAULT CURRENT_TIMESTAMP);""")
        c.execute("BEGIN IMMEDIATE")
        columns={row[1] for row in c.execute("PRAGMA table_info(borrowings)")}
        if "study_program" not in columns: c.execute("ALTER TABLE borrowings ADD COLUMN study_program TEXT NOT NULL DEFAULT ''")
        if "purpose" not in columns: c.execute("ALTER TABLE borrowings ADD COLUMN purpose TEXT NOT NULL DEFAULT ''")
        c.execute("CREATE TABLE IF NOT EXISTS admins(id INTEGER PRIMARY KEY,username TEXT UNIQUE NOT NULL,password_hash TEXT NOT NULL,created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
        admin_user=app.config["ADMIN_USERNAME"].strip(); admin_password=app.config["ADMIN_PASSWORD"]
        if admin_user and admin_password:
            c.execute("INSERT OR IGNORE INTO admins(username,password_hash) VALUES(?,?)",(admin_user,generate_password_hash(admin_password)))
        legacy_codes=("ELK-001","ELK-002","AKS-001","MM-001","MM-002","AUD-001","AUD-002","AKS-002")
        for old_code, seed in zip(legacy_codes,SEED):
            if not c.execute("SELECT 1 FROM tools WHERE code=?",(seed[0],)).fetchone():
                c.execute("UPDATE tools SET code=?,name=?,category=?,description=? WHERE code=?",(seed[0],seed[1],seed[2],seed[3],old_code))
        c.executemany("INSERT INTO tools(code,name,category,description,stock) VALUES(?,?,?,?,?) ON CONFLICT(code) DO UPDATE SET name=excluded.name,category=excluded.category,description=excluded.description",SEED)
    @app.before_request
    def begin():
        g.request_id=request.headers.get("X-Request-ID",str(uuid.uuid4()))[:100]; g.started=time.perf_counter()
    @app.after_request
    def finish(resp):
        ms=(time.perf_counter()-g.started)*1000; resp.headers["X-Request-ID"]=g.request_id
        if request.endpoint not in ("health","ready","version","metrics"):
            m=app.extensions["metrics"]; m["count"]+=1; m["errors"]+=resp.status_code>=500
            m["durations"]=(m["durations"]+[ms])[-1000:]
        app.logger.info("request",extra={"fields":{"request_id":g.request_id,"route":request.path,
          "status":resp.status_code,"duration_ms":round(ms,2)}}); return resp
    def with_db(fn):
        from functools import wraps
        @wraps(fn)
        def run(*a,**kw):
            g.db=db()
            try: return fn(*a,**kw)
            finally: g.db.close()
        return run
    @app.context_processor
    def common_template_values():
        if "csrf_token" not in session: session["csrf_token"]=token_urlsafe(32)
        return {"now_label": date.today().strftime("%d %B %Y"), "now_iso": date.today().isoformat(), "csrf_token":session["csrf_token"]}
    def login_required(fn):
        @wraps(fn)
        def wrapped(*args,**kwargs):
            if not session.get("admin_id"): return redirect(url_for("login",next=request.path))
            return fn(*args,**kwargs)
        return wrapped
    @app.before_request
    def csrf_check():
        if request.method in ("POST","PUT","PATCH","DELETE"):
            expected=session.get("csrf_token",""); supplied=request.form.get("csrf_token","")
            if not expected or not supplied or not compare_digest(expected,supplied): abort(400,"Token keamanan formulir tidak valid. Muat ulang halaman dan coba lagi.")
    def stats():
        return g.db.execute("""SELECT (SELECT count(*) FROM tools) types,
          ((SELECT coalesce(sum(stock),0) FROM tools)+(SELECT coalesce(sum(quantity),0) FROM borrowings WHERE status='Dipinjam')) stock,
          (SELECT coalesce(sum(stock),0) FROM tools) available,(SELECT count(*) FROM borrowings) total,
          (SELECT count(*) FROM borrowings WHERE status='Dipinjam') active,
          (SELECT count(*) FROM borrowings WHERE status='Dikembalikan') returned,
          (SELECT count(*) FROM borrowings WHERE status='Dipinjam' AND expected_return_date < date('now','localtime')) overdue""").fetchone()
    @app.get("/")
    @with_db
    @login_required
    def dashboard():
        latest=g.db.execute("SELECT b.*,t.name tool_name,t.code tool_code FROM borrowings b JOIN tools t ON t.id=b.tool_id ORDER BY b.id DESC LIMIT 8").fetchall()
        trend=[]
        for offset in range(6,-1,-1):
            day=date.today()-timedelta(days=offset)
            count=g.db.execute("SELECT count(*) FROM borrowings WHERE borrow_date=?",(day.isoformat(),)).fetchone()[0]
            trend.append({"label":day.strftime("%a"),"date":day.strftime("%d %b"),"count":count})
        trend_peak=max((item["count"] for item in trend),default=0)
        for item in trend:
            item["height"]=max(8,round(item["count"]/trend_peak*100)) if trend_peak else 8
        low_stock=g.db.execute("SELECT * FROM tools WHERE stock<=2 ORDER BY stock,category,name").fetchall()
        return render_template("dashboard.html",counts=stats(),latest=latest,trend=trend,low_stock=low_stock,book_covers=BOOK_COVERS)
    @app.get("/tools")
    @app.get("/books")
    @with_db
    @login_required
    def books():
        q=request.args.get("q","").strip(); cat=request.args.get("category","").strip(); availability=request.args.get("availability","").strip(); sql="SELECT t.*,t.stock+coalesce((SELECT sum(b.quantity) FROM borrowings b WHERE b.tool_id=t.id AND b.status='Dipinjam'),0) total_stock FROM tools t WHERE 1=1"; args=[]
        if q: sql+=" AND (name LIKE ? OR code LIKE ? OR description LIKE ?)"; args += [f"%{q}%"]*3
        if cat: sql+=" AND category=?"; args.append(cat)
        if availability=="available": sql+=" AND stock>0"
        elif availability=="out": sql+=" AND stock=0"
        rows=g.db.execute(sql+" ORDER BY category,name",args).fetchall()
        cats=g.db.execute("SELECT DISTINCT category FROM tools ORDER BY category").fetchall()
        available=g.db.execute("SELECT coalesce(sum(stock),0) FROM tools").fetchone()[0]
        total_types=g.db.execute("SELECT count(*) FROM tools").fetchone()[0]
        return render_template("tools.html",books=rows,categories=cats,q=q,category=cat,availability=availability,available=available,total_types=total_types,book_covers=BOOK_COVERS)
    @app.route("/borrow",methods=["GET","POST"])
    @with_db
    @login_required
    def borrow():
        if request.method=="POST":
            name=request.form.get("borrower_name","").strip(); ident=request.form.get("borrower_identity","").strip()
            try:
                tid=int(request.form.get("tool_id","")); qty=int(request.form.get("quantity",""))
                bd=date.fromisoformat(request.form.get("borrow_date","")); due=date.fromisoformat(request.form.get("expected_return_date",""))
            except (ValueError,TypeError):
                flash("Periksa buku, jumlah, dan tanggal.","danger"); return redirect(url_for("borrow"))
            program=request.form.get("study_program","").strip(); purpose=request.form.get("purpose","").strip()
            if not name or not ident or not program or not purpose: flash("Nama, NIM, program studi, dan keperluan wajib diisi.","danger"); return redirect(url_for("borrow"))
            if len(name)>120 or len(ident)>80 or len(program)>120 or len(purpose)>500: flash("Periksa batas panjang nama, NIM, program studi, dan keperluan.","danger"); return redirect(url_for("borrow"))
            if qty<1 or due<bd: flash("Jumlah minimal 1 dan tanggal kembali harus sesudah tanggal pinjam.","danger"); return redirect(url_for("borrow"))
            try:
                g.db.execute("BEGIN IMMEDIATE"); tool=g.db.execute("SELECT * FROM tools WHERE id=?",(tid,)).fetchone()
                if not tool or qty>tool["stock"]:
                    g.db.rollback(); flash("Buku tidak ditemukan atau stok tidak mencukupi.","danger"); return redirect(url_for("borrow"))
                g.db.execute("UPDATE tools SET stock=stock-? WHERE id=?",(qty,tid))
                g.db.execute("INSERT INTO borrowings(borrower_name,borrower_identity,study_program,purpose,tool_id,quantity,borrow_date,expected_return_date,status) VALUES(?,?,?,?,?,?,?,?,?)",
                  (name,ident,program,purpose,tid,qty,bd.isoformat(),due.isoformat(),"Dipinjam")); g.db.commit()
                flash("Peminjaman berhasil dicatat.","success"); return redirect(url_for("activity"))
            except sqlite3.Error:
                g.db.rollback(); app.logger.exception("borrow failed"); flash("Peminjaman gagal disimpan.","danger")
        books=g.db.execute("SELECT * FROM tools WHERE stock>0 ORDER BY name").fetchall()
        selected_id=request.args.get("tool",type=int)
        selected_book=next((item for item in books if item["id"]==selected_id),None)
        return render_template("borrow.html",books=books,today=date.today().isoformat(),selected_book=selected_book,book_covers=BOOK_COVERS)
    @app.get("/activity")
    @with_db
    @login_required
    def activity():
        status=request.args.get("status",""); q=request.args.get("q","").strip()
        date_from=request.args.get("date_from","").strip(); date_to=request.args.get("date_to","").strip()
        sql="SELECT b.*,t.name tool_name,t.code tool_code FROM borrowings b JOIN tools t ON t.id=b.tool_id WHERE 1=1"; args=[]
        if status=="Dipinjam": sql+=" AND b.status='Dipinjam'"
        elif status=="Dikembalikan": sql+=" AND b.status='Dikembalikan'"
        elif status=="Terlambat": sql+=" AND b.status='Dipinjam' AND b.expected_return_date < date('now','localtime')"
        if q:
            sql+=" AND (b.borrower_name LIKE ? OR b.borrower_identity LIKE ? OR t.name LIKE ? OR t.code LIKE ?)"
            args.extend([f"%{q}%"]*4)
        if date_from: sql+=" AND b.borrow_date>=?"; args.append(date_from)
        if date_to: sql+=" AND b.borrow_date<=?"; args.append(date_to)
        rows=g.db.execute(sql+" ORDER BY b.id DESC",args).fetchall()
        active=g.db.execute("SELECT count(*) FROM borrowings WHERE status='Dipinjam'").fetchone()[0]
        returned=g.db.execute("SELECT count(*) FROM borrowings WHERE status='Dikembalikan'").fetchone()[0]
        counts=stats()
        return render_template("activity.html",borrowings=rows,status=status,active=active,returned=returned,
          total=counts["total"],overdue=counts["overdue"],q=q,date_from=date_from,date_to=date_to,
          today=date.today().isoformat(),book_covers=BOOK_COVERS)
    @app.get("/activity/<int:bid>")
    @with_db
    @login_required
    def borrowing_detail(bid):
        row=g.db.execute("SELECT b.*,t.name tool_name,t.code tool_code,t.category FROM borrowings b JOIN tools t ON t.id=b.tool_id WHERE b.id=?",(bid,)).fetchone()
        if not row: abort(404)
        return render_template("borrowing_detail.html",borrowing=row,book_cover=BOOK_COVERS[row["tool_code"]])
    @app.post("/activity/<int:bid>/return")
    @with_db
    @login_required
    def return_tool(bid):
        try:
            g.db.execute("BEGIN IMMEDIATE"); row=g.db.execute("SELECT * FROM borrowings WHERE id=?",(bid,)).fetchone()
            if not row or row["status"]!="Dipinjam":
                g.db.rollback(); flash("Transaksi tidak ditemukan atau sudah dikembalikan.","warning"); return redirect(url_for("activity"))
            g.db.execute("UPDATE tools SET stock=stock+? WHERE id=?",(row["quantity"],row["tool_id"]))
            g.db.execute("UPDATE borrowings SET status='Dikembalikan',actual_return_date=? WHERE id=?",(date.today().isoformat(),bid))
            g.db.commit(); flash("Buku berhasil ditandai dikembalikan.","success")
        except sqlite3.Error:
            g.db.rollback(); app.logger.exception("return failed"); flash("Pengembalian gagal diproses.","danger")
        return redirect(url_for("activity"))
    @app.get("/health")
    def health(): return jsonify(status="ok")
    @app.route("/login",methods=["GET","POST"])
    @with_db
    def login():
        if request.method=="POST":
            username=request.form.get("username","").strip(); password=request.form.get("password","")
            admin=g.db.execute("SELECT * FROM admins WHERE username=?",(username,)).fetchone()
            if admin and check_password_hash(admin["password_hash"],password):
                session.clear(); session["admin_id"]=admin["id"]; session["admin_username"]=admin["username"]; session["csrf_token"]=token_urlsafe(32)
                target=request.args.get("next","")
                return redirect(target if target.startswith("/") and not target.startswith("//") and "\\" not in target else url_for("dashboard"))
            flash("Nama pengguna atau kata sandi tidak sesuai.","danger")
        return render_template("login.html")
    @app.post("/logout")
    def logout():
        session.clear(); return redirect(url_for("login"))
    @app.get("/ready")
    def ready():
        try:
            with db() as c: c.execute("SELECT 1").fetchone()
            return jsonify(status="ready",database="ok")
        except sqlite3.Error: return jsonify(status="not_ready",database="error"),503
    @app.get("/version")
    def version(): return jsonify(version=app.config["APP_VERSION"],commit=app.config["GIT_COMMIT"])
    @app.get("/metrics")
    def metrics():
        m=app.extensions["metrics"]; d=sorted(m["durations"]); p95=d[max(0,int(len(d)*.95+0.999)-1)] if d else 0
        error_rate=round(m["errors"]/m["count"],4) if m["count"] else None
        success_rate=round((m["count"]-m["errors"])/m["count"],4) if m["count"] else None
        return jsonify(requests=m["count"],errors=m["errors"],error_rate=error_rate,success_rate=success_rate,
          p95_latency_ms=round(p95,2),window="request/error rates since worker start; P95 over last 1000 measured requests",
          error_definition="HTTP 5xx",scope="worker-local",worker_pid=os.getpid(),denominator=m["count"])
    return app

if __name__=="__main__":
    create_app().run(host="0.0.0.0",port=int(os.getenv("PORT","5000")))
