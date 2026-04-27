#!/usr/bin/env python3
"""
Youth Driving Risk Interceptor v2.0
Professional Flask + SocketIO Real-Time Safety System

Features:
- Dual login system (Child + Parent)
- Real-time WebSocket sync
- Professional UI with animations
- 3D bike scene with effects
- Live map tracking
- Safety score analytics
- Alert history

Run: python app.py
"""

from flask import Flask, render_template, request, jsonify
from flask_socketio import SocketIO, emit, join_room
import eventlet
import json
import time
from datetime import datetime

# Initialize Flask app
app = Flask(__name__)
app.config['SECRET_KEY'] = 'youth-driving-risk-interceptor-v2-2026'
app.config['TEMPLATES_AUTO_RELOAD'] = True

# Initialize SocketIO
socketio = SocketIO(
    app,
    cors_allowed_origins="*",
    async_mode='eventlet',
    ping_timeout=60,
    ping_interval=25,
    logger=False,
    engineio_logger=False
)

# ===================== STATE MANAGEMENT =====================

class DrivingState:
    def __init__(self):
        self.reset()

    def reset(self):
        self.score = 100
        self.speed_count = 0
        self.brake_count = 0
        self.route_count = 0
        self.current_speed = 0
        self.is_wrong_route = False
        self.is_high_speed = False
        self.is_braking = False
        self.alerts = []
        self.is_driving = False
        self.child_name = "Driver"
        self.parent_name = "Parent"
        self.last_update = datetime.now().strftime('%H:%M:%S')
        self.trip_started = None
        self.total_distance = 0.0

    def calculate_score(self):
        return max(0, 100 - (2 * self.speed_count + 3 * self.brake_count + 2 * self.route_count))

    def add_alert(self, alert_type, title, message, score_impact):
        alert = {
            'type': alert_type,
            'title': title,
            'message': message,
            'time': datetime.now().strftime('%H:%M:%S'),
            'score_impact': score_impact,
            'id': int(time.time() * 1000)
        }
        self.alerts.insert(0, alert)
        self.alerts = self.alerts[:20]
        return alert

    def to_dict(self):
        return {
            'score': self.score,
            'speed_count': self.speed_count,
            'brake_count': self.brake_count,
            'route_count': self.route_count,
            'current_speed': self.current_speed,
            'is_wrong_route': self.is_wrong_route,
            'is_high_speed': self.is_high_speed,
            'is_braking': self.is_braking,
            'alerts': self.alerts,
            'is_driving': self.is_driving,
            'child_name': self.child_name,
            'parent_name': self.parent_name,
            'last_update': self.last_update,
            'total_distance': self.total_distance
        }

driving_state = DrivingState()

clients = {'child': None, 'parent': None}

DEMO_USERS = {
    'child': {'phone': '9876543210', 'password': 'driver123', 'name': 'Alex'},
    'parent': {'phone': '9876543211', 'password': 'guardian123', 'name': 'Mom'}
}

# ===================== ROUTES =====================

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/login/<user_type>')
def login_page(user_type):
    if user_type not in ['child', 'parent']:
        return render_template('index.html')
    return render_template('login.html', user_type=user_type)

@app.route('/child')
def child_dashboard():
    return render_template('child.html')

@app.route('/parent')
def parent_dashboard():
    return render_template('parent.html')

@app.route('/api/status')
def api_status():
    return jsonify(driving_state.to_dict())

# ===================== SOCKET.IO EVENTS =====================

@socketio.on('connect')
def handle_connect():
    emit('state_update', driving_state.to_dict())

@socketio.on('disconnect')
def handle_disconnect():
    if clients['child'] == request.sid:
        clients['child'] = None
        driving_state.is_driving = False
        broadcast_state()
    if clients['parent'] == request.sid:
        clients['parent'] = None

@socketio.on('authenticate')
def handle_authenticate(data):
    user_type = data.get('type')
    phone = data.get('phone', '')
    password = data.get('password', '')

    if user_type in DEMO_USERS:
        user = DEMO_USERS[user_type]
        if phone == user['phone'] and password == user['password']:
            clients[user_type] = request.sid
            join_room(user_type)

            if user_type == 'child':
                driving_state.child_name = user['name']
                driving_state.is_driving = True
                driving_state.trip_started = datetime.now().strftime('%H:%M:%S')
            else:
                driving_state.parent_name = user['name']

            other = 'parent' if user_type == 'child' else 'child'
            if clients[other]:
                emit('partner_connected', {
                    'type': other,
                    'name': DEMO_USERS[other]['name']
                }, room=request.sid)
                emit('partner_connected', {
                    'type': user_type,
                    'name': user['name']
                }, room=clients[other])

            emit('auth_success', {
                'type': user_type,
                'name': user['name'],
                'state': driving_state.to_dict()
            })
            broadcast_state()
            return

    emit('auth_failed', {'message': 'Invalid phone or password'})

@socketio.on('trigger_event')
def handle_trigger_event(data):
    event_type = data.get('type')

    if event_type == 'harsh_brake':
        driving_state.brake_count += 1
        driving_state.current_speed = 0
        driving_state.is_high_speed = False
        driving_state.is_braking = True
        alert = driving_state.add_alert(
            'brake', 'Harsh Braking Detected!',
            f"Emergency brake: {data.get('force', '-6.0G')} force detected", -9
        )
    elif event_type == 'high_speed':
        driving_state.speed_count += 1
        driving_state.current_speed = data.get('speed', 95)
        driving_state.is_high_speed = True
        driving_state.is_braking = False
        alert = driving_state.add_alert(
            'speed', 'Speed Violation!',
            f"Driving at {data.get('speed', 95)} km/h in {data.get('limit', 60)} km/h zone", -6
        )
    elif event_type == 'wrong_route':
        driving_state.route_count += 1
        driving_state.is_wrong_route = True
        alert = driving_state.add_alert(
            'route', 'Wrong Route!',
            'Child deviated from safe path. Immediate attention required.', -4
        )
    elif event_type == 'reset':
        driving_state.reset()
        driving_state.is_driving = True
        broadcast_state()
        emit('reset_confirmed', {})
        return
    elif event_type == 'clear_wrong_route':
        driving_state.is_wrong_route = False
    elif event_type == 'clear_high_speed':
        driving_state.is_high_speed = False
        driving_state.current_speed = data.get('speed', 45)
        driving_state.is_braking = False
    elif event_type == 'clear_brake':
        driving_state.is_braking = False
    else:
        return

    driving_state.score = driving_state.calculate_score()
    driving_state.last_update = datetime.now().strftime('%H:%M:%S')
    driving_state.total_distance += data.get('distance', 0.1)

    broadcast_state()

    if clients['parent'] and event_type not in ['reset', 'clear_wrong_route', 'clear_high_speed', 'clear_brake']:
        emit('parent_notification', alert, room=clients['parent'])

def broadcast_state():
    socketio.emit('state_update', driving_state.to_dict())

@socketio.on('request_state')
def handle_request_state():
    emit('state_update', driving_state.to_dict())

@socketio.on('ping_test')
def handle_ping(data):
    emit('pong_test', {
        'timestamp': data.get('timestamp'),
        'server_time': time.time()
    })

# ===================== MAIN =====================

if __name__ == '__main__':
    print("=" * 65)
    print("  YOUTH DRIVING RISK INTERCEPTOR v2.0")
    print("     Real-Time Family Safety System")
    print("=" * 65)
    print()
    print("  Child Login:  http://YOUR_IP:5000/login/child")
    print("     Phone: 9876543210  |  Password: driver123")
    print()
    print("  Parent Login: http://YOUR_IP:5000/login/parent")
    print("     Phone: 9876543211  |  Password: guardian123")
    print()
    print("  Find your IP:  ipconfig (Windows)")
    print("=" * 65)
    print()

    socketio.run(app, host='0.0.0.0', port=5000, debug=True, use_reloader=False)
