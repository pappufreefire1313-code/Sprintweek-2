
from flask import Flask, render_template, request, redirect, url_for, session
import mysql.connector
from .config import Config
import uuid


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    # AI keyword categorizer (temporary implementation)
    def categorize_complaint(text):
        text_lower = text.lower()

        categories = {
            'Road': ['road', 'pothole', 'street', 'traffic', 'pavement', 'highway'],
            'Water': ['water', 'leak', 'pipe', 'drain', 'flood', 'supply'],
            'Electricity': ['electricity', 'power', 'wire', 'light', 'blackout', 'current'],
            'Waste': ['waste', 'garbage', 'trash', 'dump', 'litter', 'cleaning'],
            'Safety': ['safety', 'crime', 'police', 'danger', 'accident', 'harassment']
        }

        scores = {cat: 0 for cat in categories}

        for category, keywords in categories.items():
            for keyword in keywords:
                if keyword in text_lower:
                    scores[category] += 1

        best_category = max(scores, key=scores.get)
        return best_category if scores[best_category] > 0 else 'Other'

    # Database connection
    def get_db_connection():
        return mysql.connector.connect(
            host=app.config["DB_HOST"],
            port=app.config["DB_PORT"],
            user=app.config["DB_USER"],
            password=app.config["DB_PASSWORD"],
            database=app.config["DB_NAME"]
        )

    app.get_db_connection = get_db_connection
    from .auth.password_reset import init_password_reset
    init_password_reset(app)
    from .citizen.complaint_history import complaint_history_bp
    app.register_blueprint(complaint_history_bp)

    # Homepage
    @app.route("/")
    def home():
        db_status = "Offline"
        table_count = 0

        try:
            conn = app.get_db_connection()

            if conn.is_connected():
                db_status = "Online & Connected"
                cursor = conn.cursor()
                cursor.execute("SHOW TABLES")
                tables = cursor.fetchall()
                table_count = len(tables)
                cursor.close()
                conn.close()

        except Exception as e:
            db_status = "Error: Cannot connect to Database"
            print(f"Database error: {e}")

        return render_template(
            'index.html',
            app_name="AAWAZSETU",
            status=db_status,
            table_count=table_count
        )

    # Database testing routes
    @app.route("/test-db")
    def test_db():
        try:
            conn = app.get_db_connection()

            if conn.is_connected():
                conn.close()
                return {
                    "message": "MySQL connection successful!",
                    "status": "Connected"
                }

        except Exception as e:
            return {
                "message": "Database connection failed",
                "error": str(e)
            }, 500

    @app.route("/test-tables")
    def test_tables():
        try:
            conn = app.get_db_connection()
            cursor = conn.cursor()
            cursor.execute("SHOW TABLES")
            tables = cursor.fetchall()

            cursor.close()
            conn.close()

            table_names = [table[0] for table in tables]

            return {
                "message": "Tables in database",
                "tables": table_names,
                "count": len(table_names)
            }

        except Exception as e:
            return {"error": str(e)}, 500

    # Complaint wizard: Step 1
    @app.route("/complaint/step1", methods=['GET', 'POST'])
    def complaint_step1():
        if request.method == 'POST':
            description = request.form['description']
            detected_category = categorize_complaint(description)

            session['category'] = detected_category
            session['description'] = description
            session['session_ref'] = f"KMC-W07-{str(uuid.uuid4())[:6].upper()}"

            return redirect(url_for('complaint_step2'))

        return render_template('complaint_step1.html')

    # Complaint wizard: Step 2
    @app.route("/complaint/step2", methods=['GET', 'POST'])
    def complaint_step2():
        if 'category' not in session:
            return redirect(url_for('complaint_step1'))

        if request.method == 'POST':
            if 'photo' in request.files:
                photo = request.files['photo']

                if photo.filename != '':
                    session['photo_filename'] = photo.filename
                else:
                    session['photo_filename'] = 'no_photo.jpg'

            return redirect(url_for('complaint_step3'))

        return render_template('complaint_step2.html')

    # Complaint wizard: Step 3
    @app.route("/complaint/step3", methods=['GET', 'POST'])
    def complaint_step3():
        if 'category' not in session:
            return redirect(url_for('complaint_step1'))

        if request.method == 'POST':
            latitude = request.form.get('latitude', 27.7172)
            longitude = request.form.get('longitude', 85.3240)

            conn = None
            cursor = None

            try:
                conn = app.get_db_connection()
                cursor = conn.cursor()

                sql = """
                    INSERT INTO COMPLAINTS
                    (user_id, ward_id, title, description, category,
                     latitude, longitude, photo_url, session_ref, status)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'Pending')
                """

                cursor.execute(sql, (
                    1,
                    1,
                    session.get('category'),
                    session.get('description'),
                    session.get('category'),
                    latitude,
                    longitude,
                    session.get('photo_filename', 'no_photo.jpg'),
                    session.get('session_ref')
                ))

                conn.commit()
                session.clear()

                return """
                    <h1 style="text-align:center; margin-top:50px; color:green;">
                        Complaint Submitted Successfully!
                    </h1>
                    <div style="text-align:center;">
                        <a href="/">Go Home</a>
                    </div>
                """

            except Exception as e:
                return f"<h1>Database Error:</h1><p>{str(e)}</p>", 500

            finally:
                if cursor is not None:
                    cursor.close()
                if conn is not None and conn.is_connected():
                    conn.close()

        return render_template('complaint_step3.html')

    return app
