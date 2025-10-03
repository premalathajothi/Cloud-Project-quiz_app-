import os
import csv
from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from werkzeug.utils import secure_filename

# Configuration
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key')
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(BASE_DIR, 'quizzes.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
ALLOWED_EXTENSIONS = {'csv'}

db = SQLAlchemy(app)

# Models
class Quiz(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    questions = db.relationship('Question', backref='quiz', cascade='all, delete-orphan', lazy=True)

class Question(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.Integer, db.ForeignKey('quiz.id'), nullable=False)
    text = db.Column(db.Text, nullable=False)
    option_a = db.Column(db.String(500), nullable=False)
    option_b = db.Column(db.String(500), nullable=False)
    option_c = db.Column(db.String(500), nullable=False)
    option_d = db.Column(db.String(500), nullable=False)
    correct = db.Column(db.String(1), nullable=False)  # 'A'|'B'|'C'|'D'

# Helpers
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# Routes
@app.route('/')
def home():
    quizzes = Quiz.query.all()
    return render_template('base.html', quizzes=quizzes)

@app.route('/teacher')
def teacher():
    quizzes = Quiz.query.order_by(Quiz.id.desc()).all()
    return render_template('teacher_upload.html', quizzes=quizzes)

@app.route('/teacher/upload', methods=['POST'])
def teacher_upload():
    title = request.form.get('title') or 'Untitled Quiz'
    file = request.files.get('file')
    if not file or file.filename == '':
        flash('Please choose a CSV file to upload.', 'error')
        return redirect(url_for('teacher'))
    if not allowed_file(file.filename):
        flash('Only CSV files are allowed.', 'error')
        return redirect(url_for('teacher'))

    filename = secure_filename(file.filename)
    save_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(save_path)

    # Create quiz entry
    quiz = Quiz(title=title)
    db.session.add(quiz)
    db.session.flush()  # to get quiz.id before commit

    # Read CSV. Expected columns: question,option_a,option_b,option_c,option_d,correct
    with open(save_path, newline='', encoding='utf-8') as csvfile:
        reader = csv.DictReader(csvfile)
        expected = {'question','option_a','option_b','option_c','option_d','correct'}
        if not expected.issubset(set(reader.fieldnames or [])):
            db.session.rollback()
            flash('CSV file header invalid. Required headers: question,option_a,option_b,option_c,option_d,correct', 'error')
            return redirect(url_for('teacher'))
        count = 0
        for row in reader:
            q_text = (row.get('question') or '').strip()
            if not q_text:
                continue
            q = Question(
                quiz_id=quiz.id,
                text=q_text,
                option_a=(row.get('option_a') or '').strip(),
                option_b=(row.get('option_b') or '').strip(),
                option_c=(row.get('option_c') or '').strip(),
                option_d=(row.get('option_d') or '').strip(),
                correct=(row.get('correct') or 'A').strip().upper()[0]
            )
            # validate correct
            if q.correct not in ('A','B','C','D'):
                q.correct = 'A'
            db.session.add(q)
            count += 1

    if count == 0:
        db.session.rollback()
        flash('No valid questions found in CSV.', 'error')
        return redirect(url_for('teacher'))

    db.session.commit()
    flash(f'Quiz "{title}" uploaded with {count} questions.', 'success')
    return redirect(url_for('home'))

@app.route('/quiz/<int:quiz_id>')
def take_quiz(quiz_id):
    quiz = Quiz.query.get_or_404(quiz_id)
    return render_template('student_quiz.html', quiz=quiz)

@app.route('/quiz/<int:quiz_id>/submit', methods=['POST'])
def submit_quiz(quiz_id):
    quiz = Quiz.query.get_or_404(quiz_id)
    total = len(quiz.questions)
    score = 0
    details = []
    for q in quiz.questions:
        selected = request.form.get(f'q_{q.id}', '').upper()
        correct = q.correct.upper()
        is_correct = (selected == correct)
        if is_correct:
            score += 1
        details.append({
            'question': q.text,
            'selected': selected,
            'correct': correct,
            'is_correct': is_correct,
            'options': {
                'A': q.option_a,
                'B': q.option_b,
                'C': q.option_c,
                'D': q.option_d
            }
        })
    percent = (score / total * 100) if total else 0
    return render_template('result.html', quiz=quiz, score=score, total=total, percent=percent, details=details)

# Static file route for uploaded CSVs (optional)
@app.route('/uploads/<path:filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

# CLI helper to init DB
@app.cli.command('initdb')
def initdb_command():
    db.create_all()
    print('Initialized the database.')

# if __name__ == '__main__':
#     db.create_all()
#     app.run(debug=True)
if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)
