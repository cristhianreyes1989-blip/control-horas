from flask import Flask, request, redirect, render_template_string, Response, abort
import os, sqlite3, csv, io, hmac, math
from datetime import date, datetime
app=Flask(__name__)
DB=os.getenv("DATABASE_PATH","horas.db")
@app.before_request
def auth():
    p=os.getenv("APP_PASSWORD")
    a=request.authorization
    if not p or not a or not hmac.compare_digest(a.username or "", "admin") or not hmac.compare_digest(a.password or "",p):
        return Response("Acceso protegido",401,{"WWW-Authenticate":'Basic realm="Control horas"'})
    if request.method=="POST" and request.headers.get("Origin") != request.host_url.rstrip("/").replace("http://","https://"):
        abort(403)
def db():
    c=sqlite3.connect(DB)
    c.execute("CREATE TABLE IF NOT EXISTS horas(id INTEGER PRIMARY KEY, fecha TEXT, nombre TEXT, salario REAL, divisor REAL, ingreso TEXT, salida TEXT, desayuno REAL, almuerzo REAL, ordinarias REAL, extras REAL, factor REAL, valor REAL)")
    return c
HTML="""<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Control-horas</title><style> *{box-sizing:border-box}body{margin:0;background:#f4f4f4;font:16px system-ui;color:#222}header{background:#e65c12;color:white;padding:24px}main{max-width:1000px;margin:auto;padding:16px}section{background:white;border-radius:16px;padding:20px;margin-bottom:16px}form{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px}label{display:grid;gap:6px}input,select,button{font:inherit;padding:12px;border:1px solid #ccc;border-radius:8px;width:100%}button,a.btn{background:#e65c12;color:white;border:0;padding:12px;border-radius:8px;text-decoration:none}table{border-collapse:collapse;white-space:nowrap}td,th{padding:10px;border-bottom:1px solid #ddd}.scroll{overflow:auto}</style><header><h1>Control-horas</h1>Control de jornadas y liquidación</header><main><section><h2>Nueva jornada</h2><form method="post"><label>Trabajador<input name="nombre" required></label><label>Fecha<input type="date" name="fecha" value="{{today}}" required></label><label>Salario mensual COP<input type="number" name="salario" min="1" required></label><label>Divisor mensual<input type="number" name="divisor" value="210" min="1" required></label><label>Ingreso<input type="time" name="ingreso" value="07:00" required></label><label>Salida<input type="time" name="salida" value="17:00" required></label><label>Desayuno (min)<input type="number" name="desayuno" value="15" min="0" required></label><label>Almuerzo (min)<input type="number" name="almuerzo" value="60" min="0" required></label><label>Jornada ordinaria (h)<input type="number" name="ordinarias" value="8" min="0" max="24" step="0.01" required></label><label>Tipo de extra<select name="factor"><option value="1.25">Diurna</option><option value="1.75">Nocturna</option><option value="2.15">Festiva diurna</option><option value="2.65">Festiva nocturna</option></select></label><button>Calcular y guardar</button></form><p>{{error}}</p><small>Descuente solo descansos no remunerados. Factores manuales de diciembre de 2026; no separa recargos mixtos.</small></section><section><h2>Consolidado mensual</h2><form method="get"><label>Mes<input type="month" name="mes" value="{{mes}}"></label><button>Consultar</button></form><p>Horas extras: <b>{{'%.2f'|format(h)}}</b> | Valor: <b>$ {{'{:,.0f}'.format(v)}}</b></p><a class="btn" href="/csv?mes={{mes}}">Exportar mes</a> <a class="btn" href="/csv?mes=todo">Respaldo CSV</a></section><section><h2>Historial</h2><div class="scroll"><table><tr>{% for t in ['Fecha','Nombre','Ingreso','Salida','Desayuno','Almuerzo','Hora base','Ordinarias','Extras','Valor','Acción'] %}<th>{{t}}</th>{% endfor %}</tr>{% for r in rows %}<tr>{% for x in [r[1],r[2],r[5],r[6],r[7],r[8],'%.2f'|format(r[3]/r[4]),'%.2f'|format(r[9]),'%.2f'|format(r[10]),'%.0f'|format(r[12])] %}<td>{{x}}</td>{% endfor %}<td><form method="post" action="/borrar/{{r[0]}}" onsubmit="return confirm('Eliminar jornada?')"><button>Eliminar</button></form></td></tr>{% endfor %}</table></div></section></main></html>"""
@app.route("/",methods=["GET","POST"])
def index():
    mes=request.args.get("mes",date.today().strftime("%Y-%m")); error=""
    with db() as c:
        if request.method=="POST":
            try:
                f=request.form; fecha=date.fromisoformat(f["fecha"]); a=datetime.strptime(f["ingreso"],"%H:%M"); b=datetime.strptime(f["salida"],"%H:%M")
                s,d,des,alm,o,fac=[float(f[k]) for k in ["salario","divisor","desayuno","almuerzo","ordinarias","factor"]]
                h=((b-a).total_seconds()%86400)/3600-(des+alm)/60
                if not all(math.isfinite(x) for x in [s,d,des,alm,o,fac]) or not(s>0 and d>0 and des>=0 and alm>=0 and 0<=o<=24 and h>=0 and fac in [1.25,1.75,2.15,2.65] and f["nombre"].strip()): raise ValueError()
                e=max(0,h-o)
                c.execute("INSERT INTO horas(fecha,nombre,salario,divisor,ingreso,salida,desayuno,almuerzo,ordinarias,extras,factor,valor) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",(str(fecha),f["nombre"],s,d,f["ingreso"],f["salida"],des,alm,min(o,h),e,fac,e*s/d*fac))
                c.commit(); return redirect("/?mes="+str(fecha)[:7])
            except (ValueError,KeyError,OverflowError): error="Revise los datos y descansos."
        rows=c.execute("SELECT * FROM horas WHERE substr(fecha,1,7)=? ORDER BY fecha DESC,id DESC",(mes,)).fetchall()
    return render_template_string(HTML,rows=rows,mes=mes,today=date.today().isoformat(),error=error,h=sum(r[10] for r in rows),v=sum(r[12] for r in rows))
@app.post("/borrar/<int:id>")
def borrar(id):
    with db() as c: c.execute("DELETE FROM horas WHERE id=?",(id,))
    return redirect("/")
@app.get("/csv")
def export():
    mes=request.args.get("mes","todo")
    with db() as c: rows=c.execute("SELECT * FROM horas" if mes=="todo" else "SELECT * FROM horas WHERE substr(fecha,1,7)=?",() if mes=="todo" else (mes,)).fetchall()
    out=io.StringIO(); w=csv.writer(out,delimiter=";"); w.writerow(["ID","Fecha","Nombre","Salario","Divisor","Ingreso","Salida","Desayuno","Almuerzo","Ordinarias","Extras","Factor","Valor"])
    for r in rows:
        w.writerow([("'"+x if isinstance(x,str) and x.startswith(("=","+","-","@","\t","\r")) else x) for x in r])
    return Response("\ufeff"+out.getvalue(),mimetype="text/csv",headers={"Content-Disposition":"attachment; filename=horas.csv"})
