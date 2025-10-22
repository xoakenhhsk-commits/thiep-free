# app.py
from flask import Flask, render_template, render_template_string, request, jsonify, send_file, session, redirect, url_for
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
import os
import io
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont
import base64
import json

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-here'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///cards.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# Database Models
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(120), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Card(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    title = db.Column(db.String(100), nullable=False)
    message = db.Column(db.Text, nullable=False)
    template = db.Column(db.String(50), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user = db.relationship('User', backref=db.backref('cards', lazy=True))

# Initialize database
with app.app_context():
    db.create_all()

# Templates configuration
TEMPLATES = {
    'birthday': {
        'background': '#FF6B6B',
        'text_color': '#FFFFFF',
        'font_size': 24
    },
    'congrats': {
        'background': '#4ECDC4',
        'text_color': '#FFFFFF',
        'font_size': 22
    },
    'funny': {
        'background': '#FFE66D',
        'text_color': '#2D3047',
        'font_size': 20
    },
    'love': {
        'background': '#FF9AA2',
        'text_color': '#FFFFFF',
        'font_size': 24
    },
    'holiday': {
        'background': '#A0CED9',
        'text_color': '#FFFFFF',
        'font_size': 22
    }
}

@app.route('/')
def index():
    if 'user_id' in session:
        user = User.query.get(session['user_id'])
        return render_template_string(INDEX_HTML, username=user.username)
    return render_template_string(INDEX_HTML)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = generate_password_hash(request.form['password'])
        
        if User.query.filter_by(username=username).first():
            return jsonify({'error': 'Username already exists'})
        
        user = User(username=username, email=email, password=password)
        db.session.add(user)
        db.session.commit()
        
        session['user_id'] = user.id
        return jsonify({'success': True})
    
    return render_template_string(REGISTER_HTML)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password, password):
            session['user_id'] = user.id
            return jsonify({'success': True})
        
        return jsonify({'error': 'Invalid credentials'})
    
    return render_template_string(LOGIN_HTML)

@app.route('/logout')
def logout():
    session.pop('user_id', None)
    return redirect(url_for('index'))

@app.route('/create-card', methods=['POST'])
def create_card():
    if 'user_id' not in session:
        return jsonify({'error': 'Please login first'})
    
    data = request.json
    title = data.get('title', 'Chúc mừng')
    message = data.get('message', '')
    template = data.get('template', 'birthday')
    
    # Create card image
    card_data = generate_card_image(title, message, template)
    
    # Save to database
    card = Card(
        user_id=session['user_id'],
        title=title,
        message=message,
        template=template
    )
    db.session.add(card)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'card_id': card.id,
        'image_data': card_data
    })

def generate_card_image(title, message, template_name):
    template = TEMPLATES.get(template_name, TEMPLATES['birthday'])
    
    # Create image
    img = Image.new('RGB', (400, 500), color=template['background'])
    draw = ImageDraw.Draw(img)
    
    # Load font (using default font for simplicity)
    try:
        title_font = ImageFont.truetype("arial.ttf", template['font_size'] + 10)
        message_font = ImageFont.truetype("arial.ttf", template['font_size'])
    except:
        title_font = ImageFont.load_default()
        message_font = ImageFont.load_default()
    
    # Draw title
    draw.text((200, 50), title, fill=template['text_color'], font=title_font, anchor='mm')
    
    # Draw message (wrapped text)
    lines = []
    words = message.split()
    line = []
    
    for word in words:
        test_line = ' '.join(line + [word])
        bbox = draw.textbbox((0, 0), test_line, font=message_font)
        width = bbox[2] - bbox[0]
        
        if width <= 350:
            line.append(word)
        else:
            lines.append(' '.join(line))
            line = [word]
    
    if line:
        lines.append(' '.join(line))
    
    y_position = 150
    for line in lines:
        draw.text((200, y_position), line, fill=template['text_color'], font=message_font, anchor='mm')
        y_position += 40
    
    # Convert to base64
    buffered = io.BytesIO()
    img.save(buffered, format="PNG")
    img_str = base64.b64encode(buffered.getvalue()).decode()
    
    return f"data:image/png;base64,{img_str}"

@app.route('/download-card/<int:card_id>')
def download_card(card_id):
    card = Card.query.get_or_404(card_id)
    img_data = generate_card_image(card.title, card.message, card.template)
    
    # Remove data URL prefix
    img_data = img_data.split(',')[1]
    img_bytes = base64.b64decode(img_data)
    
    return send_file(
        io.BytesIO(img_bytes),
        mimetype='image/png',
        as_attachment=True,
        download_name=f'card_{card_id}.png'
    )

@app.route('/my-cards')
def my_cards():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    user_cards = Card.query.filter_by(user_id=session['user_id']).order_by(Card.created_at.desc()).all()
    return render_template_string(MY_CARDS_HTML, cards=user_cards)

# HTML Templates
INDEX_HTML = '''
<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Thiệp Chúc Mừng</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/css/bootstrap.min.css" rel="stylesheet">
    <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css" rel="stylesheet">
    <style>
        .card-preview {
            border: 2px solid #ddd;
            border-radius: 10px;
            padding: 20px;
            margin: 10px;
            cursor: pointer;
            transition: all 0.3s;
            min-height: 80px;
            display: flex;
            align-items: center;
            justify-content: center;
            color: white;
            font-weight: bold;
        }
        .card-preview:hover {
            transform: scale(1.05);
            border-color: #007bff;
        }
        .template-active {
            border-color: #007bff;
            background-color: #f8f9fa;
        }
        #cardResult {
            max-width: 400px;
            margin: 20px auto;
        }
        .navbar-brand {
            font-weight: bold;
        }
    </style>
</head>
<body>
    <nav class="navbar navbar-expand-lg navbar-dark bg-primary">
        <div class="container">
            <a class="navbar-brand" href="/">
                <i class="fas fa-gift"></i> Thiệp Chúc Mừng
            </a>
            <div class="navbar-nav ms-auto">
                {% if username %}
                    <span class="navbar-text me-3">Xin chào, {{ username }}</span>
                    <a class="nav-link" href="/my-cards">Thiệp của tôi</a>
                    <a class="nav-link" href="/logout">Đăng xuất</a>
                {% else %}
                    <a class="nav-link" href="/login">Đăng nhập</a>
                    <a class="nav-link" href="/register">Đăng ký</a>
                {% endif %}
            </div>
        </div>
    </nav>

    <div class="container mt-5">
        <div class="row">
            <div class="col-md-6">
                <h2>Tạo Thiệp Chúc Mừng</h2>
                <form id="cardForm">
                    <div class="mb-3">
                        <label class="form-label">Tiêu đề:</label>
                        <input type="text" class="form-control" id="title" value="Chúc mừng" required>
                    </div>
                    
                    <div class="mb-3">
                        <label class="form-label">Nội dung:</label>
                        <textarea class="form-control" id="message" rows="4" placeholder="Nhập lời chúc của bạn..." required></textarea>
                    </div>

                    <div class="mb-3">
                        <label class="form-label">Chọn mẫu:</label>
                        <div class="row" id="templateSelection">
                            <div class="col-4">
                                <div class="card-preview template-active" data-template="birthday" style="background-color: #FF6B6B;">
                                    <small>Sinh nhật</small>
                                </div>
                            </div>
                            <div class="col-4">
                                <div class="card-preview" data-template="congrats" style="background-color: #4ECDC4;">
                                    <small>Chúc mừng</small>
                                </div>
                            </div>
                            <div class="col-4">
                                <div class="card-preview" data-template="funny" style="background-color: #FFE66D;">
                                    <small>Vui nhộn</small>
                                </div>
                            </div>
                            <div class="col-4">
                                <div class="card-preview" data-template="love" style="background-color: #FF9AA2;">
                                    <small>Tình yêu</small>
                                </div>
                            </div>
                            <div class="col-4">
                                <div class="card-preview" data-template="holiday" style="background-color: #A0CED9;">
                                    <small>Ngày lễ</small>
                                </div>
                            </div>
                        </div>
                    </div>

                    <button type="submit" class="btn btn-primary">
                        <i class="fas fa-magic"></i> Tạo Thiệp
                    </button>
                </form>
            </div>

            <div class="col-md-6">
                <h2>Xem trước</h2>
                <div id="cardResult" class="text-center">
                    <p class="text-muted">Thiệp của bạn sẽ xuất hiện ở đây</p>
                </div>
                <div id="cardActions" class="text-center" style="display: none;">
                    <button id="downloadBtn" class="btn btn-success">
                        <i class="fas fa-download"></i> Tải về
                    </button>
                    <button id="shareBtn" class="btn btn-info">
                        <i class="fas fa-share"></i> Chia sẻ
                    </button>
                </div>
            </div>
        </div>
    </div>

    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/js/bootstrap.bundle.min.js"></script>
    <script>
        let currentCardId = null;
        let selectedTemplate = 'birthday';

        // Template selection
        document.querySelectorAll('.card-preview').forEach(preview => {
            preview.addEventListener('click', function() {
                document.querySelectorAll('.card-preview').forEach(p => p.classList.remove('template-active'));
                this.classList.add('template-active');
                selectedTemplate = this.dataset.template;
            });
        });

        // Form submission
        document.getElementById('cardForm').addEventListener('submit', async function(e) {
            e.preventDefault();
            
            const title = document.getElementById('title').value;
            const message = document.getElementById('message').value;

            const response = await fetch('/create-card', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    title: title,
                    message: message,
                    template: selectedTemplate
                })
            });

            const result = await response.json();
            
            if (result.success) {
                document.getElementById('cardResult').innerHTML = 
                    `<img src="${result.image_data}" class="img-fluid" alt="Generated Card">`;
                document.getElementById('cardActions').style.display = 'block';
                currentCardId = result.card_id;
            } else {
                alert('Lỗi: ' + result.error);
            }
        });

        // Download card
        document.getElementById('downloadBtn').addEventListener('click', function() {
            if (currentCardId) {
                window.open(`/download-card/${currentCardId}`, '_blank');
            }
        });

        // Share card
        document.getElementById('shareBtn').addEventListener('click', function() {
            if (currentCardId) {
                if (navigator.share) {
                    navigator.share({
                        title: 'Thiệp chúc mừng',
                        text: 'Xem thiệp chúc mừng của tôi!',
                        url: window.location.href
                    });
                } else {
                    alert('Chức năng chia sẻ không khả dụng trên trình duyệt này');
                }
            }
        });
    </script>
</body>
</html>
'''

REGISTER_HTML = '''
<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Đăng ký - Thiệp Chúc Mừng</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/css/bootstrap.min.css" rel="stylesheet">
</head>
<body>
    <div class="container mt-5">
        <div class="row justify-content-center">
            <div class="col-md-6">
                <div class="card">
                    <div class="card-body">
                        <h3 class="card-title text-center">Đăng ký tài khoản</h3>
                        <form id="registerForm">
                            <div class="mb-3">
                                <label class="form-label">Tên đăng nhập:</label>
                                <input type="text" class="form-control" name="username" required>
                            </div>
                            <div class="mb-3">
                                <label class="form-label">Email:</label>
                                <input type="email" class="form-control" name="email" required>
                            </div>
                            <div class="mb-3">
                                <label class="form-label">Mật khẩu:</label>
                                <input type="password" class="form-control" name="password" required>
                            </div>
                            <button type="submit" class="btn btn-primary w-100">Đăng ký</button>
                        </form>
                        <div class="text-center mt-3">
                            <a href="/login">Đã có tài khoản? Đăng nhập</a>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    </div>

    <script>
        document.getElementById('registerForm').addEventListener('submit', async function(e) {
            e.preventDefault();
            
            const formData = new FormData(this);
            const response = await fetch('/register', {
                method: 'POST',
                body: formData
            });

            const result = await response.json();
            
            if (result.success) {
                window.location.href = '/';
            } else {
                alert('Lỗi: ' + result.error);
            }
        });
    </script>
</body>
</html>
'''

LOGIN_HTML = '''
<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Đăng nhập - Thiệp Chúc Mừng</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/css/bootstrap.min.css" rel="stylesheet">
</head>
<body>
    <div class="container mt-5">
        <div class="row justify-content-center">
            <div class="col-md-6">
                <div class="card">
                    <div class="card-body">
                        <h3 class="card-title text-center">Đăng nhập</h3>
                        <form id="loginForm">
                            <div class="mb-3">
                                <label class="form-label">Tên đăng nhập:</label>
                                <input type="text" class="form-control" name="username" required>
                            </div>
                            <div class="mb-3">
                                <label class="form-label">Mật khẩu:</label>
                                <input type="password" class="form-control" name="password" required>
                            </div>
                            <button type="submit" class="btn btn-primary w-100">Đăng nhập</button>
                        </form>
                        <div class="text-center mt-3">
                            <a href="/register">Chưa có tài khoản? Đăng ký</a>
                        </div>
                    </div>
                </div>
            </div>
    </div>

    <script>
        document.getElementById('loginForm').addEventListener('submit', async function(e) {
            e.preventDefault();
            
            const formData = new FormData(this);
            const response = await fetch('/login', {
                method: 'POST',
                body: formData
            });

            const result = await response.json();
            
            if (result.success) {
                window.location.href = '/';
            } else {
                alert('Lỗi: ' + result.error);
            }
        });
    </script>
</body>
</html>
'''

MY_CARDS_HTML = '''
<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Thiệp của tôi</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/css/bootstrap.min.css" rel="stylesheet">
    <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css" rel="stylesheet">
</head>
<body>
    <nav class="navbar navbar-expand-lg navbar-dark bg-primary">
        <div class="container">
            <a class="navbar-brand" href="/">
                <i class="fas fa-gift"></i> Thiệp Chúc Mừng
            </a>
            <div class="navbar-nav ms-auto">
                <a class="nav-link" href="/">Trang chủ</a>
                <a class="nav-link" href="/logout">Đăng xuất</a>
            </div>
        </div>
    </nav>

    <div class="container mt-5">
        <h2>Thiệp của tôi</h2>
        {% if cards %}
        <div class="row">
            {% for card in cards %}
            <div class="col-md-4 mb-4">
                <div class="card">
                    <div class="card-body">
                        <h5 class="card-title">{{ card.title }}</h5>
                        <p class="card-text">{{ card.message }}</p>
                        <small class="text-muted">{{ card.created_at.strftime('%d/%m/%Y %H:%M') }}</small>
                        <br>
                        <a href="/download-card/{{ card.id }}" class="btn btn-sm btn-primary mt-2">
                            <i class="fas fa-download"></i> Tải về
                        </a>
                    </div>
                </div>
            </div>
            {% endfor %}
        </div>
        {% else %}
        <div class="alert alert-info">
            Bạn chưa tạo thiệp nào. <a href="/">Tạo thiệp ngay!</a>
        </div>
        {% endif %}
    </div>
</body>
</html>
'''

if __name__ == '__main__':
    app.run(debug=True)