import os
import sqlite3
import cv2
from flask import Flask, render_template, request, redirect, session, url_for, Response, jsonify
import pyttsx3
from cvzone.HandTrackingModule import HandDetector

app = Flask(__name__)
app.secret_key = "super_secret_key"

# Initialize CVZone Hand Detector (Tracks 1 hand maximum)
try:
    detector = HandDetector(staticMode=False, maxHands=1, detectionCon=0.7, minTrackCon=0.5)
    USING_TRACKER = True
    print("[SUCCESS] CVZone Hand Tracking Active.")
except Exception as e:
    USING_TRACKER = False
    print(f"[ERROR] Tracker failure: {e}")

# Database Helper
def get_db():
    conn = sqlite3.connect('database.db')
    conn.row_factory = sqlite3.Row
    return conn

# Initialize Database
def init_db():
    if not os.path.exists('database.db'):
        with app.app_context():
            db = get_db()
            with open('schema.sql', mode='r') as f:
                db.cursor().executescript(f.read())
            db.commit()

# Geometric heuristic rules for Indian Sign Language mapping
def recognize_isl_gesture(fingers):
    # fingers output structure is a list: [Thumb, Index, Middle, Ring, Pinky]
    # 1 = Finger is up/extended, 0 = Finger is down/folded
    if fingers == [0, 1, 0, 0, 0]:
        return "ONE (ASK FOR HELP)"
    elif fingers == [0, 1, 1, 0, 0]:
        return "VICTORY (PEACE)"
    elif fingers == [1, 1, 1, 1, 1]:
        return "HELLO / NAMASTE"
    elif fingers == [0, 0, 0, 0, 0]:
        return "READY TO SIGN"
    elif fingers == [1, 0, 0, 0, 1]:
        return "I LOVE YOU SIGN"
    else:
        return "ANALYZING SIGN..."

# Realtime Video Stream Generator
def gen_frames():
    camera = cv2.VideoCapture(0)
    while True:
        success, frame = camera.read()
        if not success:
            break
        else:
            frame = cv2.flip(frame, 1)
            detected_sign = "No hand detected"
            
            if USING_TRACKER:
                # Find hands inside the current webcam frame
                hands, frame = detector.findHands(frame, draw=True, flipType=False)
                
                if hands:
                    hand1 = hands[0]
                    # Check which fingers are up
                    fingers = detector.fingersUp(hand1)
                    detected_sign = recognize_isl_gesture(fingers)
            
            # Display translation text right over the camera capture box
            cv2.rectangle(frame, (5, 10), (450, 60), (0, 0, 0), -1)
            cv2.putText(frame, f"ISL: {detected_sign}", (15, 45), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
            
            ret, buffer = cv2.imencode('.jpg', frame)
            frame = buffer.tobytes()
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')

@app.route('/')
def index():
    if 'username' not in session:
        return redirect(url_for('login'))
    
    db = get_db()
    history = db.execute('SELECT * FROM translation_history WHERE username = ? ORDER BY timestamp DESC', (session['username'],)).fetchall()
    return render_template('index.html', username=session['username'], history=history)

@app.route('/video_feed')
def video_feed():
    return Response(gen_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/speak', methods=['POST'])
def speak():
    text = request.json.get('text', '')
    if text:
        db = get_db()
        db.execute('INSERT INTO translation_history (username, detected_text) VALUES (?, ?)', (session['username'], text))
        db.commit()
        
        # Audio Speech Pipeline Engine Execution
        engine = pyttsx3.init()
        engine.say(text)
        engine.runAndWait()
        return jsonify({"status": "success", "text": text})
    return jsonify({"status": "failed"})

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        db = get_db()
        
        user = db.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
        if user is None:
            db.execute('INSERT INTO users (username, password) VALUES (?, ?)', (username, password))
            db.commit()
            session['username'] = username
            return redirect(url_for('index'))
        elif user['password'] == password:
            session['username'] = username
            return redirect(url_for('index'))
            
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.pop('username', None)
    return redirect(url_for('login'))

if __name__ == '__main__':
    init_db()
    app.run(debug=True)