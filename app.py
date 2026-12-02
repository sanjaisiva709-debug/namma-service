from flask import Flask, jsonify, request, send_from_directory
import sqlite3
import os
import uuid
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename


app = Flask(__name__)


# =====================================================
# CONFIG
# =====================================================

BASE_DIR = os.path.dirname(
    os.path.abspath(__file__)
)

DB_NAME = os.path.join(
    BASE_DIR,
    "namma_service.db"
)

UPLOAD_FOLDER = os.path.join(
    BASE_DIR,
    "uploads",
    "providers"
)

ALLOWED_EXTENSIONS = {
    "png",
    "jpg",
    "jpeg",
    "webp"
}

MAX_FILE_SIZE = 5 * 1024 * 1024

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = MAX_FILE_SIZE

os.makedirs(
    UPLOAD_FOLDER,
    exist_ok=True
)


# =====================================================
# DATABASE CONNECTION
# =====================================================

def get_db():

    conn = sqlite3.connect(
        DB_NAME
    )

    conn.row_factory = sqlite3.Row

    return conn


# =====================================================
# DATABASE HELPERS
# =====================================================

def add_column_if_missing(
    conn,
    table,
    column,
    definition
):

    columns = conn.execute(
        f"PRAGMA table_info({table})"
    ).fetchall()

    existing_columns = [
        row["name"]
        for row in columns
    ]

    if column not in existing_columns:

        conn.execute(
            f"""
            ALTER TABLE {table}
            ADD COLUMN {column} {definition}
            """
        )


# =====================================================
# PASSWORD CHECK
# =====================================================

def is_hashed_password(password):

    if not password:
        return False

    return password.startswith(
        (
            "scrypt:",
            "pbkdf2:"
        )
    )


# =====================================================
# FILE HELPER
# =====================================================

def allowed_file(filename):

    if not filename:
        return False

    if "." not in filename:
        return False

    extension = filename.rsplit(
        ".",
        1
    )[1].lower()

    return extension in ALLOWED_EXTENSIONS


# =====================================================
# PASSWORD MIGRATION
# =====================================================

def migrate_passwords():

    conn = get_db()

    # -------------------------------------------------
    # CUSTOMER PASSWORDS
    # -------------------------------------------------

    customers = conn.execute("""
        SELECT id, password
        FROM customers
    """).fetchall()

    for row in customers:

        password = row["password"]

        if (
            password
            and not is_hashed_password(password)
        ):

            hashed_password = generate_password_hash(
                password
            )

            conn.execute("""
                UPDATE customers
                SET password = ?
                WHERE id = ?
            """, (
                hashed_password,
                row["id"]
            ))

    # -------------------------------------------------
    # PROVIDER PASSWORDS
    # -------------------------------------------------

    providers = conn.execute("""
        SELECT id, password
        FROM providers
    """).fetchall()

    for row in providers:

        password = row["password"]

        if (
            password
            and not is_hashed_password(password)
        ):

            hashed_password = generate_password_hash(
                password
            )

            conn.execute("""
                UPDATE providers
                SET password = ?
                WHERE id = ?
            """, (
                hashed_password,
                row["id"]
            ))

    conn.commit()
    conn.close()


# =====================================================
# CREATE DATABASE
# =====================================================

def create_database():

    conn = get_db()

    # =================================================
    # CUSTOMERS
    # =================================================

    conn.execute("""
        CREATE TABLE IF NOT EXISTS customers (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            name TEXT NOT NULL,

            email TEXT UNIQUE NOT NULL,

            password TEXT NOT NULL,

            phone TEXT DEFAULT ''
        )
    """)

    # =================================================
    # PROVIDERS
    # =================================================

    conn.execute("""
        CREATE TABLE IF NOT EXISTS providers (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            name TEXT NOT NULL,

            email TEXT UNIQUE NOT NULL,

            password TEXT NOT NULL,

            service TEXT NOT NULL,

            phone TEXT NOT NULL
        )
    """)

    # -------------------------------------------------
    # PROVIDER LOCATION
    # -------------------------------------------------

    add_column_if_missing(
        conn,
        "providers",
        "location",
        "TEXT DEFAULT 'Nagercoil'"
    )

    # -------------------------------------------------
    # PROVIDER PRICE
    # -------------------------------------------------

    add_column_if_missing(
        conn,
        "providers",
        "price",
        "INTEGER DEFAULT 300"
    )

    # -------------------------------------------------
    # PROVIDER PHOTO
    # -------------------------------------------------

    add_column_if_missing(
        conn,
        "providers",
        "photo",
        "TEXT DEFAULT ''"
    )

    # -------------------------------------------------
    # VERIFIED BADGE
    # -------------------------------------------------

    add_column_if_missing(
        conn,
        "providers",
        "verified",
        "INTEGER DEFAULT 0"
    )

    # =================================================
    # BOOKINGS
    # =================================================

    conn.execute("""
        CREATE TABLE IF NOT EXISTS bookings (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            customer_name TEXT NOT NULL,

            phone TEXT NOT NULL,

            address TEXT NOT NULL,

            service TEXT NOT NULL,

            provider TEXT NOT NULL,

            provider_email TEXT,

            booking_date TEXT NOT NULL,

            booking_time TEXT NOT NULL,

            problem TEXT NOT NULL,

            status TEXT NOT NULL DEFAULT 'Pending'
        )
    """)

    # -------------------------------------------------
    # BOOKING MIGRATION
    # -------------------------------------------------

    add_column_if_missing(
        conn,
        "bookings",
        "customer_email",
        "TEXT"
    )

    add_column_if_missing(
        conn,
        "bookings",
        "provider_email",
        "TEXT"
    )

    add_column_if_missing(
        conn,
        "bookings",
        "status",
        "TEXT DEFAULT 'Pending'"
    )

    # =================================================
    # REVIEWS
    # =================================================

    conn.execute("""
        CREATE TABLE IF NOT EXISTS reviews (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            booking_id INTEGER NOT NULL,

            customer_name TEXT NOT NULL,

            customer_email TEXT,

            provider_name TEXT NOT NULL,

            provider_email TEXT NOT NULL,

            rating INTEGER NOT NULL,

            review TEXT NOT NULL,

            created_at TEXT NOT NULL
        )
    """)

    # -------------------------------------------------
    # REVIEW MIGRATION
    # -------------------------------------------------

    add_column_if_missing(
        conn,
        "reviews",
        "customer_email",
        "TEXT"
    )

    add_column_if_missing(
        conn,
        "reviews",
        "provider_email",
        "TEXT"
    )

    add_column_if_missing(
        conn,
        "reviews",
        "created_at",
        "TEXT"
    )

    # =================================================
    # FIX EMPTY STATUS
    # =================================================

    conn.execute("""
        UPDATE bookings

        SET status = 'Pending'

        WHERE status IS NULL

        OR TRIM(status) = ''
    """)

    # =================================================
    # DEFAULT PROVIDERS
    # =================================================

    provider_count = conn.execute("""
        SELECT COUNT(*)
        FROM providers
    """).fetchone()[0]

    if provider_count == 0:

        default_providers = [

            (
                "Arun Kumar",
                "arun@nammaservice.com",
                "12345",
                "Electrician",
                "9876543210",
                "Nagercoil",
                300,
                "",
                0
            ),

            (
                "Suresh Plumbing",
                "suresh@nammaservice.com",
                "12345",
                "Plumber",
                "9000011111",
                "Nagercoil",
                300,
                "",
                0
            ),

            (
                "Kannan Motors",
                "kannan@nammaservice.com",
                "12345",
                "Mechanic",
                "9000022222",
                "Nagercoil",
                500,
                "",
                0
            ),

            (
                "Cool Air Services",
                "coolair@nammaservice.com",
                "12345",
                "AC Service",
                "9000033333",
                "Nagercoil",
                400,
                "",
                0
            ),

            (
                "Mobile Care",
                "mobile@nammaservice.com",
                "12345",
                "Mobile Repair",
                "9000044444",
                "Nagercoil",
                300,
                "",
                0
            )
        ]

        conn.executemany("""
            INSERT INTO providers
            (
                name,
                email,
                password,
                service,
                phone,
                location,
                price,
                photo,
                verified
            )

            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, default_providers)

    # =================================================
    # CONNECT OLD BOOKINGS
    # =================================================

    conn.execute("""
        UPDATE bookings

        SET provider_email = (

            SELECT email

            FROM providers

            WHERE LOWER(TRIM(providers.name))
                = LOWER(TRIM(bookings.provider))
        )

        WHERE provider_email IS NULL

        OR TRIM(provider_email) = ''
    """)

    # =================================================
    # CONNECT OLD REVIEWS
    # =================================================

    conn.execute("""
        UPDATE reviews

        SET provider_email = (

            SELECT email

            FROM providers

            WHERE LOWER(TRIM(providers.name))
                = LOWER(TRIM(reviews.provider_name))
        )

        WHERE provider_email IS NULL

        OR TRIM(provider_email) = ''
    """)

    # =================================================
    # FIX EMPTY PHOTO
    # =================================================

    conn.execute("""
        UPDATE providers

        SET photo = ''

        WHERE photo IS NULL
    """)

    # =================================================
    # FIX EMPTY VERIFIED
    # =================================================

    conn.execute("""
        UPDATE providers

        SET verified = 0

        WHERE verified IS NULL
    """)

    conn.commit()
    conn.close()

    migrate_passwords()


# =====================================================
# HOME
# =====================================================

@app.route("/")
def home():

    return send_from_directory(
        BASE_DIR,
        "index.html"
    )


# =====================================================
# CSS
# =====================================================

@app.route("/style.css")
def style():

    return send_from_directory(
        BASE_DIR,
        "style.css"
    )


# =====================================================
# PROVIDER PHOTO
# =====================================================

@app.route(
    "/uploads/providers/<path:filename>"
)
def provider_photo(filename):

    return send_from_directory(
        app.config["UPLOAD_FOLDER"],
        filename
    )


# =====================================================
# CUSTOMER SIGNUP
# =====================================================

@app.route(
    "/api/customer/signup",
    methods=["POST"]
)
def customer_signup():

    data = request.get_json() or {}

    name = str(
        data.get("name", "")
    ).strip()

    email = str(
        data.get("email", "")
    ).strip().lower()

    password = str(
        data.get("password", "")
    )

    phone = str(
        data.get("phone", "")
    ).strip()

    if (
        not name
        or not email
        or not password
        or not phone
    ):

        return jsonify({
            "success": False,
            "message":
                "Please fill all fields."
        }), 400

    if len(password) < 5:

        return jsonify({
            "success": False,
            "message":
                "Password must be at least 5 characters."
        }), 400

    conn = get_db()

    existing = conn.execute("""
        SELECT id

        FROM customers

        WHERE LOWER(email) = ?
    """, (
        email,
    )).fetchone()

    if existing:

        conn.close()

        return jsonify({
            "success": False,
            "message":
                "Customer email already registered."
        }), 409

    hashed_password = generate_password_hash(
        password
    )

    conn.execute("""
        INSERT INTO customers
        (
            name,
            email,
            password,
            phone
        )

        VALUES (?, ?, ?, ?)
    """, (
        name,
        email,
        hashed_password,
        phone
    ))

    conn.commit()
    conn.close()

    return jsonify({
        "success": True,
        "message":
            "Customer account created successfully!"
    })


# =====================================================
# CUSTOMER LOGIN
# =====================================================

@app.route(
    "/api/customer/login",
    methods=["POST"]
)
def customer_login():

    data = request.get_json() or {}

    email = str(
        data.get("email", "")
    ).strip().lower()

    password = str(
        data.get("password", "")
    )

    if (
        not email
        or not password
    ):

        return jsonify({
            "success": False,
            "message":
                "Please enter email and password."
        }), 400

    conn = get_db()

    customer = conn.execute("""
        SELECT *

        FROM customers

        WHERE LOWER(email) = ?
    """, (
        email,
    )).fetchone()

    conn.close()

    if not customer:

        return jsonify({
            "success": False,
            "message":
                "Invalid email or password."
        }), 401

    try:

        password_valid = check_password_hash(
            customer["password"],
            password
        )

    except Exception:

        password_valid = (
            customer["password"] == password
        )

    if not password_valid:

        return jsonify({
            "success": False,
            "message":
                "Invalid email or password."
        }), 401

    return jsonify({

        "success": True,

        "message":
            "Customer login successful!",

        "customer": {

            "id":
                customer["id"],

            "name":
                customer["name"],

            "email":
                customer["email"],

            "phone":
                customer["phone"]
        }
    })


# =====================================================
# PROVIDER SIGNUP
# =====================================================

@app.route(
    "/api/provider/signup",
    methods=["POST"]
)
@app.route(
    "/api/provider-register",
    methods=["POST"]
)
def provider_signup():

    data = request.get_json() or {}

    name = str(
        data.get("name", "")
    ).strip()

    email = str(
        data.get("email", "")
    ).strip().lower()

    password = str(
        data.get("password", "")
    )

    service = str(
        data.get("service", "")
    ).strip()

    phone = str(
        data.get("phone", "")
    ).strip()

    location = str(
        data.get(
            "location",
            "Nagercoil"
        )
    ).strip()

    price_value = data.get(
        "price",
        300
    )

    try:

        price = int(
            price_value
        )

    except Exception:

        price = 300

    if (
        not name
        or not email
        or not password
        or not service
        or not phone
    ):

        return jsonify({
            "success": False,
            "message":
                "Please fill all provider fields."
        }), 400

    if len(password) < 5:

        return jsonify({
            "success": False,
            "message":
                "Password must be at least 5 characters."
        }), 400

    conn = get_db()

    existing = conn.execute("""
        SELECT id

        FROM providers

        WHERE LOWER(email) = ?
    """, (
        email,
    )).fetchone()

    if existing:

        conn.close()

        return jsonify({
            "success": False,
            "message":
                "Provider email already registered."
        }), 409

    hashed_password = generate_password_hash(
        password
    )

    conn.execute("""
        INSERT INTO providers
        (
            name,
            email,
            password,
            service,
            phone,
            location,
            price,
            photo,
            verified
        )

        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        name,
        email,
        hashed_password,
        service,
        phone,
        location,
        price,
        "",
        0
    ))

    conn.commit()
    conn.close()

    return jsonify({
        "success": True,
        "message":
            "Provider registration successful!"
    })


# =====================================================
# PROVIDER LOGIN
# =====================================================

@app.route(
    "/api/provider/login",
    methods=["POST"]
)
@app.route(
    "/api/provider-login",
    methods=["POST"]
)
def provider_login():

    data = request.get_json() or {}

    email = str(
        data.get("email", "")
    ).strip().lower()

    password = str(
        data.get("password", "")
    )

    if (
        not email
        or not password
    ):

        return jsonify({
            "success": False,
            "message":
                "Please enter provider email and password."
        }), 400

    conn = get_db()

    provider = conn.execute("""
        SELECT *

        FROM providers

        WHERE LOWER(email) = ?
    """, (
        email,
    )).fetchone()

    conn.close()

    if not provider:

        return jsonify({
            "success": False,
            "message":
                "Invalid provider email or password."
        }), 401

    try:

        password_valid = check_password_hash(
            provider["password"],
            password
        )

    except Exception:

        password_valid = (
            provider["password"] == password
        )

    if not password_valid:

        return jsonify({
            "success": False,
            "message":
                "Invalid provider email or password."
        }), 401

    return jsonify({

        "success": True,

        "message":
            "Provider login successful!",

        "provider": {

            "id":
                provider["id"],

            "name":
                provider["name"],

            "email":
                provider["email"],

            "service":
                provider["service"],

            "phone":
                provider["phone"],

            "location":
                provider["location"]
                or "Nagercoil",

            "price":
                provider["price"]
                or 300,

            "photo":
                provider["photo"]
                or "",

            "verified":
                bool(
                    provider["verified"]
                )
        }
    })


# =====================================================
# PROVIDER PHOTO UPLOAD
# =====================================================

@app.route(
    "/api/provider/photo",
    methods=["POST"]
)
def upload_provider_photo():

    provider_email = str(
        request.form.get(
            "email",
            ""
        )
    ).strip().lower()

    if not provider_email:

        return jsonify({
            "success": False,
            "message":
                "Provider email is required."
        }), 400

    if "photo" not in request.files:

        return jsonify({
            "success": False,
            "message":
                "Please select a provider photo."
        }), 400

    file = request.files["photo"]

    if not file or not file.filename:

        return jsonify({
            "success": False,
            "message":
                "Please select a valid photo."
        }), 400

    if not allowed_file(
        file.filename
    ):

        return jsonify({
            "success": False,
            "message":
                "Only JPG, JPEG, PNG and WEBP images are allowed."
        }), 400

    conn = get_db()

    provider = conn.execute("""
        SELECT id, photo

        FROM providers

        WHERE LOWER(email) = ?
    """, (
        provider_email,
    )).fetchone()

    if not provider:

        conn.close()

        return jsonify({
            "success": False,
            "message":
                "Provider not found."
        }), 404

    old_photo = provider["photo"]

    if old_photo:

        old_path = os.path.join(
            app.config["UPLOAD_FOLDER"],
            old_photo
        )

        if os.path.exists(old_path):

            try:
                os.remove(old_path)
            except Exception:
                pass

    extension = file.filename.rsplit(
        ".",
        1
    )[1].lower()

    new_filename = (
        str(uuid.uuid4())
        + "."
        + extension
    )

    safe_filename = secure_filename(
        new_filename
    )

    save_path = os.path.join(
        app.config["UPLOAD_FOLDER"],
        safe_filename
    )

    file.save(
        save_path
    )

    conn.execute("""
        UPDATE providers

        SET photo = ?

        WHERE id = ?
    """, (
        safe_filename,
        provider["id"]
    ))

    conn.commit()
    conn.close()

    return jsonify({

        "success": True,

        "message":
            "Provider photo uploaded successfully!",

        "photo":
            "/uploads/providers/"
            + safe_filename
    })


# =====================================================
# PROVIDER PROFILE
# =====================================================

@app.route(
    "/api/provider/profile/<path:provider_email>",
    methods=["GET"]
)
def provider_profile(provider_email):

    email = provider_email.strip().lower()

    conn = get_db()

    provider = conn.execute("""
        SELECT
            id,
            name,
            email,
            service,
            phone,
            location,
            price,
            photo,
            verified

        FROM providers

        WHERE LOWER(email) = ?
    """, (
        email,
    )).fetchone()

    if not provider:

        conn.close()

        return jsonify({
            "success": False,
            "message":
                "Provider not found."
        }), 404

    review_stats = conn.execute("""
        SELECT
            COUNT(*) AS review_count,
            COALESCE(AVG(rating), 0)
                AS average_rating

        FROM reviews

        WHERE LOWER(provider_email) = ?
    """, (
        email,
    )).fetchone()

    conn.close()

    return jsonify({

        "success": True,

        "provider": {

            "id":
                provider["id"],

            "name":
                provider["name"],

            "email":
                provider["email"],

            "service":
                provider["service"],

            "phone":
                provider["phone"],

            "location":
                provider["location"]
                or "Nagercoil",

            "price":
                provider["price"]
                or 300,

            "photo":
                provider["photo"]
                or "",

            "verified":
                bool(
                    provider["verified"]
                ),

            "rating":
                round(
                    float(
                        review_stats["average_rating"]
                        or 0
                    ),
                    1
                ),

            "review_count":
                review_stats["review_count"]
                or 0
        }
    })


# =====================================================
# PROVIDER VERIFICATION
# =====================================================

@app.route(
    "/api/provider/verify",
    methods=["POST"]
)
def verify_provider():

    data = request.get_json() or {}

    provider_email = str(
        data.get(
            "email",
            ""
        )
    ).strip().lower()

    if not provider_email:

        return jsonify({
            "success": False,
            "message":
                "Provider email is required."
        }), 400

    conn = get_db()

    provider = conn.execute("""
        SELECT id

        FROM providers

        WHERE LOWER(email) = ?
    """, (
        provider_email,
    )).fetchone()

    if not provider:

        conn.close()

        return jsonify({
            "success": False,
            "message":
                "Provider not found."
        }), 404

    conn.execute("""
        UPDATE providers

        SET verified = 1

        WHERE id = ?
    """, (
        provider["id"],
    ))

    conn.commit()
    conn.close()

    return jsonify({
        "success": True,
        "message":
            "Provider verified successfully!",
        "verified": True
    })


# =====================================================
# PROVIDERS API
# =====================================================

@app.route(
    "/api/providers"
)
def providers():

    conn = get_db()

    rows = conn.execute("""
        SELECT
            p.id,
            p.name,
            p.email,
            p.service,
            p.phone,
            p.location,
            p.price,
            p.photo,
            p.verified,

            COUNT(r.id)
                AS review_count,

            COALESCE(
                AVG(r.rating),
                0
            )
                AS average_rating

        FROM providers p

        LEFT JOIN reviews r
            ON LOWER(r.provider_email)
            = LOWER(p.email)

        GROUP BY
            p.id,
            p.name,
            p.email,
            p.service,
            p.phone,
            p.location,
            p.price,
            p.photo,
            p.verified

        ORDER BY p.id DESC
    """).fetchall()

    conn.close()

    provider_list = []

    for row in rows:

        rating = float(
            row["average_rating"]
            or 0
        )

        photo = row["photo"] or ""

        photo_url = ""

        if photo:

            photo_url = (
                "/uploads/providers/"
                + photo
            )

        provider_list.append({

            "id":
                row["id"],

            "name":
                row["name"],

            "email":
                row["email"],

            "service":
                row["service"],

            "phone":
                row["phone"],

            "location":
                row["location"]
                or "Nagercoil",

            "price":
                row["price"]
                or 300,

            "rating":
                round(
                    rating,
                    1
                ),

            "review_count":
                row["review_count"]
                or 0,

            "photo":
                photo_url,

            "verified":
                bool(
                    row["verified"]
                )
        })

    return jsonify(
        provider_list
    )


# =====================================================
# CREATE BOOKING
# =====================================================

@app.route(
    "/api/bookings",
    methods=["POST"]
)
def create_booking():

    data = request.get_json() or {}

    customer_name = str(
        data.get(
            "customer_name",
            ""
        )
    ).strip()

    customer_email = str(
        data.get(
            "customer_email",
            ""
        )
    ).strip().lower()

    phone = str(
        data.get(
            "phone",
            ""
        )
    ).strip()

    address = str(
        data.get(
            "address",
            ""
        )
    ).strip()

    service = str(
        data.get(
            "service",
            ""
        )
    ).strip()

    provider_email = str(
        data.get(
            "provider_email",
            ""
        )
    ).strip().lower()

    provider_id = data.get(
        "provider_id"
    )

    booking_date = str(
        data.get(
            "date",
            data.get(
                "booking_date",
                ""
            )
        )
    ).strip()

    booking_time = str(
        data.get(
            "time",
            data.get(
                "booking_time",
                ""
            )
        )
    ).strip()

    problem = str(
        data.get(
            "problem",
            ""
        )
    ).strip()

    if (
        not customer_name
        or not phone
        or not address
        or not service
        or not booking_date
        or not booking_time
        or not problem
    ):

        return jsonify({
            "success": False,
            "message":
                "Please fill all booking fields."
        }), 400

    conn = get_db()

    provider = None

    if provider_email:

        provider = conn.execute("""
            SELECT *

            FROM providers

            WHERE LOWER(email) = ?
        """, (
            provider_email,
        )).fetchone()

    if (
        not provider
        and provider_id
    ):

        try:

            provider = conn.execute("""
                SELECT *

                FROM providers

                WHERE id = ?
            """, (
                int(provider_id),
            )).fetchone()

        except Exception:

            pass

    if not provider:

        conn.close()

        return jsonify({
            "success": False,
            "message":
                "Provider not found."
        }), 404

    conn.execute("""
        INSERT INTO bookings
        (
            customer_name,
            customer_email,
            phone,
            address,
            service,
            provider,
            provider_email,
            booking_date,
            booking_time,
            problem,
            status
        )

        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        customer_name,
        customer_email,
        phone,
        address,
        service,
        provider["name"],
        provider["email"],
        booking_date,
        booking_time,
        problem,
        "Pending"
    ))

    conn.commit()

    booking_id = conn.execute(
        "SELECT last_insert_rowid()"
    ).fetchone()[0]

    conn.close()

    return jsonify({

        "success": True,

        "message":
            "Booking saved successfully!",

        "booking_id":
            booking_id
    })


# =====================================================
# CUSTOMER BOOKINGS
# =====================================================

@app.route(
    "/api/bookings/customer/<path:customer_email>",
    methods=["GET"]
)
def customer_bookings(customer_email):

    email = customer_email.strip().lower()

    conn = get_db()

    rows = conn.execute("""
        SELECT
            b.*,

            b.provider
                AS provider_name,

            b.booking_date
                AS date,

            b.booking_time
                AS time,

            CASE

                WHEN EXISTS (

                    SELECT 1

                    FROM reviews r

                    WHERE r.booking_id = b.id

                )

                THEN 1

                ELSE 0

            END AS reviewed

        FROM bookings b

        WHERE
            LOWER(TRIM(b.customer_email)) = ?

        OR (
            LOWER(TRIM(b.customer_email)) = ''
            AND LOWER(TRIM(b.customer_name)) = ?
        )

        ORDER BY b.id DESC
    """, (
        email,
        email
    )).fetchall()

    conn.close()

    result = []

    for row in rows:

        result.append({

            "id":
                row["id"],

            "customer_name":
                row["customer_name"],

            "customer_email":
                row["customer_email"],

            "phone":
                row["phone"],

            "address":
                row["address"],

            "service":
                row["service"],

            "provider":
                row["provider"],

            "provider_name":
                row["provider_name"],

            "provider_email":
                row["provider_email"],

            "date":
                row["date"],

            "time":
                row["time"],

            "booking_date":
                row["booking_date"],

            "booking_time":
                row["booking_time"],

            "problem":
                row["problem"],

            "status":
                row["status"]
                or "Pending",

            "reviewed":
                bool(
                    row["reviewed"]
                )
        })

    return jsonify(
        result
    )


# =====================================================
# PROVIDER BOOKINGS
# =====================================================

@app.route(
    "/api/bookings/provider/<path:provider_email>",
    methods=["GET"]
)
def provider_bookings(provider_email):

    email = provider_email.strip().lower()

    conn = get_db()

    conn.execute("""
        UPDATE bookings

        SET provider_email = (

            SELECT email

            FROM providers

            WHERE LOWER(TRIM(providers.name))
                = LOWER(TRIM(bookings.provider))
        )

        WHERE provider_email IS NULL

        OR TRIM(provider_email) = ''
    """)

    conn.commit()

    rows = conn.execute("""
        SELECT
            b.*,

            b.provider
                AS provider_name,

            b.booking_date
                AS date,

            b.booking_time
                AS time

        FROM bookings b

        WHERE LOWER(TRIM(b.provider_email)) = ?

        ORDER BY b.id DESC
    """, (
        email,
    )).fetchall()

    conn.close()

    result = []

    for row in rows:

        result.append({

            "id":
                row["id"],

            "customer_name":
                row["customer_name"],

            "customer_email":
                row["customer_email"],

            "phone":
                row["phone"],

            "address":
                row["address"],

            "service":
                row["service"],

            "provider":
                row["provider"],

            "provider_name":
                row["provider_name"],

            "provider_email":
                row["provider_email"],

            "date":
                row["date"],

            "time":
                row["time"],

            "booking_date":
                row["booking_date"],

            "booking_time":
                row["booking_time"],

            "problem":
                row["problem"],

            "status":
                row["status"]
                or "Pending"
        })

    return jsonify(
        result
    )


# =====================================================
# OLD GET BOOKINGS API
# =====================================================

@app.route(
    "/api/bookings",
    methods=["GET"]
)
def get_bookings():

    provider_email = request.args.get(
        "provider_email",
        ""
    ).strip().lower()

    conn = get_db()

    if provider_email:

        rows = conn.execute("""
            SELECT *

            FROM bookings

            WHERE
                LOWER(TRIM(provider_email)) = ?

            OR LOWER(TRIM(provider)) = (

                SELECT LOWER(TRIM(name))

                FROM providers

                WHERE LOWER(TRIM(email)) = ?
            )

            ORDER BY id DESC
        """, (
            provider_email,
            provider_email
        )).fetchall()

    else:

        rows = conn.execute("""
            SELECT *

            FROM bookings

            ORDER BY id DESC
        """).fetchall()

    conn.close()

    result = []

    for row in rows:

        result.append({

            "id":
                row["id"],

            "customer_name":
                row["customer_name"],

            "customer_email":
                row["customer_email"],

            "phone":
                row["phone"],

            "address":
                row["address"],

            "service":
                row["service"],

            "provider":
                row["provider"],

            "provider_name":
                row["provider"],

            "provider_email":
                row["provider_email"],

            "date":
                row["booking_date"],

            "time":
                row["booking_time"],

            "booking_date":
                row["booking_date"],

            "booking_time":
                row["booking_time"],

            "problem":
                row["problem"],

            "status":
                row["status"]
                or "Pending"
        })

    return jsonify(
        result
    )


# =====================================================
# UPDATE BOOKING STATUS
# =====================================================

@app.route(
    "/api/bookings/status",
    methods=["POST"]
)
def update_booking_status():

    data = request.get_json() or {}

    booking_id = data.get(
        "booking_id"
    )

    status = str(
        data.get(
            "status",
            ""
        )
    ).strip()

    if not booking_id:

        return jsonify({
            "success": False,
            "message":
                "Booking ID is required."
        }), 400

    if status not in [
        "Pending",
        "Accepted",
        "Rejected"
    ]:

        return jsonify({
            "success": False,
            "message":
                "Invalid booking status."
        }), 400

    conn = get_db()

    cursor = conn.execute("""
        UPDATE bookings

        SET status = ?

        WHERE id = ?
    """, (
        status,
        booking_id
    ))

    conn.commit()
    conn.close()

    if cursor.rowcount == 0:

        return jsonify({
            "success": False,
            "message":
                "Booking not found."
        }), 404

    return jsonify({

        "success": True,

        "message":
            f"Booking {status.lower()} successfully!"
    })


# =====================================================
# ACCEPT BOOKING
# =====================================================

@app.route(
    "/api/bookings/<int:booking_id>/accept",
    methods=["PUT"]
)
def accept_booking(booking_id):

    return change_booking_status(
        booking_id,
        "Accepted"
    )


# =====================================================
# REJECT BOOKING
# =====================================================

@app.route(
    "/api/bookings/<int:booking_id>/reject",
    methods=["PUT"]
)
def reject_booking(booking_id):

    return change_booking_status(
        booking_id,
        "Rejected"
    )


# =====================================================
# CHANGE BOOKING STATUS
# =====================================================

def change_booking_status(
    booking_id,
    status
):

    conn = get_db()

    cursor = conn.execute("""
        UPDATE bookings

        SET status = ?

        WHERE id = ?
    """, (
        status,
        booking_id
    ))

    conn.commit()
    conn.close()

    if cursor.rowcount == 0:

        return jsonify({
            "success": False,
            "message":
                "Booking not found."
        }), 404

    return jsonify({

        "success": True,

        "message":
            f"Booking {status.lower()} successfully!"
    })


# =====================================================
# SUBMIT REVIEW
# =====================================================

@app.route(
    "/api/reviews",
    methods=["POST"]
)
def submit_review():

    data = request.get_json() or {}

    booking_id = data.get(
        "booking_id"
    )

    rating = data.get(
        "rating"
    )

    review_text = str(
        data.get(
            "review",
            ""
        )
    ).strip()

    if (
        not booking_id
        or not rating
        or not review_text
    ):

        return jsonify({
            "success": False,
            "message":
                "Please provide rating and review."
        }), 400

    try:

        rating = int(
            rating
        )

    except Exception:

        return jsonify({
            "success": False,
            "message":
                "Invalid rating."
        }), 400

    if rating < 1 or rating > 5:

        return jsonify({
            "success": False,
            "message":
                "Rating must be between 1 and 5."
        }), 400

    conn = get_db()

    booking = conn.execute("""
        SELECT *

        FROM bookings

        WHERE id = ?
    """, (
        booking_id,
    )).fetchone()

    if not booking:

        conn.close()

        return jsonify({
            "success": False,
            "message":
                "Booking not found."
        }), 404

    if booking["status"] != "Accepted":

        conn.close()

        return jsonify({
            "success": False,
            "message":
                "Only accepted bookings can be reviewed."
        }), 400

    existing_review = conn.execute("""
        SELECT id

        FROM reviews

        WHERE booking_id = ?
    """, (
        booking_id,
    )).fetchone()

    if existing_review:

        conn.close()

        return jsonify({
            "success": False,
            "message":
                "This booking has already been reviewed."
        }), 409

    now = datetime.now().strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    conn.execute("""
        INSERT INTO reviews
        (
            booking_id,
            customer_name,
            customer_email,
            provider_name,
            provider_email,
            rating,
            review,
            created_at
        )

        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        booking_id,
        booking["customer_name"],
        booking["customer_email"],
        booking["provider"],
        booking["provider_email"],
        rating,
        review_text,
        now
    ))

    conn.commit()
    conn.close()

    return jsonify({
        "success": True,
        "message":
            "Review submitted successfully!"
    })


# =====================================================
# GET PROVIDER REVIEWS
# =====================================================

@app.route(
    "/api/reviews/provider/<path:provider_email>",
    methods=["GET"]
)
def get_provider_reviews(provider_email):

    email = provider_email.strip().lower()

    conn = get_db()

    rows = conn.execute("""
        SELECT
            id,
            booking_id,
            customer_name,
            customer_email,
            provider_name,
            provider_email,
            rating,
            review,
            created_at

        FROM reviews

        WHERE LOWER(TRIM(provider_email)) = ?

        ORDER BY id DESC
    """, (
        email,
    )).fetchall()

    conn.close()

    reviews = []

    for row in rows:

        reviews.append({

            "id":
                row["id"],

            "booking_id":
                row["booking_id"],

            "customer_name":
                row["customer_name"],

            "customer_email":
                row["customer_email"],

            "provider_name":
                row["provider_name"],

            "provider_email":
                row["provider_email"],

            "rating":
                row["rating"],

            "review":
                row["review"],

            "created_at":
                row["created_at"]
        })

    return jsonify({

        "success": True,

        "reviews":
            reviews
    })


# =====================================================
# ERROR - FILE TOO LARGE
# =====================================================

@app.errorhandler(413)
def file_too_large(error):

    return jsonify({
        "success": False,
        "message":
            "Photo is too large. Maximum size is 5 MB."
    }), 413


# =====================================================
# RUN APP
# =====================================================

if __name__ == "__main__":

    create_database()

    # -------------------------------------------------
    # LOCAL:
    # http://127.0.0.1:5000
    #
    # NETWORK:
    # http://YOUR-LAN-IP:5000
    #
    # ONLINE HOST:
    # PORT is automatically provided by hosting service
    # -------------------------------------------------

    port = int(
        os.environ.get(
            "PORT",
            5000
        )
    )

    app.run(
        debug=False,
        host="0.0.0.0",
        port=port
    )