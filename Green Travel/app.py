from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import json

app = Flask(__name__)
app.config.from_object('config.Config')

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# Database Models
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(120), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_admin = db.Column(db.Boolean, default=False)

class TravelRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    distance = db.Column(db.Float, nullable=False)
    vehicle_type = db.Column(db.String(50), nullable=False)
    co2_emitted = db.Column(db.Float, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# CO2 Emission factors (kg CO2 per km)
CO2_FACTORS = {
    'electric_car': 0.05,
    'hybrid_car': 0.12,
    'petrol_car': 0.21,
    'diesel_car': 0.25,
    'bus': 0.08,
    'train': 0.04,
    'bicycle': 0.00,
    'walking': 0.00,
    'motorcycle': 0.14
}

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        
        if User.query.filter_by(username=username).first():
            flash('Username already exists')
            return redirect(url_for('register'))
        
        if User.query.filter_by(email=email).first():
            flash('Email already registered')
            return redirect(url_for('register'))
        
        user = User(
            username=username,
            email=email,
            password_hash=generate_password_hash(password)
        )
        db.session.add(user)
        db.session.commit()
        
        flash('Registration successful! Please login.')
        return redirect(url_for('login'))
    
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = User.query.filter_by(username=username).first()
        
        if user and check_password_hash(user.password_hash, password):
            login_user(user)
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid credentials')
    
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))

@app.route('/dashboard')
@login_required
def dashboard():
    user_records = TravelRecord.query.filter_by(user_id=current_user.id).order_by(TravelRecord.created_at.desc()).limit(5).all()
    return render_template('dashboard.html', records=user_records)

@app.route('/input', methods=['GET', 'POST'])
@login_required
def input_distance():
    if request.method == 'POST':
        distance = float(request.form['distance'])
        results = calculate_emissions(distance)
        return render_template('results.html', distance=distance, results=results)
    
    return render_template('input.html')

def calculate_emissions(distance):
    results = {}
    for vehicle, factor in CO2_FACTORS.items():
        co2 = distance * factor
        results[vehicle] = {
            'co2': round(co2, 2),
            'percentage': 0  # Will calculate after all emissions
        }
    
    # Calculate percentages
    total_co2 = sum(item['co2'] for item in results.values() if item['co2'] > 0)
    for vehicle in results:
        if results[vehicle]['co2'] > 0:
            results[vehicle]['percentage'] = round((results[vehicle]['co2'] / total_co2) * 100, 1)
    
    return results

@app.route('/save_record', methods=['POST'])
@login_required
def save_record():
    data = request.json
    record = TravelRecord(
        user_id=current_user.id,
        distance=data['distance'],
        vehicle_type=data['vehicle'],
        co2_emitted=data['co2']
    )
    db.session.add(record)
    db.session.commit()
    return jsonify({'success': True})

@app.route('/analytics')
@login_required
def analytics():
    user_records = TravelRecord.query.filter_by(user_id=current_user.id).all()
    
    total_co2 = sum(record.co2_emitted for record in user_records)
    total_distance = sum(record.distance for record in user_records)
    
    vehicle_stats = {}
    for record in user_records:
        if record.vehicle_type in vehicle_stats:
            vehicle_stats[record.vehicle_type] += record.co2_emitted
        else:
            vehicle_stats[record.vehicle_type] = record.co2_emitted
    
    return render_template('analytics.html', 
                         total_co2=round(total_co2, 2),
                         total_distance=round(total_distance, 2),
                         vehicle_stats=vehicle_stats)

@app.route('/admin')
@login_required
def admin():
    if not current_user.is_admin:
        flash('Access denied')
        return redirect(url_for('dashboard'))
    
    users = User.query.all()
    total_records = TravelRecord.query.count()
    return render_template('admin.html', users=users, total_records=total_records)

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)