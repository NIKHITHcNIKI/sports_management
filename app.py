from flask import Flask, render_template, request, redirect, session, flash, send_file
import pymysql
from pymysql.cursors import DictCursor
from datetime import datetime
from openpyxl import Workbook
from werkzeug.security import generate_password_hash, check_password_hash
import qrcode
import os

app = Flask(__name__)
app.secret_key = "sports_management_secret"

# ================= DATABASE CONFIG =================
DATABASE = {
    "HOST": "localhost",
    "USER": "root",
    "PASSWORD": "",
    "DB": "sports_db"
}

def get_db_connection():
    return pymysql.connect(
        host=DATABASE["HOST"],
        user=DATABASE["USER"],
        password=DATABASE["PASSWORD"],
        database=DATABASE["DB"],
        cursorclass=DictCursor
    )

def require_admin():
    return "admin_id" in session

def require_student():
    return "student_student_id" in session


# ================= HOME =================
@app.route('/')
def home():
    return redirect('/student/login')


# ================= ADMIN LOGIN =================
@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SELECT * FROM admin WHERE username=%s", (username,))
        admin = cur.fetchone()
        conn.close()

        if admin and admin['password'] == password:
            session['admin_id'] = admin['id']
            session['admin_username'] = admin['username']
            return redirect('/admin')

        flash("Invalid admin credentials", "danger")

    return render_template("admin_login.html")


@app.route('/admin/logout')
def admin_logout():
    session.clear()
    return redirect('/admin/login')


# ================= ADMIN DASHBOARD =================
@app.route('/admin')
def admin_dashboard():
    if not require_admin():
        return redirect('/admin/login')

    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("SELECT * FROM items")
    items = cur.fetchall()

    cur.execute("SELECT COUNT(*) AS total FROM items")
    total_items = cur.fetchone()['total']

    cur.execute("SELECT COUNT(*) AS total FROM students")
    total_students = cur.fetchone()['total']

    cur.execute("SELECT COUNT(*) AS total FROM borrow_records WHERE status='borrowed'")
    borrowed_now = cur.fetchone()['total']

    cur.execute("SELECT COUNT(*) AS total FROM borrow_records WHERE status='return_requested'")
    pending_returns = cur.fetchone()['total']

    conn.close()

    return render_template(
        "admin_dashboard.html",
        items=items,
        total_items=total_items,
        total_students=total_students,
        borrowed_now=borrowed_now,
        pending_returns=pending_returns
    )


# ================= ADMIN ITEMS =================
@app.route('/admin/add_item', methods=['GET', 'POST'])
def admin_add_item():
    if not require_admin():
        return redirect('/admin/login')

    if request.method == 'POST':
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO items (item_name, quantity) VALUES (%s,%s)",
            (request.form['item_name'], request.form['quantity'])
        )
        conn.commit()
        conn.close()
        flash("Item added", "success")
        return redirect('/admin')

    return render_template("add_item.html")


@app.route('/admin/delete_item/<int:item_id>')
def admin_delete_item(item_id):
    if not require_admin():
        return redirect('/admin/login')

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM items WHERE id=%s", (item_id,))
    conn.commit()
    conn.close()
    flash("Item deleted", "success")
    return redirect('/admin')


@app.route('/admin/update_item/<int:item_id>', methods=['GET', 'POST'])
def admin_update_item(item_id):
    if not require_admin():
        return redirect('/admin/login')

    conn = get_db_connection()
    cur = conn.cursor()

    if request.method == 'POST':
        cur.execute("""
            UPDATE items SET item_name=%s, quantity=%s WHERE id=%s
        """, (request.form['item_name'], request.form['quantity'], item_id))
        conn.commit()
        conn.close()
        flash("Item updated", "success")
        return redirect('/admin')

    cur.execute("SELECT * FROM items WHERE id=%s", (item_id,))
    item = cur.fetchone()
    conn.close()
    return render_template("admin_edit_item.html", item=item)


# ================= ADMIN HISTORY =================
@app.route('/admin/history')
def admin_history():
    if not require_admin():
        return redirect('/admin/login')

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT br.id, s.student_id, s.name, i.item_name,
        br.status, br.borrow_date, br.return_date
        FROM borrow_records br
        JOIN students s ON br.student_id=s.student_id
        JOIN items i ON br.item_id=i.id
        ORDER BY br.id DESC
    """)
    history = cur.fetchall()
    conn.close()
    return render_template("admin_history.html", history=history)


# ================= EXPORT EXCEL =================
@app.route('/admin/export')
def admin_export():
    if not require_admin():
        return redirect('/admin/login')

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT s.student_id, s.name, i.item_name,
               br.status, br.borrow_date, br.return_date
        FROM borrow_records br
        JOIN students s ON br.student_id=s.student_id
        JOIN items i ON br.item_id=i.id
    """)
    data = cur.fetchall()
    conn.close()

    wb = Workbook()
    ws = wb.active
    ws.append(["Student ID", "Name", "Item", "Status", "Borrow Date", "Return Date"])

    for r in data:
        ws.append(list(r.values()))

    file = "borrow_history.xlsx"
    wb.save(file)
    return send_file(file, as_attachment=True)


# ================= RETURN REQUESTS =================
@app.route('/admin/return_requests')
def admin_return_requests():
    if not require_admin():
        return redirect('/admin/login')

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT br.id, s.student_id, s.name, i.item_name
        FROM borrow_records br
        JOIN students s ON br.student_id=s.student_id
        JOIN items i ON br.item_id=i.id
        WHERE br.status='return_requested'
    """)
    requests = cur.fetchall()
    conn.close()
    return render_template("admin_return_requests.html", requests=requests)


@app.route('/admin/approve_return/<int:borrow_id>')
def admin_approve_return(borrow_id):
    if not require_admin():
        return redirect('/admin/login')

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        UPDATE items i
        JOIN borrow_records br ON i.id=br.item_id
        SET i.quantity=i.quantity+1,
            br.status='returned',
            br.return_date=%s
        WHERE br.id=%s
    """, (datetime.now(), borrow_id))
    conn.commit()
    conn.close()
    flash("Return approved", "success")
    return redirect('/admin/return_requests')


# ================= SYSTEM QR =================
@app.route('/admin/generate_system_qr')
def generate_system_qr():
    if not require_admin():
        return redirect('/admin/login')

    url = "http://127.0.0.1:5000/student/login"
    qr = qrcode.make(url)

    os.makedirs("static/qr", exist_ok=True)
    path = "static/qr/system_login_qr.png"
    qr.save(path)

    return send_file(path, as_attachment=True)


# =================SCRAP ITEMS DASHBOARD=================
@app.route('/admin/scrap_items')
def admin_scrap_items():
    if not require_admin():
        return redirect('/admin/login')

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM scrap_items ORDER BY id DESC")
    scraps = cur.fetchall()
    conn.close()

    return render_template("admin_scrap_items.html", scraps=scraps)



# ==========================ADD SCRAP ITEM=================
@app.route('/admin/add_scrap', methods=['GET', 'POST'])
def admin_add_scrap():
    if not require_admin():
        return redirect('/admin/login')

    if request.method == 'POST':
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO scrap_items (item_name, quantity, reason)
            VALUES (%s,%s,%s)
        """, (
            request.form['item_name'],
            request.form['quantity'],
            request.form['reason']
        ))
        conn.commit()
        conn.close()

        flash("Scrap item added", "success")
        return redirect('/admin/scrap_items')

    return render_template("add_scrap_item.html")



#================UPDATE SCRAP ITEM====================
@app.route('/admin/edit_scrap/<int:id>', methods=['GET','POST'])
def admin_edit_scrap(id):
    if not require_admin():
        return redirect('/admin/login')

    conn = get_db_connection()
    cur = conn.cursor()

    if request.method == 'POST':
        cur.execute("""
            UPDATE scrap_items
            SET item_name=%s, quantity=%s, reason=%s
            WHERE id=%s
        """, (
            request.form['item_name'],
            request.form['quantity'],
            request.form['reason'],
            id
        ))
        conn.commit()
        conn.close()

        flash("Scrap item updated", "success")
        return redirect('/admin/scrap_items')

    cur.execute("SELECT * FROM scrap_items WHERE id=%s", (id,))
    scrap = cur.fetchone()
    conn.close()

    return render_template("edit_scrap_item.html", scrap=scrap)


#=====================EXPORT SCRAP ITEMS TO EXCEL=================
@app.route('/admin/export_scrap')
def export_scrap_excel():
    if not require_admin():
        return redirect('/admin/login')

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM scrap_items")
    data = cur.fetchall()
    conn.close()

    wb = Workbook()
    ws = wb.active
    ws.title = "Scrap Items"

    ws.append(["ID", "Item Name", "Quantity", "Reason", "Date"])

    for d in data:
        ws.append([
            d['id'],
            d['item_name'],
            d['quantity'],
            d['reason'],
            d['created_at']
        ])

    file_name = "scrap_items.xlsx"
    wb.save(file_name)

    return send_file(file_name, as_attachment=True)



# ================= STUDENT =================
@app.route('/student/register', methods=['GET','POST'])
def student_register():
    if request.method == 'POST':
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO students (student_id,name,department,password)
            VALUES (%s,%s,%s,%s)
        """, (
            request.form['student_id'],
            request.form['name'],
            request.form['department'],
            generate_password_hash(request.form['password'])
        ))
        conn.commit()
        conn.close()
        flash("Registration successful", "success")
        return redirect('/student/login')

    return render_template("student_register.html")


@app.route('/student/login', methods=['GET','POST'])
def student_login():
    if request.method == 'POST':
        sid = request.form['student_id']
        pwd = request.form['password']

        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SELECT * FROM students WHERE student_id=%s", (sid,))
        student = cur.fetchone()
        conn.close()

        if student and check_password_hash(student['password'], pwd):
            session['student_student_id'] = student['student_id']
            session['student_name'] = student['name']
            return redirect('/student/dashboard')

        flash("Invalid login", "danger")

    return render_template("student_login.html")


@app.route('/student/logout')
def student_logout():
    session.clear()
    return redirect('/student/login')


# ================= STUDENT DASHBOARD =================
@app.route('/student/dashboard', methods=['GET','POST'])
def student_dashboard():
    if not require_student():
        return redirect('/student/login')

    sid = session['student_student_id']
    conn = get_db_connection()
    cur = conn.cursor()

    if request.method == 'POST':
        item_id = request.form['item_id']

        cur.execute("SELECT quantity FROM items WHERE id=%s", (item_id,))
        item = cur.fetchone()

        if item and item['quantity'] > 0:
            cur.execute("""
                INSERT INTO borrow_records (student_id,item_id,status)
                VALUES (%s,%s,'borrowed')
            """, (sid, item_id))
            cur.execute("UPDATE items SET quantity=quantity-1 WHERE id=%s", (item_id,))
            conn.commit()
            flash("Item borrowed", "success")
        else:
            flash("Item not available", "danger")

    cur.execute("SELECT * FROM items")
    items = cur.fetchall()

    cur.execute("""
        SELECT br.id, i.item_name, br.status
        FROM borrow_records br
        JOIN items i ON br.item_id=i.id
        WHERE br.student_id=%s
    """, (sid,))
    records = cur.fetchall()

    conn.close()
    return render_template("student_dashboard.html", items=items, records=records)


@app.route('/student/request_return/<int:borrow_id>')
def student_request_return(borrow_id):
    if not require_student():
        return redirect('/student/login')

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("UPDATE borrow_records SET status='return_requested' WHERE id=%s", (borrow_id,))
    conn.commit()
    conn.close()
    flash("Return requested", "success")
    return redirect('/student/dashboard')


# ================= RUN =================
if __name__ == '__main__':
    app.run(debug=True)
