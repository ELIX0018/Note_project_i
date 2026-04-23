from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_jwt_extended import JWTManager, create_access_token, jwt_required, get_jwt_identity
from flask_cors import CORS
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash, check_password_hash
import os
import uuid

app = Flask(__name__)
CORS(app)

app.config['SECRET_KEY'] = 'your-secret-key-change-in-production'
app.config['JWT_SECRET_KEY'] = 'jwt-secret-key-change-in-production'
app.config['JWT_ACCESS_TOKEN_EXPIRES'] = timedelta(days=1)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///memo.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
jwt = JWTManager(app)

class User(db.Model):
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4())[:8])
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def to_dict(self):
        return {
            'id': self.id,
            'username': self.username,
            'created_at': self.created_at.isoformat()
        }

class Memo(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(36), db.ForeignKey('user.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    event_type = db.Column(db.String(50), default='普通')
    start_time = db.Column(db.DateTime, nullable=False)
    end_time = db.Column(db.DateTime, nullable=False)
    urgency = db.Column(db.String(20), default='普通')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    assigned_by = db.Column(db.String(36), db.ForeignKey('user.id'), nullable=True)
    is_assigned = db.Column(db.Boolean, default=False)
    
    user = db.relationship('User', foreign_keys=[user_id], backref='memos')
    assigner = db.relationship('User', foreign_keys=[assigned_by], backref='assigned_memos')
    
    def to_dict(self):
        assigner_name = None
        if self.assigned_by:
            assigner = User.query.get(self.assigned_by)
            if assigner:
                assigner_name = assigner.username
        
        return {
            'id': self.id,
            'user_id': self.user_id,
            'title': self.title,
            'description': self.description,
            'event_type': self.event_type,
            'start_time': self.start_time.isoformat(),
            'end_time': self.end_time.isoformat(),
            'urgency': self.urgency,
            'created_at': self.created_at.isoformat(),
            'assigned_by': self.assigned_by,
            'assigner_name': assigner_name,
            'is_assigned': self.is_assigned
        }

with app.app_context():
    db.create_all()

@app.route('/api/register', methods=['POST'])
def register():
    data = request.get_json()
    
    if not data or not data.get('username') or not data.get('password'):
        return jsonify({'message': '请提供用户名和密码'}), 400
    
    if User.query.filter_by(username=data['username']).first():
        return jsonify({'message': '用户名已存在'}), 400
    
    user = User(username=data['username'])
    user.set_password(data['password'])
    db.session.add(user)
    db.session.commit()
    
    return jsonify({
        'message': '注册成功',
        'user': user.to_dict()
    }), 201

@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json()
    
    if not data or not data.get('username') or not data.get('password'):
        return jsonify({'message': '请提供用户名和密码'}), 400
    
    user = User.query.filter_by(username=data['username']).first()
    
    if not user or not user.check_password(data['password']):
        return jsonify({'message': '用户名或密码错误'}), 401
    
    access_token = create_access_token(identity=user.id)
    
    return jsonify({
        'message': '登录成功',
        'access_token': access_token,
        'user': user.to_dict()
    }), 200

@app.route('/api/users/search', methods=['GET'])
@jwt_required()
def search_users():
    query = request.args.get('q', '')
    
    if not query:
        return jsonify([]), 200
    
    current_user_id = get_jwt_identity()
    
    users = User.query.filter(
        (User.id.ilike(f'%{query}%')) | 
        (User.username.ilike(f'%{query}%'))
    ).filter(User.id != current_user_id).limit(10).all()
    
    return jsonify([user.to_dict() for user in users]), 200

@app.route('/api/memos', methods=['GET'])
@jwt_required()
def get_memos():
    current_user_id = get_jwt_identity()
    
    memos = Memo.query.filter_by(user_id=current_user_id).all()
    
    def sort_key(memo):
        now = datetime.utcnow()
        time_diff = abs((memo.start_time - now).total_seconds())
        
        urgency_order = {
            '紧急': 0,
            '高': 1,
            '普通': 2,
            '低': 3
        }
        
        return (
            time_diff < 3600,
            -urgency_order.get(memo.urgency, 2),
            memo.created_at
        )
    
    sorted_memos = sorted(memos, key=sort_key, reverse=True)
    
    return jsonify([memo.to_dict() for memo in sorted_memos]), 200

@app.route('/api/memos', methods=['POST'])
@jwt_required()
def create_memo():
    current_user_id = get_jwt_identity()
    data = request.get_json()
    
    required_fields = ['title', 'start_time', 'end_time']
    for field in required_fields:
        if not data.get(field):
            return jsonify({'message': f'缺少必要字段: {field}'}), 400
    
    try:
        start_time = datetime.fromisoformat(data['start_time'].replace('Z', '+00:00'))
        end_time = datetime.fromisoformat(data['end_time'].replace('Z', '+00:00'))
    except ValueError:
        return jsonify({'message': '时间格式错误'}), 400
    
    memo = Memo(
        user_id=current_user_id,
        title=data['title'],
        description=data.get('description', ''),
        event_type=data.get('event_type', '普通'),
        start_time=start_time,
        end_time=end_time,
        urgency=data.get('urgency', '普通')
    )
    
    db.session.add(memo)
    db.session.commit()
    
    return jsonify({
        'message': '备忘录创建成功',
        'memo': memo.to_dict()
    }), 201

@app.route('/api/memos/<int:memo_id>', methods=['PUT'])
@jwt_required()
def update_memo(memo_id):
    current_user_id = get_jwt_identity()
    data = request.get_json()
    
    memo = Memo.query.filter_by(id=memo_id, user_id=current_user_id).first()
    
    if not memo:
        return jsonify({'message': '备忘录不存在'}), 404
    
    if data.get('title'):
        memo.title = data['title']
    if 'description' in data:
        memo.description = data['description']
    if data.get('event_type'):
        memo.event_type = data['event_type']
    if data.get('urgency'):
        memo.urgency = data['urgency']
    if data.get('start_time'):
        try:
            memo.start_time = datetime.fromisoformat(data['start_time'].replace('Z', '+00:00'))
        except ValueError:
            return jsonify({'message': '时间格式错误'}), 400
    if data.get('end_time'):
        try:
            memo.end_time = datetime.fromisoformat(data['end_time'].replace('Z', '+00:00'))
        except ValueError:
            return jsonify({'message': '时间格式错误'}), 400
    
    db.session.commit()
    
    return jsonify({
        'message': '备忘录更新成功',
        'memo': memo.to_dict()
    }), 200

@app.route('/api/memos/<int:memo_id>', methods=['DELETE'])
@jwt_required()
def delete_memo(memo_id):
    current_user_id = get_jwt_identity()
    
    memo = Memo.query.filter_by(id=memo_id, user_id=current_user_id).first()
    
    if not memo:
        return jsonify({'message': '备忘录不存在'}), 404
    
    db.session.delete(memo)
    db.session.commit()
    
    return jsonify({'message': '备忘录删除成功'}), 200

@app.route('/api/memos/user/<user_id>', methods=['GET'])
@jwt_required()
def get_user_memos(user_id):
    current_user_id = get_jwt_identity()
    
    target_user = User.query.filter_by(id=user_id).first()
    if not target_user:
        return jsonify({'message': '用户不存在'}), 404
    
    memos = Memo.query.filter_by(user_id=user_id).all()
    
    def sort_key(memo):
        now = datetime.utcnow()
        time_diff = abs((memo.start_time - now).total_seconds())
        
        urgency_order = {
            '紧急': 0,
            '高': 1,
            '普通': 2,
            '低': 3
        }
        
        return (
            time_diff < 3600,
            -urgency_order.get(memo.urgency, 2),
            memo.created_at
        )
    
    sorted_memos = sorted(memos, key=sort_key, reverse=True)
    
    return jsonify({
        'user': target_user.to_dict(),
        'memos': [memo.to_dict() for memo in sorted_memos]
    }), 200

@app.route('/api/memos/assign', methods=['POST'])
@jwt_required()
def assign_memo():
    current_user_id = get_jwt_identity()
    data = request.get_json()
    
    target_identifier = data.get('target_user')
    if not target_identifier:
        return jsonify({'message': '请提供目标用户ID或用户名'}), 400
    
    target_user = User.query.filter(
        (User.id == target_identifier) | 
        (User.username == target_identifier)
    ).first()
    
    if not target_user:
        return jsonify({'message': '目标用户不存在'}), 404
    
    if target_user.id == current_user_id:
        return jsonify({'message': '不能分派给自己'}), 400
    
    required_fields = ['title', 'start_time', 'end_time']
    for field in required_fields:
        if not data.get(field):
            return jsonify({'message': f'缺少必要字段: {field}'}), 400
    
    try:
        start_time = datetime.fromisoformat(data['start_time'].replace('Z', '+00:00'))
        end_time = datetime.fromisoformat(data['end_time'].replace('Z', '+00:00'))
    except ValueError:
        return jsonify({'message': '时间格式错误'}), 400
    
    memo = Memo(
        user_id=target_user.id,
        title=data['title'],
        description=data.get('description', ''),
        event_type=data.get('event_type', '普通'),
        start_time=start_time,
        end_time=end_time,
        urgency=data.get('urgency', '普通'),
        assigned_by=current_user_id,
        is_assigned=True
    )
    
    db.session.add(memo)
    db.session.commit()
    
    return jsonify({
        'message': f'备忘录已分派给用户 {target_user.username}',
        'memo': memo.to_dict()
    }), 201

if __name__ == '__main__':
    app.run(debug=True, port=5000)
