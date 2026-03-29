# ===================================================
# Student Management System - Flask + SQLite
# A complete CRUD web application with photo upload
# ===================================================

import os
import uuid
from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory
from werkzeug.utils import secure_filename
import sqlite3

# Initialize Flask application
app = Flask(__name__)
app.secret_key = 'student_management_secret_key'  # Required for flash messages

# Upload configuration
UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'uploads')
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024  # 5MB max file size


def allowed_file(filename):
    """Check if the uploaded file has an allowed extension."""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def save_uploaded_photo(file):
    """
    Save an uploaded photo file to the uploads directory.
    Returns the filename if successful, or None if no valid file.
    """
    if file and file.filename and allowed_file(file.filename):
        # Generate a unique filename to avoid collisions
        ext = file.filename.rsplit('.', 1)[1].lower()
        unique_name = f"{uuid.uuid4().hex}.{ext}"
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], unique_name)
        file.save(filepath)
        return unique_name
    return None


# ===================================================
# Database Helper Functions
# ===================================================

def get_db_connection():
    """
    Create and return a database connection.
    Uses Row factory so we can access columns by name.
    """
    conn = sqlite3.connect('students.db')
    conn.row_factory = sqlite3.Row  # Access columns by name (e.g., row['name'])
    return conn


def init_db():
    """
    Initialize the database.
    Creates the 'students' table if it does not exist.
    Also handles migration: adds 'photo' column if missing.
    """
    # Ensure uploads directory exists
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

    conn = get_db_connection()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            age INTEGER NOT NULL,
            course TEXT NOT NULL,
            photo TEXT DEFAULT NULL
        )
    ''')
    conn.commit()

    # Migration: add 'photo' column if it doesn't exist (for existing databases)
    cursor = conn.execute("PRAGMA table_info(students)")
    columns = [col[1] for col in cursor.fetchall()]
    if 'photo' not in columns:
        conn.execute('ALTER TABLE students ADD COLUMN photo TEXT DEFAULT NULL')
        conn.commit()

    conn.close()


# ===================================================
# Routes
# ===================================================

@app.route('/')
def index():
    """
    Homepage - Display all students in a table.
    Fetches all records from the 'students' table.
    """
    conn = get_db_connection()
    students = conn.execute('SELECT * FROM students').fetchall()
    conn.close()
    return render_template('index.html', students=students)


@app.route('/add', methods=['GET', 'POST'])
def add():
    """
    Add Student page.
    GET: Display the add student form.
    POST: Insert new student into the database (with optional photo).
    """
    if request.method == 'POST':
        # Get form data
        name = request.form['name']
        age = request.form['age']
        course = request.form['course']

        # Validate inputs - no empty fields allowed
        if not name or not age or not course:
            flash('All fields are required!', 'error')
            return redirect(url_for('add'))

        # Handle photo upload
        photo_filename = None
        if 'photo' in request.files:
            photo_filename = save_uploaded_photo(request.files['photo'])

        # Insert new student into database
        conn = get_db_connection()
        conn.execute(
            'INSERT INTO students (name, age, course, photo) VALUES (?, ?, ?, ?)',
            (name, age, course, photo_filename)
        )
        conn.commit()
        conn.close()

        flash('Student added successfully!', 'success')
        return redirect(url_for('index'))

    # GET request - show the form
    return render_template('add.html')


@app.route('/edit/<int:id>', methods=['GET', 'POST'])
def edit(id):
    """
    Edit Student page.
    GET: Display the edit form with pre-filled data.
    POST: Update the student record in the database (with optional photo).
    """
    conn = get_db_connection()

    if request.method == 'POST':
        # Get updated form data
        name = request.form['name']
        age = request.form['age']
        course = request.form['course']

        # Validate inputs - no empty fields allowed
        if not name or not age or not course:
            flash('All fields are required!', 'error')
            return redirect(url_for('edit', id=id))

        # Handle photo upload
        photo_filename = None
        if 'photo' in request.files:
            photo_filename = save_uploaded_photo(request.files['photo'])

        if photo_filename:
            # Delete old photo if exists
            old_student = conn.execute('SELECT photo FROM students WHERE id = ?', (id,)).fetchone()
            if old_student and old_student['photo']:
                old_path = os.path.join(app.config['UPLOAD_FOLDER'], old_student['photo'])
                if os.path.exists(old_path):
                    os.remove(old_path)

            # Update with new photo
            conn.execute(
                'UPDATE students SET name = ?, age = ?, course = ?, photo = ? WHERE id = ?',
                (name, age, course, photo_filename, id)
            )
        else:
            # Check if user wants to remove photo
            remove_photo = request.form.get('remove_photo')
            if remove_photo:
                old_student = conn.execute('SELECT photo FROM students WHERE id = ?', (id,)).fetchone()
                if old_student and old_student['photo']:
                    old_path = os.path.join(app.config['UPLOAD_FOLDER'], old_student['photo'])
                    if os.path.exists(old_path):
                        os.remove(old_path)
                conn.execute(
                    'UPDATE students SET name = ?, age = ?, course = ?, photo = NULL WHERE id = ?',
                    (name, age, course, id)
                )
            else:
                # Update without changing photo
                conn.execute(
                    'UPDATE students SET name = ?, age = ?, course = ? WHERE id = ?',
                    (name, age, course, id)
                )

        conn.commit()
        conn.close()

        flash('Student updated successfully!', 'success')
        return redirect(url_for('index'))

    # GET request - fetch existing data and show form
    student = conn.execute('SELECT * FROM students WHERE id = ?', (id,)).fetchone()
    conn.close()

    if student is None:
        flash('Student not found!', 'error')
        return redirect(url_for('index'))

    return render_template('edit.html', student=student)


@app.route('/delete/<int:id>')
def delete(id):
    """
    Delete a student record.
    Deletes the student with the given ID (and their photo) and redirects to homepage.
    """
    conn = get_db_connection()

    # Delete the photo file if exists
    student = conn.execute('SELECT photo FROM students WHERE id = ?', (id,)).fetchone()
    if student and student['photo']:
        photo_path = os.path.join(app.config['UPLOAD_FOLDER'], student['photo'])
        if os.path.exists(photo_path):
            os.remove(photo_path)

    conn.execute('DELETE FROM students WHERE id = ?', (id,))
    conn.commit()
    conn.close()

    flash('Student deleted successfully!', 'success')
    return redirect(url_for('index'))


@app.route('/uploads/<filename>')
def uploaded_file(filename):
    """Serve uploaded photo files."""
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)


# ===================================================
# Run the Application
# ===================================================

if __name__ == '__main__':
    init_db()  # Create database and table if they don't exist
    app.run(debug=True)  # Run in debug mode for development
