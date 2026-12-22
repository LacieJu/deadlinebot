"""Flask backend for DeadlineBot; frontend calls JSON endpoints without rerendering the page."""
import os, secrets, json, time, re, threading, datetime as dt, hmac
from datetime import timedelta
from functools import lru_cache
from flask import Flask, request, session, jsonify, render_template, g
from bot import Bot, HELP
from train import huan_luyen
from nlp import bay_gio
from llm import Gemini
from storage import connect_db

app=Flask(__name__)
PRODUCTION=os.environ.get("RENDER","").lower()=="true"
secret=os.environ.get("SECRET_KEY","")
if PRODUCTION and len(secret)<32: raise RuntimeError("Set SECRET_KEY (32+ characters) on Render.")
app.config.update(SECRET_KEY=secret or secrets.token_hex(32), MAX_CONTENT_LENGTH=16384,
                  SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SECURE=PRODUCTION,
                  SESSION_COOKIE_SAMESITE="Lax",PERMANENT_SESSION_LIFETIME=timedelta(days=7))
locks=[threading.Lock() for _ in range(32)]
AUTH_LOCK=threading.Lock()
auth_attempts={}

@lru_cache(maxsize=1)
def model(): return huan_luyen()

def db():
    if "db" not in g: g.db=connect_db()
    return g.db

@app.teardown_appcontext
def close_db(_error=None):
    c=g.pop("db",None)
    if c is not None: c.close()

def bot():
    return Bot(model=model(),chu=session.get("user",""),gemini=Gemini(),connection=db())

def csrf():
    if not session.get("csrf"): session["csrf"]=secrets.token_urlsafe(32)
    return session["csrf"]

def fail(message,status=400): return jsonify(error=message),status

@app.before_request
def guard():
    if request.method in ("POST","PUT","PATCH","DELETE"):
        sent=request.headers.get("X-CSRF-Token","")
        expected=session.get("csrf","")
        if not expected or not hmac.compare_digest(sent,expected): return fail("Phiên đã hết hạn, tải lại trang nhé.",403)

@app.after_request
def headers(res):
    res.headers["X-Content-Type-Options"]="nosniff"
    res.headers["Referrer-Policy"]="same-origin"
    res.headers["X-Frame-Options"]="DENY"
    res.headers["Content-Security-Policy"]="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
    if request.path.startswith("/api/") or request.path=="/": res.headers["Cache-Control"]="no-store"
    return res

@app.errorhandler(413)
def too_big(_):return fail("Nội dung quá dài.",413)

@app.errorhandler(500)
def server_error(_):
    return fail("Hệ thống đang gặp lỗi. Bạn thử lại sau nhé.",500)

def payload():
    v=request.get_json(silent=True)
    return v if isinstance(v,dict) else {}

def new_session(user):
    cutoff=int(time.time())-7*86400
    stale=db().execute("SELECT sid,chu FROM web_session WHERE updated < ?",(cutoff,)).fetchall()
    for old_sid,old_user in stale:
        if old_user.startswith("khach:"): db().execute("DELETE FROM viec WHERE chu=?",(old_user,))
        db().execute("DELETE FROM web_session WHERE sid=? AND chu=?",(old_sid,old_user))
    db().commit()
    session.clear()
    session["user"]=user;session["sid"]=secrets.token_urlsafe(24);session.permanent=not user.startswith("khach:")
    db().execute("INSERT INTO web_session(sid,chu,context,history,dang_cho,updated) VALUES(?,?,?,?,?,?)",
                 (session["sid"],user,"{}",json.dumps([["assistant",HELP]],ensure_ascii=False),"null",int(time.time())))
    db().commit()
    return csrf()

def state():
    row=db().execute("SELECT context,history,dang_cho FROM web_session WHERE sid=? AND chu=?",
                     (session.get("sid",""),session.get("user",""))).fetchone()
    if not row: return None
    return tuple(json.loads(x) for x in row)

def save_state(ctx,history,pending):
    db().execute("UPDATE web_session SET context=?,history=?,dang_cho=?,updated=? WHERE sid=? AND chu=?",
                (json.dumps(ctx,ensure_ascii=False),json.dumps(history[-80:],ensure_ascii=False),json.dumps(pending,ensure_ascii=False),
                 int(time.time()),session["sid"],session["user"]))
    db().commit()

def user_info():
    u=session.get("user","")
    return {"name":"Khách" if u.startswith("khach:") else u,"guest":u.startswith("khach:")}

def task_list(b):
    now=bay_gio();out=[]
    for i,ten,ngay,gio,ut,xong in b.ds():
        end=dt.datetime.fromisoformat(ngay+" "+gio)
        d=(end.date()-now.date()).days
        status="Đã hoàn thành" if xong else ("Quá hạn" if end<now else ("Hôm nay" if d==0 else f"Còn {d} ngày"))
        out.append(dict(id=i,name=ten,date=ngay,time=gio,priority=ut,done=bool(xong),status=status))
    return out

def response_state():
    stored=state()
    if stored is None:
        session.clear()
        return jsonify(user=None,csrf=csrf())
    return jsonify(user=user_info(),csrf=csrf(),history=stored[1],tasks=task_list(bot()))

@app.get("/")
def home(): return render_template("index.html",csrf=csrf())

@app.get("/healthz")
def health(): return {"ok":True}

@app.route("/api/session",methods=["GET","POST"])
def current():
    # A full page load posts with a valid CSRF token. Temporary guest sessions
    # are discarded on reload; registered sessions and records stay intact.
    if request.method=="POST" and session.get("user","").startswith("khach:"):
        return logout()
    if not session.get("user"):return jsonify(user=None,csrf=csrf())
    return response_state()

def rate_limited():
    # Demo rate limit per IP, one worker; no forwarded-IP trust needed for correctness.
    ip=request.remote_addr or "unknown"
    now=time.monotonic()
    with AUTH_LOCK:
        expired=[k for k,v in auth_attempts.items() if now-v[0]>60]
        for k in expired: auth_attempts.pop(k,None)
        start,n=auth_attempts.get(ip,(now,0))
        auth_attempts[ip]=(start,n+1)
        return n>=12

@app.post("/api/auth")
def auth():
    if rate_limited():return fail("Bạn thử lại sau một phút nhé.",429)
    if session.get("user"):return fail("Bạn cần đăng xuất trước.",409)
    data=payload();mode=data.get("mode")
    name=data.get("username","");password=data.get("password","")
    if not isinstance(name,str) or not isinstance(password,str):return fail("Thông tin chưa hợp lệ.")
    name=name.strip().lower()
    if mode not in ("login","register") or not name or len(name)>40 or len(password)>128 or name.startswith("khach:"):
        return fail("Thông tin chưa hợp lệ.")
    b=bot()
    if mode=="register":
        if not re.fullmatch(r"[\w.-]{3,40}",name) or len(password)<6:return fail("Tên cần 3–40 ký tự, không có khoảng trắng; mật khẩu ít nhất 6 ký tự.")
        if password!=data.get("confirm"):return fail("Hai mật khẩu chưa khớp.")
        if not b.dang_ky(name,password):return fail("Tên đăng nhập đã được dùng.",409)
    elif not b.dang_nhap(name,password):return fail("Sai tên đăng nhập hoặc mật khẩu.",401)
    new_session(name)
    return response_state()

@app.post("/api/guest")
def guest():
    if session.get("user"):return fail("Bạn cần đăng xuất trước.",409)
    if rate_limited():return fail("Bạn thử lại sau một phút nhé.",429)
    new_session("khach:"+secrets.token_hex(16))
    return response_state()

@app.post("/api/logout")
def logout():
    u=session.get("user","");sid=session.get("sid","")
    if u:
        # Serialize reset/logout with any in-flight chat/action for the same session.
        with locks[hash(sid)%len(locks)]:
            if u.startswith("khach:"): db().execute("DELETE FROM viec WHERE chu=?",(u,))
            db().execute("DELETE FROM web_session WHERE sid=? AND chu=?",(sid,u));db().commit()
    session.clear()
    return jsonify(user=None,csrf=csrf())

@app.post("/api/chat")
def chat():
    if not session.get("user"):return fail("Hãy đăng nhập trước.",401)
    msg=payload().get("message","")
    if not isinstance(msg,str) or not 1<=len(msg.strip())<=1500:return fail("Nhập từ 1 đến 1500 ký tự.")
    with locks[hash(session["sid"])%len(locks)]:
        stored=state()
        if stored is None:return fail("Phiên đã hết hạn.",401)
        ctx,history,pending=stored
        b=bot();b.context=ctx;b.dang_cho=pending
        reply=b.tra_loi(msg.strip(),history=history)
        history += [["user",msg.strip()],["assistant",reply]]
        save_state(b.context,history,b.dang_cho)
        return jsonify(reply=reply,tasks=task_list(b))

@app.post("/api/tasks/<int:i>/<action>")
def task_action(i,action):
    if not session.get("user"):return fail("Hãy đăng nhập trước.",401)
    if action not in ("complete","delete"):return fail("Yêu cầu chưa hợp lệ.",400)
    with locks[hash(session["sid"])%len(locks)]:
        stored=state()
        if stored is None:return fail("Phiên đã hết hạn.",401)
        b=bot()
        if not b.ds("so=?",(i,)):return fail("Không tìm thấy công việc.",404)
        if action=="complete":b.xong_viec(i)
        else:b.xoa_viec(i)
        save_state({},stored[1],None)
        return jsonify(tasks=task_list(b))

if __name__=="__main__":
    app.run(host="127.0.0.1",port=int(os.environ.get("PORT",5000)),debug=False)
