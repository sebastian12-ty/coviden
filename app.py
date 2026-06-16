"""
╔══════════════════════════════════════════════════════════════╗
║   COVIDEN DENTAL — Sistema Completo v4.0 PREMIUM            ║
║   Scan IA : Google Gemini 1.5 Flash                         ║
║   Chatbot : Groq  llama-3.3-70b-versatile                   ║
║   Extras  : Citas, Gamificacion, PWA, Reportes              ║
╠══════════════════════════════════════════════════════════════╣
║  pip install flask google-generativeai groq fpdf2           ║
║              openpyxl Pillow Werkzeug                       ║
║  python app.py  →  http://localhost:5000                    ║
╚══════════════════════════════════════════════════════════════╝
"""

from flask import (Flask, render_template, request, jsonify,
                   redirect, url_for, session, flash, send_file)
import sqlite3, json, os, base64, re, io, hashlib, warnings
from datetime import datetime, timedelta
from functools import wraps
from werkzeug.security import generate_password_hash, check_password_hash

# ── GOOGLE GEMINI ──────────────────────────────────────────────
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "AIzaSyDHdvaQdzDNjSep57IPVkVapXa4paKy0Pg")
GEMINI_MODEL   = os.getenv("GEMINI_MODEL", "gemini-flash-latest")

try:
    from google import genai as google_genai
    from google.genai import types as genai_types
    gemini_client = google_genai.Client(api_key=GEMINI_API_KEY)
    GEMINI_SDK = "google-genai"
except ImportError:
    warnings.filterwarnings("ignore", message=".*google\\.generativeai.*", category=FutureWarning)
    import google.generativeai as legacy_genai
    legacy_genai.configure(api_key=GEMINI_API_KEY)
    gemini_model = legacy_genai.GenerativeModel(GEMINI_MODEL)
    GEMINI_SDK = "google-generativeai"

# ── GROQ AI ────────────────────────────────────────────────────
from groq import Groq
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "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")
GROQ_MODEL   = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
groq_client  = Groq(api_key=GROQ_API_KEY)

def generate_gemini_scan(img_bytes):
    if GEMINI_SDK == "google-genai":
        response = gemini_client.models.generate_content(
            model=GEMINI_MODEL,
            contents=[
                SCAN_PROMPT,
                genai_types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg")
            ],
        )
        return response.text or ""

    response = gemini_model.generate_content([
        SCAN_PROMPT,
        {"mime_type":"image/jpeg","data":img_bytes}
    ])
    return response.text or ""

# ── FLASK ──────────────────────────────────────────────────────
app = Flask(__name__)
app.secret_key = "coviden_v4_ultra_secret_2024"
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024

ADMIN_USER = "admin"
ADMIN_PASS = "coviden2024"

# ══════════════════════════════════════════════════════════════
#  BASE DE DATOS
# ══════════════════════════════════════════════════════════════
DB = "coviden.db"

def get_db():
    db = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    return db

def init_db():
    db = get_db()
    db.executescript("""
    CREATE TABLE IF NOT EXISTS pacientes (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre        TEXT NOT NULL,
        apellido      TEXT NOT NULL,
        email         TEXT UNIQUE NOT NULL,
        telefono      TEXT,
        dni           TEXT,
        fecha_nac     TEXT,
        password_hash TEXT NOT NULL,
        foto_perfil   TEXT,
        puntos        INTEGER DEFAULT 0,
        nivel         TEXT DEFAULT 'Bronce',
        tema          TEXT DEFAULT 'light',
        created_at    TEXT DEFAULT (datetime('now','localtime'))
    );
    CREATE TABLE IF NOT EXISTS escaneos (
        id             INTEGER PRIMARY KEY AUTOINCREMENT,
        paciente_id    INTEGER REFERENCES pacientes(id),
        nombre_libre   TEXT,
        email_libre    TEXT,
        telefono_libre TEXT,
        foto_base64    TEXT,
        expresion      TEXT,
        puntuacion     INTEGER,
        nivel_urgencia TEXT,
        diagnostico    TEXT,
        tratamientos   TEXT,
        hallazgos      TEXT,
        mensaje        TEXT,
        created_at     TEXT DEFAULT (datetime('now','localtime'))
    );
    CREATE TABLE IF NOT EXISTS citas (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        paciente_id  INTEGER REFERENCES pacientes(id),
        nombre_libre TEXT,
        email_libre  TEXT,
        tel_libre    TEXT,
        servicio     TEXT NOT NULL,
        fecha        TEXT NOT NULL,
        hora         TEXT NOT NULL,
        motivo       TEXT,
        estado       TEXT DEFAULT 'pendiente',
        notas_doctor TEXT,
        created_at   TEXT DEFAULT (datetime('now','localtime'))
    );
    CREATE TABLE IF NOT EXISTS pagos (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        paciente_id  INTEGER REFERENCES pacientes(id),
        nombre_libre TEXT,
        cita_id      INTEGER REFERENCES citas(id),
        servicio     TEXT NOT NULL,
        monto        REAL NOT NULL,
        metodo       TEXT NOT NULL,
        estado       TEXT DEFAULT 'pendiente',
        referencia   TEXT,
        captura_b64  TEXT,
        notas        TEXT,
        created_at   TEXT DEFAULT (datetime('now','localtime'))
    );
    CREATE TABLE IF NOT EXISTS chat_mensajes (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        paciente_id INTEGER REFERENCES pacientes(id),
        rol         TEXT NOT NULL,
        contenido   TEXT NOT NULL,
        created_at  TEXT DEFAULT (datetime('now','localtime'))
    );
    CREATE TABLE IF NOT EXISTS resenas (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        paciente_id INTEGER REFERENCES pacientes(id),
        nombre      TEXT NOT NULL,
        servicio    TEXT NOT NULL,
        estrellas   INTEGER NOT NULL CHECK(estrellas BETWEEN 1 AND 5),
        comentario  TEXT,
        util_si     INTEGER DEFAULT 0,
        util_no     INTEGER DEFAULT 0,
        created_at  TEXT DEFAULT (datetime('now','localtime'))
    );
    CREATE TABLE IF NOT EXISTS votos (
        resena_id   INTEGER,
        session_key TEXT,
        PRIMARY KEY(resena_id, session_key)
    );
    CREATE TABLE IF NOT EXISTS notificaciones (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        paciente_id INTEGER REFERENCES pacientes(id),
        tipo        TEXT,
        titulo      TEXT,
        mensaje     TEXT,
        leida       INTEGER DEFAULT 0,
        created_at  TEXT DEFAULT (datetime('now','localtime'))
    );
    CREATE TABLE IF NOT EXISTS inventario (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre      TEXT NOT NULL,
        categoria   TEXT NOT NULL,
        cantidad    INTEGER DEFAULT 0,
        unidad      TEXT,
        minimo      INTEGER DEFAULT 5,
        precio_unit REAL DEFAULT 0,
        created_at  TEXT DEFAULT (datetime('now','localtime'))
    );
    """)
    db.commit()
    db.close()

# ── AUTH ───────────────────────────────────────────────────────
def admin_required(f):
    @wraps(f)
    def dec(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("admin_login"))
        return f(*args, **kwargs)
    return dec

def login_required(f):
    @wraps(f)
    def dec(*args, **kwargs):
        if not session.get("pid"):
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return dec

def current_patient():
    pid = session.get("pid")
    if not pid: return None
    db = get_db()
    p = db.execute("SELECT * FROM pacientes WHERE id=?", (pid,)).fetchone()
    db.close()
    return p

def add_points(pid, pts, motivo="Acción"):
    """Añade puntos y actualiza nivel."""
    if not pid: return
    db = get_db()
    db.execute("UPDATE pacientes SET puntos=puntos+? WHERE id=?", (pts, pid))
    row = db.execute("SELECT puntos FROM pacientes WHERE id=?", (pid,)).fetchone()
    total = row["puntos"] if row else 0
    nivel = "Bronce" if total < 100 else "Plata" if total < 300 else "Oro" if total < 600 else "Diamante"
    db.execute("UPDATE pacientes SET nivel=? WHERE id=?", (nivel, pid))
    db.execute("INSERT INTO notificaciones (paciente_id,tipo,titulo,mensaje) VALUES (?,?,?,?)",
               (pid, "puntos", f"+{pts} puntos", f"Ganaste {pts} puntos por: {motivo}"))
    db.commit(); db.close()

# ══════════════════════════════════════════════════════════════
#  PROMPTS IA
# ══════════════════════════════════════════════════════════════
SCAN_PROMPT = """Eres un asistente dental especializado de COVIDEN Dental, Lima, Peru.
Analiza CUIDADOSAMENTE la imagen dental/boca proporcionada.

Responde UNICAMENTE con JSON valido, sin markdown ni texto extra:
{
  "es_dental": true,
  "expresion": "sonrisa amplia",
  "puntuacion": 7,
  "nivel_urgencia": "media",
  "hallazgos": ["Hallazgo 1", "Hallazgo 2"],
  "tratamientos": [
    {"nombre":"Blanqueamiento","descripcion":"Descripcion breve.","precio":"S/ 350","prioridad":"rutina"}
  ],
  "diagnostico": "Parrafo diagnostico profesional.",
  "mensaje": "Mensaje empatico y motivador.",
  "recomendaciones_casa": ["Cepilla 3 veces al dia","Usa hilo dental diariamente"]
}

Reglas:
- Si NO ves dientes/boca: es_dental: false, tratamientos: []
- puntuacion: 1(muy malo) a 10(excelente)
- nivel_urgencia: baja | media | alta | urgente
- prioridad: rutina | pronto | inmediata
- Maximo 4 tratamientos relevantes, precios en soles peruanos (S/)
- recomendaciones_casa: 3-4 tips practicos para el paciente
"""

CHAT_SYSTEM = """Eres el asistente virtual de COVIDEN Dental (Comas, Lima, Peru).
Nombre del asistente: Covi

DATOS CLINICOS:
- Direccion: Av. Universitaria 8156, Comas, Lima
- Tel: (01) 123-4567 | WhatsApp: 944 439 324 | Email: contacto@coviden.com
- Horario: Lun-Sab 9am-8pm (domingos cerrado)
- Dr. Sergio Castillo Quispe - Odontologo Principal (+20 anios exp.)
- RUC: 20554909702 | Fundada: Oct 2013

SERVICIOS Y PRECIOS:
- Consulta General: S/ 40
- Limpieza Dental: S/ 80 (cada 6 meses)
- Blanqueamiento: S/ 350
- Ortodoncia metalica: S/ 2,500 | ceramica: S/ 3,200 | invisible: S/ 4,500
- Implantes: desde S/ 1,800
- Rehabilitacion Oral: segun evaluacion
- Radiografia dental: S/ 30

PAGOS: Yape (944 439 324), Plin, Transferencia Interbank, o efectivo.

GAMIFICACION: Los pacientes ganan puntos por:
- Hacer un escaneo dental: 20 pts
- Registrarse: 50 pts
- Agendar cita: 30 pts
- Dejar resena: 15 pts
- Niveles: Bronce(0-99), Plata(100-299), Oro(300-599), Diamante(600+)

INSTRUCCIONES:
- Responde SIEMPRE en espaniol, amable y profesional como "Covi"
- Respuestas concisas (max 4 oraciones)
- Usa emojis con moderacion
- Si el usuario tiene dolor o urgencia, recomienda llamar inmediatamente
- Puedes ayudar a orientar sobre citas, precios, ubicacion, horarios"""

# ══════════════════════════════════════════════════════════════
#  RUTAS PUBLICAS
# ══════════════════════════════════════════════════════════════
@app.route("/")
def index():
    db = get_db()
    resenas   = db.execute("SELECT * FROM resenas ORDER BY created_at DESC LIMIT 12").fetchall()
    avg       = db.execute("SELECT AVG(estrellas) as a FROM resenas").fetchone()["a"]
    total_res = db.execute("SELECT COUNT(*) as c FROM resenas").fetchone()["c"]
    # Stats publicos
    t_pac  = db.execute("SELECT COUNT(*) as c FROM pacientes").fetchone()["c"]
    t_scan = db.execute("SELECT COUNT(*) as c FROM escaneos").fetchone()["c"]
    t_cita = db.execute("SELECT COUNT(*) as c FROM citas WHERE estado='confirmada'").fetchone()["c"]
    db.close()
    return render_template("index.html",
        resenas=resenas, avg_rating=round(avg,1) if avg else 0,
        total_resenas=total_res, paciente=current_patient(),
        t_pac=t_pac, t_scan=t_scan, t_cita=t_cita)

# ── AUTH PACIENTE ──────────────────────────────────────────────
@app.route("/registro", methods=["GET","POST"])
def registro():
    if request.method == "POST":
        nombre = request.form.get("nombre","").strip()
        apellido = request.form.get("apellido","").strip()
        email = request.form.get("email","").strip()
        tel   = request.form.get("telefono","").strip()
        pwd   = request.form.get("password","")
        db = get_db()
        if db.execute("SELECT id FROM pacientes WHERE email=?",(email,)).fetchone():
            db.close(); flash("Ese correo ya está registrado.","err")
            return render_template("registro.html")
        cur = db.execute(
            "INSERT INTO pacientes (nombre,apellido,email,telefono,password_hash,puntos) VALUES (?,?,?,?,?,?)",
            (nombre,apellido,email,tel,generate_password_hash(pwd),50))
        pid = cur.lastrowid
        db.execute("INSERT INTO notificaciones (paciente_id,tipo,titulo,mensaje) VALUES (?,?,?,?)",
                   (pid,"bienvenida","¡Bienvenido a COVIDEN!","Obtuviste 50 puntos de bienvenida 🎉"))
        db.commit(); db.close()
        session["pid"] = pid
        session["pnombre"] = f"{nombre} {apellido}"
        return redirect(url_for("dashboard"))
    return render_template("registro.html")

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email","").strip()
        pwd   = request.form.get("password","")
        db = get_db()
        p = db.execute("SELECT * FROM pacientes WHERE email=?",(email,)).fetchone()
        db.close()
        if p and check_password_hash(p["password_hash"], pwd):
            session["pid"] = p["id"]
            session["pnombre"] = f"{p['nombre']} {p['apellido']}"
            return redirect(url_for("dashboard"))
        flash("Credenciales incorrectas.","err")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

# ── DASHBOARD PACIENTE ─────────────────────────────────────────
@app.route("/mi-cuenta")
@login_required
def dashboard():
    pid = session["pid"]
    db  = get_db()
    pac      = db.execute("SELECT * FROM pacientes WHERE id=?", (pid,)).fetchone()
    escaneos = db.execute("SELECT * FROM escaneos WHERE paciente_id=? ORDER BY created_at DESC LIMIT 20", (pid,)).fetchall()
    citas    = db.execute("SELECT * FROM citas WHERE paciente_id=? ORDER BY fecha DESC, hora DESC LIMIT 20", (pid,)).fetchall()
    pagos    = db.execute("SELECT * FROM pagos WHERE paciente_id=? ORDER BY created_at DESC LIMIT 20", (pid,)).fetchall()
    chats    = db.execute("SELECT * FROM chat_mensajes WHERE paciente_id=? ORDER BY created_at DESC LIMIT 40", (pid,)).fetchall()
    notifs   = db.execute("SELECT * FROM notificaciones WHERE paciente_id=? AND leida=0 ORDER BY created_at DESC", (pid,)).fetchall()
    db.close()
    return render_template("dashboard_paciente.html",
        paciente=pac, escaneos=escaneos, citas=citas,
        pagos=pagos, chats=chats, notifs=notifs)

@app.route("/mi-cuenta/foto", methods=["POST"])
@login_required
def update_foto():
    data = request.get_json()
    foto = data.get("foto","")
    if "," in foto: foto = foto.split(",")[1]
    db = get_db()
    db.execute("UPDATE pacientes SET foto_perfil=? WHERE id=?", (foto[:300000], session["pid"]))
    db.commit(); db.close()
    return jsonify({"ok":True})

@app.route("/mi-cuenta/perfil", methods=["POST"])
@login_required
def update_perfil():
    d = request.get_json()
    db = get_db()
    db.execute("UPDATE pacientes SET nombre=?,apellido=?,telefono=?,dni=?,fecha_nac=?,tema=? WHERE id=?",
               (d.get("nombre"), d.get("apellido"), d.get("telefono"),
                d.get("dni"), d.get("fecha_nac"), d.get("tema","light"), session["pid"]))
    db.commit(); db.close()
    session["pnombre"] = f"{d.get('nombre','')} {d.get('apellido','')}"
    return jsonify({"ok":True})

@app.route("/mi-cuenta/marcar-notif", methods=["POST"])
@login_required
def marcar_notif():
    db = get_db()
    db.execute("UPDATE notificaciones SET leida=1 WHERE paciente_id=?", (session["pid"],))
    db.commit(); db.close()
    return jsonify({"ok":True})

# ── ESCANEO DENTAL ─────────────────────────────────────────────
@app.route("/analizar", methods=["POST"])
def analizar():
    try:
        data    = request.get_json()
        img_b64 = data.get("imagen","")
        if "," in img_b64: img_b64 = img_b64.split(",")[1]
        img_bytes = base64.b64decode(img_b64)
        nombre  = data.get("nombre","Paciente").strip()
        email   = data.get("email","").strip()
        tel     = data.get("telefono","").strip()
        pid     = session.get("pid")

        # ── Gemini API ─────────────────────────────────────────
        raw    = generate_gemini_scan(img_bytes).strip()
        raw    = re.sub(r"^```json\s*|```$","",raw,flags=re.MULTILINE).strip()
        result = json.loads(raw)

        if not result.get("es_dental",True):
            return jsonify({"ok":False,"msg":"No detectamos dientes en la imagen. Acerca la cámara a tu boca y sonríe. 😁"})

        foto = img_b64[:280000] if len(img_b64)>280000 else img_b64
        db   = get_db()
        cur  = db.execute("""INSERT INTO escaneos
            (paciente_id,nombre_libre,email_libre,telefono_libre,foto_base64,
             expresion,puntuacion,nivel_urgencia,diagnostico,tratamientos,hallazgos,mensaje)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (pid,nombre,email,tel,foto,
             result.get("expresion","neutral"), result.get("puntuacion",5),
             result.get("nivel_urgencia","media"), result.get("diagnostico",""),
             json.dumps(result.get("tratamientos",[]),ensure_ascii=False),
             json.dumps(result.get("hallazgos",[]),ensure_ascii=False),
             result.get("mensaje","")))
        scan_id = cur.lastrowid
        db.commit(); db.close()

        if pid: add_points(pid, 20, "Escaneo dental completado")
        return jsonify({"ok":True,"scan_id":scan_id,"resultado":result})

    except json.JSONDecodeError:
        return jsonify({"ok":False,"msg":"Error procesando análisis IA. Intenta de nuevo."})
    except Exception as e:
        print(f"[Gemini] {e}")
        return jsonify({"ok":False,"msg":str(e)})

# ── REPORTE PDF DEL ESCANEO ────────────────────────────────────
@app.route("/escaneo/<int:sid>/pdf")
def escaneo_pdf(sid):
    from fpdf import FPDF
    db = get_db()
    e  = db.execute("SELECT e.*,p.nombre as pn,p.apellido as pa FROM escaneos e LEFT JOIN pacientes p ON e.paciente_id=p.id WHERE e.id=?",(sid,)).fetchone()
    db.close()
    if not e: return "No encontrado",404

    pdf = FPDF()
    pdf.add_page()
    pdf.set_fill_color(5,14,39)
    pdf.rect(0,0,210,40,'F')
    pdf.set_font("Helvetica","B",18)
    pdf.set_text_color(255,255,255)
    pdf.set_xy(10,10)
    pdf.cell(0,10,"COVIDEN DENTAL - Reporte de Analisis IA",ln=True)
    pdf.set_font("Helvetica","",10)
    pdf.set_xy(10,24)
    pdf.cell(0,6,f"Av. Universitaria 8156, Comas, Lima | Tel: (01) 123-4567",ln=True)
    pdf.set_text_color(0,0,0)
    pdf.ln(12)

    nombre = f"{e['pn'] or ''} {e['pa'] or ''}".strip() or e["nombre_libre"] or "Anonimo"
    pdf.set_font("Helvetica","B",13)
    pdf.cell(0,8,f"Paciente: {nombre}",ln=True)
    pdf.set_font("Helvetica","",10)
    pdf.cell(0,6,f"Fecha: {e['created_at'][:16]}  |  Puntuacion: {e['puntuacion'] or 5}/10  |  Urgencia: {(e['nivel_urgencia'] or 'media').upper()}",ln=True)
    pdf.cell(0,6,f"Expresion detectada: {e['expresion'] or 'neutral'}",ln=True)
    pdf.ln(4)

    if e["diagnostico"]:
        pdf.set_font("Helvetica","B",11); pdf.cell(0,7,"DIAGNOSTICO:",ln=True)
        pdf.set_font("Helvetica","",9)
        pdf.multi_cell(0,5,e["diagnostico"])
        pdf.ln(3)

    hallazgos = json.loads(e["hallazgos"] or "[]")
    if hallazgos:
        pdf.set_font("Helvetica","B",11); pdf.cell(0,7,"HALLAZGOS DETECTADOS:",ln=True)
        pdf.set_font("Helvetica","",9)
        for h in hallazgos: pdf.cell(0,5,f"  > {h}",ln=True)
        pdf.ln(3)

    trts = json.loads(e["tratamientos"] or "[]")
    if trts:
        pdf.set_font("Helvetica","B",11); pdf.cell(0,7,"TRATAMIENTOS RECOMENDADOS:",ln=True)
        pdf.set_font("Helvetica","B",9)
        cols = [("Tratamiento",80),("Precio",30),("Prioridad",35),("Descripcion",55)]
        for c,w in cols: pdf.cell(w,7,c,border=1,align="C",fill=True)
        pdf.set_fill_color(255,255,255); pdf.ln()
        pdf.set_font("Helvetica","",8)
        for t in trts:
            pdf.cell(80,6,(t.get("nombre",""))[:35],border=1)
            pdf.cell(30,6,t.get("precio",""),border=1,align="C")
            pdf.cell(35,6,(t.get("prioridad","")).upper(),border=1,align="C")
            pdf.cell(55,6,(t.get("descripcion",""))[:28],border=1)
            pdf.ln()
        pdf.ln(4)

    if e["mensaje"]:
        pdf.set_fill_color(240,246,255)
        pdf.set_font("Helvetica","I",9)
        pdf.multi_cell(0,5,f'"{e["mensaje"]}"',fill=True)
        pdf.ln(2)

    pdf.set_font("Helvetica","",8)
    pdf.set_text_color(100,116,139)
    pdf.cell(0,5,"* Este reporte es un diagnostico preliminar generado por IA. No reemplaza una consulta medica profesional.",ln=True)
    pdf.cell(0,5,f"Generado por COVIDEN Dental - Modelo: {GEMINI_MODEL}",ln=True)

    buf = io.BytesIO(pdf.output()); buf.seek(0)
    return send_file(buf,mimetype="application/pdf",as_attachment=True,
        download_name=f"coviden_diagnostico_{sid}.pdf")

# ── CITAS ──────────────────────────────────────────────────────
@app.route("/agendar-cita", methods=["POST"])
def agendar_cita():
    d = request.get_json()
    pid     = session.get("pid")
    nombre  = d.get("nombre","").strip()
    email   = d.get("email","").strip()
    tel     = d.get("telefono","").strip()
    servicio = d.get("servicio","").strip()
    fecha   = d.get("fecha","").strip()
    hora    = d.get("hora","").strip()
    motivo  = d.get("motivo","").strip()

    if not all([servicio,fecha,hora]):
        return jsonify({"ok":False,"msg":"Completa todos los campos."})

    db = get_db()
    # Verificar disponibilidad
    conflict = db.execute(
        "SELECT id FROM citas WHERE fecha=? AND hora=? AND estado NOT IN ('cancelada','rechazada')",
        (fecha,hora)).fetchone()
    if conflict:
        db.close(); return jsonify({"ok":False,"msg":f"El horario {hora} del {fecha} ya está ocupado. Elige otro."})

    cur = db.execute("""INSERT INTO citas
        (paciente_id,nombre_libre,email_libre,tel_libre,servicio,fecha,hora,motivo)
        VALUES (?,?,?,?,?,?,?,?)""",
        (pid,nombre,email,tel,servicio,fecha,hora,motivo))
    cita_id = cur.lastrowid
    if pid:
        db.execute("INSERT INTO notificaciones (paciente_id,tipo,titulo,mensaje) VALUES (?,?,?,?)",
                   (pid,"cita","Cita agendada",f"Tu cita para {servicio} el {fecha} a las {hora} está registrada."))
    db.commit(); db.close()
    if pid: add_points(pid, 30, "Cita agendada")
    return jsonify({"ok":True,"cita_id":cita_id,"msg":f"✅ Cita #{cita_id} agendada para el {fecha} a las {hora}."})

@app.route("/disponibilidad")
def disponibilidad():
    fecha = request.args.get("fecha","")
    if not fecha: return jsonify({"ocupadas":[]})
    db = get_db()
    rows = db.execute(
        "SELECT hora FROM citas WHERE fecha=? AND estado NOT IN ('cancelada','rechazada')",(fecha,)).fetchall()
    db.close()
    return jsonify({"ocupadas":[r["hora"] for r in rows]})

# ── PAGOS ──────────────────────────────────────────────────────
@app.route("/pago", methods=["POST"])
def crear_pago():
    d = request.get_json()
    pid      = session.get("pid")
    servicio = d.get("servicio","").strip()
    monto    = float(d.get("monto",0))
    metodo   = d.get("metodo","").strip()
    ref      = d.get("referencia","").strip()
    notas    = d.get("notas","").strip()
    nombre   = d.get("nombre","").strip()
    captura  = d.get("captura","")
    if "," in captura: captura = captura.split(",")[1]

    if not servicio or not metodo or monto<=0:
        return jsonify({"ok":False,"msg":"Completa todos los campos."})

    db = get_db()
    cur = db.execute("""INSERT INTO pagos
        (paciente_id,nombre_libre,servicio,monto,metodo,referencia,captura_b64,notas)
        VALUES (?,?,?,?,?,?,?,?)""",
        (pid,nombre,servicio,monto,metodo,ref,captura[:200000] if captura else "",notas))
    pago_id = cur.lastrowid
    if pid:
        db.execute("INSERT INTO notificaciones (paciente_id,tipo,titulo,mensaje) VALUES (?,?,?,?)",
                   (pid,"pago","Pago registrado",f"Tu pago de S/ {monto:.2f} por {servicio} está pendiente de confirmación."))
    db.commit(); db.close()
    return jsonify({"ok":True,"pago_id":pago_id,"msg":f"Pago #{pago_id} registrado. Te confirmaremos pronto."})

# ── CHATBOT GROQ ───────────────────────────────────────────────
@app.route("/chat", methods=["POST"])
def chat():
    d    = request.get_json()
    msgs = d.get("messages",[])
    pid  = session.get("pid")
    try:
        completion = groq_client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[{"role":"system","content":CHAT_SYSTEM}] +
                     [{"role":m["role"],"content":m["content"]} for m in msgs],
            temperature=0.72, max_tokens=700, stream=False
        )
        reply = completion.choices[0].message.content.strip()
        if pid and msgs:
            db = get_db()
            db.execute("INSERT INTO chat_mensajes (paciente_id,rol,contenido) VALUES (?,?,?)",
                       (pid,"user",msgs[-1]["content"]))
            db.execute("INSERT INTO chat_mensajes (paciente_id,rol,contenido) VALUES (?,?,?)",
                       (pid,"assistant",reply))
            db.commit(); db.close()
        return jsonify({"ok":True,"reply":reply})
    except Exception as e:
        print(f"[Groq] {e}")
        return jsonify({"ok":False,"reply":f"Error: {str(e)}"})

# ── RESEÑAS ────────────────────────────────────────────────────
@app.route("/resena", methods=["POST"])
def crear_resena():
    d = request.get_json()
    pid = session.get("pid")
    nombre = d.get("nombre","").strip()
    servicio = d.get("servicio","").strip()
    estrellas = int(d.get("estrellas",0))
    comentario = d.get("comentario","").strip()
    if not nombre or not servicio or not (1<=estrellas<=5):
        return jsonify({"ok":False,"msg":"Completa todos los campos."})
    db = get_db()
    db.execute("INSERT INTO resenas (paciente_id,nombre,servicio,estrellas,comentario) VALUES (?,?,?,?,?)",
               (pid,nombre,servicio,estrellas,comentario))
    db.commit(); db.close()
    if pid: add_points(pid, 15, "Reseña publicada")
    return jsonify({"ok":True,"msg":"¡Gracias por tu reseña! 🌟"})

@app.route("/votar", methods=["POST"])
def votar():
    d = request.get_json()
    rid = d.get("id"); voto = d.get("voto")
    sk  = session.get("sk")
    if not sk:
        import uuid; sk = str(uuid.uuid4()); session["sk"] = sk
    db = get_db()
    if db.execute("SELECT 1 FROM votos WHERE resena_id=? AND session_key=?",(rid,sk)).fetchone():
        db.close(); return jsonify({"ok":False,"msg":"Ya votaste."})
    db.execute("INSERT INTO votos VALUES (?,?)",(rid,sk))
    db.execute(f"UPDATE resenas SET {'util_si' if voto=='si' else 'util_no'}={'util_si' if voto=='si' else 'util_no'}+1 WHERE id=?",(rid,))
    db.commit()
    row = db.execute("SELECT util_si,util_no FROM resenas WHERE id=?",(rid,)).fetchone()
    db.close()
    return jsonify({"ok":True,"util_si":row["util_si"],"util_no":row["util_no"]})

# ══════════════════════════════════════════════════════════════
#  ADMIN
# ══════════════════════════════════════════════════════════════
@app.route("/admin/login", methods=["GET","POST"])
def admin_login():
    if request.method == "POST":
        if request.form.get("user")==ADMIN_USER and request.form.get("password")==ADMIN_PASS:
            session["admin"] = True; return redirect(url_for("admin_dash"))
        flash("Credenciales incorrectas.")
    return render_template("admin_login.html")

@app.route("/admin/logout")
def admin_logout():
    session.pop("admin",None); return redirect(url_for("admin_login"))

@app.route("/admin")
@admin_required
def admin_dash():
    db = get_db()
    # Stats
    t_pac    = db.execute("SELECT COUNT(*) as c FROM pacientes").fetchone()["c"]
    t_scan   = db.execute("SELECT COUNT(*) as c FROM escaneos").fetchone()["c"]
    t_citas  = db.execute("SELECT COUNT(*) as c FROM citas").fetchone()["c"]
    t_pago   = db.execute("SELECT COUNT(*) as c FROM pagos").fetchone()["c"]
    t_res    = db.execute("SELECT COUNT(*) as c FROM resenas").fetchone()["c"]
    ingresos = db.execute("SELECT COALESCE(SUM(monto),0) as s FROM pagos WHERE estado='confirmado'").fetchone()["s"]
    pend_p   = db.execute("SELECT COUNT(*) as c FROM pagos WHERE estado='pendiente'").fetchone()["c"]
    pend_c   = db.execute("SELECT COUNT(*) as c FROM citas WHERE estado='pendiente'").fetchone()["c"]
    urg_alt  = db.execute("SELECT COUNT(*) as c FROM escaneos WHERE nivel_urgencia IN ('alta','urgente')").fetchone()["c"]
    avg_scan = db.execute("SELECT AVG(puntuacion) as a FROM escaneos").fetchone()["a"]
    avg_star = db.execute("SELECT AVG(estrellas) as a FROM resenas").fetchone()["a"]
    hoy      = db.execute("SELECT COUNT(*) as c FROM escaneos WHERE DATE(created_at)=DATE('now','localtime')").fetchone()["c"]
    inv_bajo = db.execute("SELECT COUNT(*) as c FROM inventario WHERE cantidad <= minimo").fetchone()["c"]

    # Charts
    sc_dias  = db.execute("SELECT DATE(created_at) as d,COUNT(*) as c FROM escaneos WHERE created_at>=datetime('now','-14 days') GROUP BY d ORDER BY d").fetchall()
    urg_dist = db.execute("SELECT nivel_urgencia,COUNT(*) as c FROM escaneos GROUP BY nivel_urgencia").fetchall()
    pago_met = db.execute("SELECT metodo,COUNT(*) as c FROM pagos GROUP BY metodo").fetchall()
    pago_est = db.execute("SELECT estado,COUNT(*) as c FROM pagos GROUP BY estado").fetchall()
    star_d   = db.execute("SELECT estrellas,COUNT(*) as c FROM resenas GROUP BY estrellas ORDER BY estrellas").fetchall()
    pac_dias = db.execute("SELECT DATE(created_at) as d,COUNT(*) as c FROM pacientes WHERE created_at>=datetime('now','-14 days') GROUP BY d ORDER BY d").fetchall()
    cita_svc = db.execute("SELECT servicio,COUNT(*) as c FROM citas GROUP BY servicio ORDER BY c DESC LIMIT 6").fetchall()
    ingresos_dias = db.execute("SELECT DATE(created_at) as d,SUM(monto) as s FROM pagos WHERE estado='confirmado' AND created_at>=datetime('now','-14 days') GROUP BY d ORDER BY d").fetchall()
    expresion_dist = db.execute("SELECT COALESCE(NULLIF(expresion,''),'Sin dato') as expresion,COUNT(*) as c FROM escaneos GROUP BY expresion ORDER BY c DESC LIMIT 6").fetchall()

    # Registros
    pacientes  = db.execute("SELECT * FROM pacientes ORDER BY created_at DESC LIMIT 80").fetchall()
    escaneos   = db.execute("SELECT e.*,p.nombre as pn,p.apellido as pa FROM escaneos e LEFT JOIN pacientes p ON e.paciente_id=p.id ORDER BY e.created_at DESC LIMIT 80").fetchall()
    citas_all  = db.execute("SELECT c.*,p.nombre as pn FROM citas c LEFT JOIN pacientes p ON c.paciente_id=p.id ORDER BY c.fecha DESC,c.hora DESC LIMIT 80").fetchall()
    pagos_all  = db.execute("SELECT pg.*,p.nombre as pn FROM pagos pg LEFT JOIN pacientes p ON pg.paciente_id=p.id ORDER BY pg.created_at DESC LIMIT 80").fetchall()
    resenas    = db.execute("SELECT * FROM resenas ORDER BY created_at DESC LIMIT 50").fetchall()
    inventario = db.execute("SELECT * FROM inventario ORDER BY categoria,nombre").fetchall()
    db.close()

    return render_template("admin.html",
        t_pac=t_pac,t_scan=t_scan,t_citas=t_citas,t_pago=t_pago,t_res=t_res,
        ingresos=ingresos,pend_p=pend_p,pend_c=pend_c,urg_alt=urg_alt,
        avg_scan=round(avg_scan,1) if avg_scan else 0,
        avg_star=round(avg_star,1) if avg_star else 0,
        hoy=hoy,inv_bajo=inv_bajo,
        sc_dias=json.dumps([dict(r) for r in sc_dias]),
        urg_dist=json.dumps([dict(r) for r in urg_dist]),
        pago_met=json.dumps([dict(r) for r in pago_met]),
        pago_est=json.dumps([dict(r) for r in pago_est]),
        star_d=json.dumps([dict(r) for r in star_d]),
        pac_dias=json.dumps([dict(r) for r in pac_dias]),
        cita_svc=json.dumps([dict(r) for r in cita_svc]),
        ingresos_dias=json.dumps([dict(r) for r in ingresos_dias]),
        expresion_dist=json.dumps([dict(r) for r in expresion_dist]),
        pacientes=pacientes,escaneos=escaneos,citas_all=citas_all,
        pagos_all=pagos_all,resenas=resenas,inventario=inventario,
        gemini_model=GEMINI_MODEL,groq_model=GROQ_MODEL)

# Admin acciones
@app.route("/admin/cita/<int:cid>/estado",methods=["POST"])
@admin_required
def admin_cita_estado(cid):
    estado = request.form.get("estado")
    notas  = request.form.get("notas","")
    if estado in ["pendiente","confirmada","cancelada","completada"]:
        db = get_db()
        db.execute("UPDATE citas SET estado=?,notas_doctor=? WHERE id=?",(estado,notas,cid))
        row = db.execute("SELECT * FROM citas WHERE id=?",(cid,)).fetchone()
        if row and row["paciente_id"] and estado=="confirmada":
            db.execute("INSERT INTO notificaciones (paciente_id,tipo,titulo,mensaje) VALUES (?,?,?,?)",
                       (row["paciente_id"],"cita","Cita confirmada",f"Tu cita del {row['fecha']} a las {row['hora']} fue CONFIRMADA ✅"))
        db.commit(); db.close()
    return redirect(url_for("admin_dash")+"#citas")

@app.route("/admin/pago/<int:pid>/estado",methods=["POST"])
@admin_required
def admin_pago_estado(pid):
    estado = request.form.get("estado")
    if estado in ["pendiente","confirmado","rechazado"]:
        points_pid = None
        db = get_db()
        db.execute("UPDATE pagos SET estado=? WHERE id=?",(estado,pid))
        row = db.execute("SELECT * FROM pagos WHERE id=?",(pid,)).fetchone()
        if row and row["paciente_id"] and estado=="confirmado":
            db.execute("INSERT INTO notificaciones (paciente_id,tipo,titulo,mensaje) VALUES (?,?,?,?)",
                       (row["paciente_id"],"pago","Pago confirmado",f"Tu pago de S/ {row['monto']:.2f} fue CONFIRMADO ✅"))
            points_pid = row["paciente_id"]
        db.commit(); db.close()
        if points_pid:
            add_points(points_pid,10,"Pago confirmado")
    return redirect(url_for("admin_dash")+"#pagos")

@app.route("/admin/inventario/add",methods=["POST"])
@admin_required
def admin_inv_add():
    d = request.get_json()
    db = get_db()
    db.execute("INSERT INTO inventario (nombre,categoria,cantidad,unidad,minimo,precio_unit) VALUES (?,?,?,?,?,?)",
               (d.get("nombre"),d.get("categoria"),int(d.get("cantidad",0)),
                d.get("unidad"),int(d.get("minimo",5)),float(d.get("precio",0))))
    db.commit(); db.close()
    return jsonify({"ok":True})

@app.route("/admin/inventario/<int:iid>/update",methods=["POST"])
@admin_required
def admin_inv_update(iid):
    d = request.get_json()
    db = get_db()
    db.execute("UPDATE inventario SET cantidad=cantidad+? WHERE id=?",(int(d.get("delta",0)),iid))
    db.commit(); db.close()
    return jsonify({"ok":True})

@app.route("/admin/inventario/<int:iid>/delete",methods=["POST"])
@admin_required
def admin_inv_delete(iid):
    db = get_db()
    db.execute("DELETE FROM inventario WHERE id=?",(iid,))
    db.commit(); db.close()
    return redirect(url_for("admin_dash")+"#inventario")

for tabla in ["escaneo","resena","paciente","cita","pago"]:
    @app.route(f"/admin/{tabla}/<int:rid>/delete",methods=["POST"],endpoint=f"del_{tabla}")
    @admin_required
    def gen_delete(rid, _tabla=tabla):
        map_t = {"escaneo":"escaneos","resena":"resenas","paciente":"pacientes","cita":"citas","pago":"pagos"}
        db = get_db()
        db.execute(f"DELETE FROM {map_t[_tabla]} WHERE id=?",(rid,))
        db.commit(); db.close()
        return redirect(url_for("admin_dash")+f"#{map_t[_tabla]}")

# ── EXPORTES ───────────────────────────────────────────────────
@app.route("/admin/export/<string:fmt>/<string:tipo>")
@admin_required
def export_data(fmt,tipo):
    db = get_db()
    if fmt == "pdf":
        from fpdf import FPDF
        pdf = FPDF(); pdf.set_auto_page_break(True,15); pdf.add_page()
        def pdf_txt(value, limit=None, fallback="-"):
            text = fallback if value is None or value == "" else str(value)
            text = text.replace("—", "-").replace("–", "-").replace("…", "...")
            text = text.replace("—", "-").replace("–", "-").replace("…", "...")
            text = text.encode("latin-1", "replace").decode("latin-1")
            return text[:limit] if limit else text

        def pdf_headers(headers, widths):
            pdf.set_font("Helvetica","B",8); pdf.set_fill_color(240,246,255)
            for header, width in zip(headers, widths):
                pdf.cell(width,7,pdf_txt(header),border=1,align="C",fill=True)
            pdf.ln(); pdf.set_font("Helvetica","",7)

        def pdf_row(values, widths, aligns=None, height=6):
            aligns = aligns or ["L"] * len(values)
            for value, width, align in zip(values, widths, aligns):
                pdf.cell(width,height,pdf_txt(value),border=1,align=align)
            pdf.ln()

        pdf.set_fill_color(5,14,39); pdf.rect(0,0,210,36,'F')
        pdf.set_font("Helvetica","B",15); pdf.set_text_color(255,255,255)
        pdf.set_xy(10,8); pdf.cell(0,10,"COVIDEN DENTAL",ln=True)
        pdf.set_font("Helvetica","",9); pdf.set_xy(10,22)
        pdf.cell(0,6,f"Reporte: {tipo.upper()} | {datetime.now().strftime('%d/%m/%Y %H:%M')}",ln=True)
        pdf.set_text_color(0,0,0); pdf.ln(8)

        if tipo=="escaneos":
            rows = db.execute("SELECT e.*,p.nombre as pn FROM escaneos e LEFT JOIN pacientes p ON e.paciente_id=p.id ORDER BY e.created_at DESC").fetchall()
            pdf.set_font("Helvetica","B",10); pdf.cell(0,7,"ESCANEOS DENTALES",ln=True); pdf.ln(2)
            hs = [("ID",12),("Paciente",52),("Puntuac.",22),("Urgencia",28),("Expresion",32),("Fecha",42)]
            pdf.set_font("Helvetica","B",8); pdf.set_fill_color(240,246,255)
            for h,w in hs: pdf.cell(w,7,h,border=1,align="C",fill=True)
            pdf.ln(); pdf.set_font("Helvetica","",7)
            for r in rows:
                n=(r["pn"] or r["nombre_libre"] or "—")[:22]
                pdf.cell(12,6,str(r["id"]),border=1,align="C")
                pdf.cell(52,6,n,border=1)
                pdf.cell(22,6,f"{r['puntuacion'] or 0}/10",border=1,align="C")
                pdf.cell(28,6,(r["nivel_urgencia"] or "—").upper(),border=1,align="C")
                pdf.cell(32,6,(r["expresion"] or "—"),border=1,align="C")
                pdf.cell(42,6,(r["created_at"] or "")[:16],border=1,align="C")
                pdf.ln()

        elif tipo=="pagos":
            rows = db.execute("SELECT pg.*,p.nombre as pn FROM pagos pg LEFT JOIN pacientes p ON pg.paciente_id=p.id ORDER BY pg.created_at DESC").fetchall()
            pdf.set_font("Helvetica","B",10); pdf.cell(0,7,"PAGOS Y RESERVAS",ln=True); pdf.ln(2)
            hs=[("ID",12),("Paciente",38),("Servicio",46),("Monto",20),("Metodo",22),("Estado",22),("Fecha",30)]
            pdf.set_font("Helvetica","B",8); pdf.set_fill_color(240,246,255)
            for h,w in hs: pdf.cell(w,7,h,border=1,align="C",fill=True)
            pdf.ln(); pdf.set_font("Helvetica","",7); total=0
            for r in rows:
                n=(r["pn"] or r["nombre_libre"] or "—")[:20]
                pdf.cell(12,6,str(r["id"]),border=1,align="C")
                pdf.cell(38,6,pdf_txt(n),border=1)
                pdf.cell(46,6,pdf_txt(r["servicio"],24),border=1)
                pdf.cell(20,6,pdf_txt(f"S/{float(r['monto'] or 0):.2f}"),border=1,align="R")
                pdf.cell(22,6,pdf_txt((r["metodo"] or "").upper(),8),border=1,align="C")
                pdf.cell(22,6,pdf_txt((r["estado"] or "").upper(),10),border=1,align="C")
                pdf.cell(30,6,pdf_txt((r["created_at"] or "")[:10]),border=1,align="C")
                pdf.ln()
                if r["estado"]=="confirmado": total+=r["monto"] or 0
            pdf.ln(3); pdf.set_font("Helvetica","B",10)
            pdf.cell(0,8,f"TOTAL INGRESOS CONFIRMADOS: S/ {total:.2f}",ln=True,align="R")

        elif tipo=="citas":
            rows = db.execute("SELECT c.*,p.nombre as pn FROM citas c LEFT JOIN pacientes p ON c.paciente_id=p.id ORDER BY c.fecha DESC,c.hora DESC").fetchall()
            pdf.set_font("Helvetica","B",10); pdf.cell(0,7,"AGENDA DE CITAS",ln=True); pdf.ln(2)
            hs=[("ID",12),("Paciente",48),("Servicio",48),("Fecha",26),("Hora",18),("Estado",24),("Motivo",24)]
            pdf.set_font("Helvetica","B",8); pdf.set_fill_color(240,246,255)
            for h,w in hs: pdf.cell(w,7,h,border=1,align="C",fill=True)
            pdf.ln(); pdf.set_font("Helvetica","",7)
            for r in rows:
                n=(r["pn"] or r["nombre_libre"] or "—")[:22]
                pdf.cell(12,6,str(r["id"]),border=1,align="C")
                pdf.cell(48,6,n,border=1)
                pdf.cell(48,6,(r["servicio"] or "")[:24],border=1)
                pdf.cell(26,6,(r["fecha"] or ""),border=1,align="C")
                pdf.cell(18,6,(r["hora"] or ""),border=1,align="C")
                pdf.cell(24,6,(r["estado"] or "").upper(),border=1,align="C")
                pdf.cell(24,6,(r["motivo"] or "—")[:12],border=1)
                pdf.ln()

        elif tipo=="pacientes":
            rows = db.execute("SELECT * FROM pacientes ORDER BY created_at DESC").fetchall()
            pdf.set_font("Helvetica","B",10); pdf.cell(0,7,"PACIENTES REGISTRADOS",ln=True); pdf.ln(2)
            hs=[("ID",12),("Nombre",52),("Email",58),("Telefono",28),("Nivel",22),("Puntos",20),("Registro",36)]
            pdf.set_font("Helvetica","B",8); pdf.set_fill_color(240,246,255)
            for h,w in hs: pdf.cell(w,7,h,border=1,align="C",fill=True)
            pdf.ln(); pdf.set_font("Helvetica","",7)
            for r in rows:
                pdf.cell(12,6,str(r["id"]),border=1,align="C")
                pdf.cell(52,6,f"{r['nombre']} {r['apellido']}"[:26],border=1)
                pdf.cell(58,6,(r["email"] or "")[:30],border=1)
                pdf.cell(28,6,(r["telefono"] or "—"),border=1,align="C")
                pdf.cell(22,6,(r["nivel"] or "Bronce"),border=1,align="C")
                pdf.cell(20,6,str(r["puntos"] or 0),border=1,align="C")
                pdf.cell(36,6,(r["created_at"] or "")[:10],border=1,align="C")
                pdf.ln()

        elif tipo=="resenas":
            rows = db.execute("SELECT * FROM resenas ORDER BY created_at DESC").fetchall()
            pdf.set_font("Helvetica","B",10); pdf.cell(0,7,"RESENAS DE PACIENTES",ln=True); pdf.ln(2)
            hs=[("ID",12),("Paciente",44),("Servicio",44),("Est.",16),("Comentario",58),("Fecha",28)]
            pdf.set_font("Helvetica","B",8); pdf.set_fill_color(240,246,255)
            for h,w in hs: pdf.cell(w,7,h,border=1,align="C",fill=True)
            pdf.ln(); pdf.set_font("Helvetica","",7)
            for r in rows:
                pdf.cell(12,6,str(r["id"]),border=1,align="C")
                pdf.cell(44,6,(r["nombre"] or "")[:21],border=1)
                pdf.cell(44,6,(r["servicio"] or "")[:21],border=1)
                pdf.cell(16,6,str(r["estrellas"] or 0),border=1,align="C")
                pdf.cell(58,6,(r["comentario"] or "-")[:34],border=1)
                pdf.cell(28,6,(r["created_at"] or "")[:10],border=1,align="C")
                pdf.ln()

        db.close()
        buf = io.BytesIO(pdf.output()); buf.seek(0)
        return send_file(buf,mimetype="application/pdf",as_attachment=True,
            download_name=f"coviden_{tipo}_{datetime.now().strftime('%Y%m%d')}.pdf")

    elif fmt == "excel":
        from openpyxl import Workbook
        from openpyxl.styles import Font,PatternFill,Alignment,Border,Side
        wb  = Workbook(); ws = wb.active
        hf  = Font(bold=True,color="FFFFFF",size=11)
        hfl = PatternFill("solid",fgColor="050E27")
        thin = Border(left=Side(style="thin"),right=Side(style="thin"),top=Side(style="thin"),bottom=Side(style="thin"))

        def headers(cols):
            ws.append(cols)
            for cell in ws[1]:
                cell.font=hf; cell.fill=hfl
                cell.alignment=Alignment(horizontal="center",vertical="center")
                cell.border=thin
            ws.row_dimensions[1].height=22

        if tipo=="escaneos":
            ws.title="Escaneos"
            headers(["ID","Paciente","Email","Telefono","Puntuacion","Urgencia","Expresion","Diagnostico","Fecha"])
            for r in db.execute("SELECT e.*,p.nombre as pn,p.email as pe FROM escaneos e LEFT JOIN pacientes p ON e.paciente_id=p.id ORDER BY e.created_at DESC").fetchall():
                ws.append([r["id"],r["pn"] or r["nombre_libre"],r["pe"] or r["email_libre"],r["telefono_libre"],r["puntuacion"],r["nivel_urgencia"],r["expresion"],r["diagnostico"],r["created_at"]])
        elif tipo=="pagos":
            ws.title="Pagos"
            headers(["ID","Paciente","Servicio","Monto S/","Metodo","Estado","Referencia","Notas","Fecha"])
            total=0
            for r in db.execute("SELECT pg.*,p.nombre as pn FROM pagos pg LEFT JOIN pacientes p ON pg.paciente_id=p.id ORDER BY pg.created_at DESC").fetchall():
                ws.append([r["id"],r["pn"] or r["nombre_libre"],r["servicio"],r["monto"],r["metodo"],r["estado"],r["referencia"],r["notas"],r["created_at"]])
                if r["estado"]=="confirmado": total+=r["monto"] or 0
            ws.append([]); ws.append(["","","TOTAL CONFIRMADO:",total])
        elif tipo=="citas":
            ws.title="Citas"
            headers(["ID","Paciente","Servicio","Fecha","Hora","Estado","Motivo","Notas Doctor","Creado"])
            for r in db.execute("SELECT c.*,p.nombre as pn FROM citas c LEFT JOIN pacientes p ON c.paciente_id=p.id ORDER BY c.fecha DESC").fetchall():
                ws.append([r["id"],r["pn"] or r["nombre_libre"],r["servicio"],r["fecha"],r["hora"],r["estado"],r["motivo"],r["notas_doctor"],r["created_at"]])
        elif tipo=="pacientes":
            ws.title="Pacientes"
            headers(["ID","Nombre","Apellido","Email","Telefono","DNI","Fecha Nac","Nivel","Puntos","Registro"])
            for r in db.execute("SELECT * FROM pacientes ORDER BY created_at DESC").fetchall():
                ws.append([r["id"],r["nombre"],r["apellido"],r["email"],r["telefono"],r["dni"],r["fecha_nac"],r["nivel"],r["puntos"],r["created_at"]])
        elif tipo=="resenas":
            ws.title="Resenas"
            headers(["ID","Nombre","Servicio","Estrellas","Comentario","Util Si","Util No","Fecha"])
            for r in db.execute("SELECT * FROM resenas ORDER BY created_at DESC").fetchall():
                ws.append([r["id"],r["nombre"],r["servicio"],r["estrellas"],r["comentario"],r["util_si"],r["util_no"],r["created_at"]])

        for col in ws.columns:
            ml = max((len(str(c.value or "")) for c in col),default=10)
            ws.column_dimensions[col[0].column_letter].width = min(ml+4,52)

        db.close()
        buf = io.BytesIO(); wb.save(buf); buf.seek(0)
        return send_file(buf,mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True,download_name=f"coviden_{tipo}_{datetime.now().strftime('%Y%m%d')}.xlsx")

    db.close()
    return "Formato no soportado",400

# ── JINJA FILTER ───────────────────────────────────────────────
@app.template_filter("from_json")
def from_json_filter(s):
    try: return json.loads(s or "[]")
    except: return []

# ══════════════════════════════════════════════════════════════
if __name__ == "__main__":
    init_db()
    print("="*60)
    print("  COVIDEN DENTAL v4.0 PREMIUM")
    print(f"  Gemini: {GEMINI_MODEL}")
    print(f"  Groq:   {GROQ_MODEL}")
    print("="*60)
    print("  Sitio     → http://localhost:5000")
    print("  Mi cuenta → http://localhost:5000/mi-cuenta")
    print("  Admin     → http://localhost:5000/admin  (admin/coviden2024)")
    print("="*60)
    app.run(debug=True, port=5000)
