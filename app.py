from flask import Flask, render_template, request, jsonify
from flask_socketio import SocketIO, emit
import threading
import time
import traceback
from datetime import datetime
import queue

from system import HealthcareMultiAgentSystem
from communications import agent_message_queue, emit_agent_message

app = Flask(__name__)
app.config['SECRET_KEY'] = 'healthcare-multiagent-secret-key'
socketio = SocketIO(app, cors_allowed_origins="*")

# --- Global Variables ---
healthcare_system = None
active_sessions = {}
message_broadcast_thread = None
thread_lock = threading.Lock()

# --- System Initialization and Communication ---
def initialize_healthcare_system():
    """Initialize the healthcare system with error handling"""
    global healthcare_system
    if healthcare_system is None:
        try:
            emit_agent_message("System", "Initializing Healthcare Multi-Agent System", "info")
            healthcare_system = HealthcareMultiAgentSystem()
            emit_agent_message("System", "Healthcare system ready", "success")
        except Exception as e:
            error_msg = f"Failed to initialize healthcare system: {str(e)}"
            emit_agent_message("System", error_msg, "error")
            print(f"Initialization error: {traceback.format_exc()}")
            raise

def message_broadcaster():
    """Background thread to broadcast agent messages to connected clients"""
    while True:
        try:
            if not agent_message_queue.empty():
                message = agent_message_queue.get()
                socketio.emit('agent_message', message)
                agent_message_queue.task_done()
        except Exception as e:
            print(f"Error in message broadcaster: {e}")
        time.sleep(0.1)

# --- Flask Routes ---
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/results')
def results():
    return render_template('results.html')

@app.route('/assessment')
def assessment():
    return render_template('assessment.html')

@app.route('/triage')
def triage():
    return render_template('triage.html')

# --- API Endpoints ---
@app.route('/api/health', methods=['GET'])
def health_check():
    """API endpoint for health check"""
    return jsonify({
        'status': 'ok',
        'timestamp': datetime.now().isoformat(),
        'system_initialized': healthcare_system is not None
    })

@app.route('/api/sessions', methods=['GET'])
def get_sessions():
    """API to get details of all completed sessions"""
    try:
        sessions_data = []
        for session_id, session_info in active_sessions.items():
            session_data = {
                'id': session_id,
                'start_time': session_info['start_time'].isoformat(),
                'status': session_info['status'],
                'result': session_info.get('result', None)
            }
            if 'end_time' in session_info:
                session_data['end_time'] = session_info['end_time'].isoformat()
                session_data['duration'] = (session_info['end_time'] - session_info['start_time']).total_seconds()
            
            sessions_data.append(session_data)
        
        sessions_data.sort(key=lambda x: x['start_time'], reverse=True)
        return jsonify({'sessions': sessions_data})
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# --- SocketIO Event Handlers ---
@socketio.on('connect')
def handle_connect():
    print(f"Client connected: {request.sid}")
    emit('status', {'message': 'Connected to healthcare system backend'})

@socketio.on('disconnect')
def handle_disconnect():
    print(f"Client disconnected: {request.sid}")

@socketio.on('start_assessment')
def handle_start_assessment(data):
    session_id = request.sid
    patient_complaint = data.get('complaint', 'No complaint provided.')
    patient_id = data.get('patient_id')

    if not healthcare_system:
        emit('assessment_error', {'error': 'System is not initialized. Please check server logs.'})
        return

    active_sessions[session_id] = {
        'status': 'in_progress',
        'start_time': datetime.now()
    }

    def run_assessment():
        try:
            result = healthcare_system.process_patient_assessment(patient_complaint, patient_id)
            active_sessions[session_id]['status'] = 'completed'
            active_sessions[session_id]['end_time'] = datetime.now()
            active_sessions[session_id]['result'] = result
            socketio.emit('assessment_complete', result, to=session_id)
        except Exception as e:
            error_msg = f"An error occurred during assessment: {str(e)}"
            active_sessions[session_id]['status'] = 'failed'
            active_sessions[session_id]['end_time'] = datetime.now()
            active_sessions[session_id]['error'] = error_msg
            socketio.emit('assessment_error', {'error': error_msg}, to=session_id)
            print(traceback.format_exc())

    threading.Thread(target=run_assessment).start()

@socketio.on('start_triage')
def handle_start_triage(data):
    session_id = request.sid
    symptoms = data.get('symptoms', 'No symptoms provided.')

    if not healthcare_system:
        emit('triage_error', {'error': 'System is not initialized. Please check server logs.'})
        return
        
    def run_triage():
        try:
            result = healthcare_system.quick_triage_assessment(symptoms)
            socketio.emit('triage_result', result, to=session_id)
        except Exception as e:
            error_msg = f"An error occurred during triage: {str(e)}"
            socketio.emit('triage_error', {'error': error_msg}, to=session_id)
            print(traceback.format_exc())

    threading.Thread(target=run_triage).start()

# --- Global Error Handler ---
@app.errorhandler(Exception)
def handle_exception(e):
    if app.debug:
        print(f"Unhandled exception: {traceback.format_exc()}")
    
    return jsonify({
        'error': 'Internal server error',
        'message': str(e) if app.debug else 'An error occurred'
    }), 500

# --- Main Entry Point ---
if __name__ == '__main__':
    print("🏥 Starting Healthcare Multi-Agent System Frontend")
    
    with thread_lock:
        if message_broadcast_thread is None:
            message_broadcast_thread = threading.Thread(target=message_broadcaster, daemon=True)
            message_broadcast_thread.start()

    try:
        initialize_healthcare_system()
    except Exception as e:
        print(f"⚠️  Healthcare system initialization failed: {e}")
        print("⚠️  The application will run, but agent functions will fail.")
    
    print("-" * 60)
    print(f"🚀 Server running on http://localhost:5000")
    print("-" * 60)
    socketio.run(app, debug=True, host='0.0.0.0', port=5000)