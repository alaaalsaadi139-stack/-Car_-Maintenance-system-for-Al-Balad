from flask import Flask, render_template, request, redirect, url_for, session, flash, g
import sqlite3
from pathlib import Path
from datetime import datetime, date

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / 'car_maintenance.db'

app = Flask(__name__)
app.secret_key = 'change-this-secret-key'


def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(error=None):
    db = g.pop('db', None)
    if db is not None:
        db.close()


def query(sql, args=(), one=False):
    cur = get_db().execute(sql, args)
    rows = cur.fetchall()
    cur.close()
    return (rows[0] if rows else None) if one else rows


def execute(sql, args=()):
    db = get_db()
    cur = db.execute(sql, args)
    db.commit()
    return cur.lastrowid


def init_db():
    db = sqlite3.connect(DB_PATH)
    db.executescript('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('Admin','Staff'))
    );

    CREATE TABLE IF NOT EXISTS customers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        full_name TEXT NOT NULL,
        phone TEXT NOT NULL,
        civil_id TEXT,
        email TEXT,
        address TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS vehicles (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_id INTEGER NOT NULL,
        plate_number TEXT NOT NULL UNIQUE,
        brand TEXT NOT NULL,
        model TEXT NOT NULL,
        year INTEGER,
        fuel_type TEXT DEFAULT 'Petrol',
        mileage INTEGER DEFAULT 0,
        FOREIGN KEY(customer_id) REFERENCES customers(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS services (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        service_name TEXT NOT NULL,
        description TEXT,
        price REAL NOT NULL,
        duration_minutes INTEGER DEFAULT 60
    );

    CREATE TABLE IF NOT EXISTS bookings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_id INTEGER NOT NULL,
        vehicle_id INTEGER NOT NULL,
        service_id INTEGER NOT NULL,
        booking_date TEXT NOT NULL,
        booking_time TEXT NOT NULL,
        status TEXT DEFAULT 'Pending' CHECK(status IN ('Pending','Accepted','In Progress','Completed','Cancelled')),
        notes TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(customer_id) REFERENCES customers(id),
        FOREIGN KEY(vehicle_id) REFERENCES vehicles(id),
        FOREIGN KEY(service_id) REFERENCES services(id)
    );

    CREATE TABLE IF NOT EXISTS payments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        booking_id INTEGER NOT NULL,
        amount REAL NOT NULL,
        method TEXT DEFAULT 'Cash',
        paid_at TEXT DEFAULT CURRENT_TIMESTAMP,
        status TEXT DEFAULT 'Paid',
        FOREIGN KEY(booking_id) REFERENCES bookings(id)
    );
    ''')

    users_count = db.execute('SELECT COUNT(*) FROM users').fetchone()[0]
    if users_count == 0:
        db.executemany('INSERT INTO users(username,password,role) VALUES(?,?,?)', [
            ('admin', 'admin123', 'Admin'),
            ('staff', 'staff123', 'Staff')
        ])

    services_count = db.execute('SELECT COUNT(*) FROM services').fetchone()[0]
    if services_count == 0:
        db.executemany('INSERT INTO services(service_name,description,price,duration_minutes) VALUES(?,?,?,?)', [
            ('Oil Change', 'Engine oil and filter replacement', 12.0, 45),
            ('Full Inspection', 'Complete safety and mechanical inspection', 25.0, 90),
            ('Brake Service', 'Brake pads, brake fluid and safety check', 35.0, 120),
            ('Battery Check', 'Battery health test and replacement support', 10.0, 30),
            ('Car Wash', 'Outside and inside cleaning service', 5.0, 30),
            ('Tow Truck Request', 'Vehicle towing to workshop', 20.0, 60)
        ])

    customers_count = db.execute('SELECT COUNT(*) FROM customers').fetchone()[0]
    if customers_count == 0:
        db.execute("INSERT INTO customers(full_name,phone,civil_id,email,address) VALUES('Ahmed Al Balushi','91234567','12345678','ahmed@example.com','Muscat')")
        db.execute("INSERT INTO customers(full_name,phone,civil_id,email,address) VALUES('Sara Al Hinai','92345678','87654321','sara@example.com','Seeb')")
        db.execute("INSERT INTO vehicles(customer_id,plate_number,brand,model,year,fuel_type,mileage) VALUES(1,'A 12345','Toyota','Camry',2018,'Petrol',98000)")
        db.execute("INSERT INTO vehicles(customer_id,plate_number,brand,model,year,fuel_type,mileage) VALUES(2,'B 77889','Lexus','IS250',2008,'Petrol',210000)")
        db.execute("INSERT INTO bookings(customer_id,vehicle_id,service_id,booking_date,booking_time,status,notes) VALUES(1,1,1,date('now'),'10:00','Accepted','Regular maintenance')")
        db.execute("INSERT INTO bookings(customer_id,vehicle_id,service_id,booking_date,booking_time,status,notes) VALUES(2,2,2,date('now','+1 day'),'12:00','Pending','Check coolant and fan')")
    db.commit()
    db.close()


@app.before_request
def require_login():
    open_routes = {'login', 'static'}
    if request.endpoint not in open_routes and 'user_id' not in session:
        return redirect(url_for('login'))


@app.route('/', methods=['GET','POST'])
def login():
    init_db()
    if request.method == 'POST':
        username = request.form.get('username','').strip()
        password = request.form.get('password','').strip()
        user = query('SELECT * FROM users WHERE username=? AND password=?', (username, password), one=True)
        if user:
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['role'] = user['role']
            return redirect(url_for('dashboard'))
        flash('Wrong username or password', 'danger')
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


@app.route('/dashboard')
def dashboard():
    stats = {
        'customers': query('SELECT COUNT(*) c FROM customers', one=True)['c'],
        'vehicles': query('SELECT COUNT(*) c FROM vehicles', one=True)['c'],
        'bookings': query('SELECT COUNT(*) c FROM bookings', one=True)['c'],
        'income': query('SELECT IFNULL(SUM(amount),0) c FROM payments', one=True)['c']
    }
    latest = query('''SELECT b.*, c.full_name, v.plate_number, s.service_name, s.price
                      FROM bookings b JOIN customers c ON c.id=b.customer_id
                      JOIN vehicles v ON v.id=b.vehicle_id
                      JOIN services s ON s.id=b.service_id
                      ORDER BY b.id DESC LIMIT 6''')
    return render_template('dashboard.html', stats=stats, latest=latest)


@app.route('/customers', methods=['GET','POST'])
def customers():
    if request.method == 'POST':
        execute('INSERT INTO customers(full_name,phone,civil_id,email,address) VALUES(?,?,?,?,?)',
                (request.form['full_name'], request.form['phone'], request.form.get('civil_id'), request.form.get('email'), request.form.get('address')))
        flash('Customer added successfully', 'success')
        return redirect(url_for('customers'))
    rows = query('SELECT * FROM customers ORDER BY id DESC')
    return render_template('customers.html', customers=rows)


@app.route('/vehicles', methods=['GET','POST'])
def vehicles():
    customers_rows = query('SELECT id, full_name FROM customers ORDER BY full_name')
    if request.method == 'POST':
        execute('''INSERT INTO vehicles(customer_id,plate_number,brand,model,year,fuel_type,mileage)
                   VALUES(?,?,?,?,?,?,?)''',
                (request.form['customer_id'], request.form['plate_number'], request.form['brand'], request.form['model'],
                 request.form.get('year') or None, request.form.get('fuel_type'), request.form.get('mileage') or 0))
        flash('Vehicle added successfully', 'success')
        return redirect(url_for('vehicles'))
    rows = query('''SELECT v.*, c.full_name FROM vehicles v JOIN customers c ON c.id=v.customer_id ORDER BY v.id DESC''')
    return render_template('vehicles.html', vehicles=rows, customers=customers_rows)


@app.route('/services', methods=['GET','POST'])
def services():
    if request.method == 'POST':
        execute('INSERT INTO services(service_name,description,price,duration_minutes) VALUES(?,?,?,?)',
                (request.form['service_name'], request.form.get('description'), request.form['price'], request.form.get('duration_minutes') or 60))
        flash('Service added successfully', 'success')
        return redirect(url_for('services'))
    rows = query('SELECT * FROM services ORDER BY id DESC')
    return render_template('services.html', services=rows)


@app.route('/bookings', methods=['GET','POST'])
def bookings():
    customers_rows = query('SELECT id, full_name FROM customers ORDER BY full_name')
    vehicles_rows = query('SELECT v.id, v.plate_number, v.brand, v.model, c.full_name FROM vehicles v JOIN customers c ON c.id=v.customer_id')
    services_rows = query('SELECT * FROM services ORDER BY service_name')
    if request.method == 'POST':
        execute('''INSERT INTO bookings(customer_id,vehicle_id,service_id,booking_date,booking_time,status,notes)
                   VALUES(?,?,?,?,?,?,?)''',
                (request.form['customer_id'], request.form['vehicle_id'], request.form['service_id'], request.form['booking_date'],
                 request.form['booking_time'], request.form.get('status','Pending'), request.form.get('notes')))
        flash('Booking saved successfully', 'success')
        return redirect(url_for('bookings'))
    rows = query('''SELECT b.*, c.full_name, v.plate_number, v.brand, v.model, s.service_name, s.price
                    FROM bookings b JOIN customers c ON c.id=b.customer_id
                    JOIN vehicles v ON v.id=b.vehicle_id JOIN services s ON s.id=b.service_id
                    ORDER BY b.booking_date DESC, b.booking_time DESC''')
    return render_template('bookings.html', bookings=rows, customers=customers_rows, vehicles=vehicles_rows, services=services_rows)


@app.route('/booking/<int:booking_id>/status', methods=['POST'])
def booking_status(booking_id):
    execute('UPDATE bookings SET status=? WHERE id=?', (request.form['status'], booking_id))
    flash('Booking status updated', 'success')
    return redirect(url_for('bookings'))


@app.route('/booking/<int:booking_id>/pay', methods=['POST'])
def pay_booking(booking_id):
    booking = query('''SELECT b.id, s.price FROM bookings b JOIN services s ON s.id=b.service_id WHERE b.id=?''', (booking_id,), one=True)
    if booking:
        execute('INSERT INTO payments(booking_id,amount,method,status) VALUES(?,?,?,?)',
                (booking_id, request.form.get('amount') or booking['price'], request.form.get('method','Cash'), 'Paid'))
        execute('UPDATE bookings SET status=? WHERE id=?', ('Completed', booking_id))
        flash('Payment recorded and booking completed', 'success')
    return redirect(url_for('bookings'))


@app.route('/reports')
def reports():
    report = query('''SELECT b.id, b.booking_date, c.full_name, v.plate_number, s.service_name, s.price, b.status,
                             IFNULL((SELECT SUM(amount) FROM payments p WHERE p.booking_id=b.id),0) paid
                      FROM bookings b JOIN customers c ON c.id=b.customer_id
                      JOIN vehicles v ON v.id=b.vehicle_id JOIN services s ON s.id=b.service_id
                      ORDER BY b.booking_date DESC''')
    total = query('SELECT IFNULL(SUM(amount),0) total FROM payments', one=True)['total']
    return render_template('reports.html', report=report, total=total)


if __name__ == '__main__':
    print("STARTING FLASK...")
    init_db()
    print("DATABASE OK")
    app.run(host="127.0.0.1", port=5000, debug=True)