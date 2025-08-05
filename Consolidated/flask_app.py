# app.py - Flask Application with Real-time Agent Communication (Fixed)
from flask import Flask, render_template, request, jsonify
from flask_socketio import SocketIO, emit
import threading
import time
import traceback
from datetime import datetime
from healthcare_system_events import (
    HealthcareMultiAgentSystem, 
    agent_message_queue,
    emit_agent_message
)

app = Flask(__name__)
app.config['SECRET_KEY'] = 'healthcare-multiagent-secret-key'
socketio = SocketIO(app, cors_allowed_origins="*")

# Global variables
healthcare_system = None
active_sessions = {}
message_broadcast_thread = None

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
                message = agent_message_queue.get(timeout=1)
                # Add timestamp if not present
                if 'timestamp' not in message:
                    message['timestamp'] = datetime.now().isoformat()
                
                socketio.emit('agent_message', message)
                print(f"[{message.get('timestamp', 'Unknown')}] {message['agent_name']} - {message['message'][:100]}...")
        except Exception as e:
            # Don't spam errors for empty queue
            if "Empty" not in str(e):
                print(f"Message broadcaster error: {e}")
        time.sleep(0.1)

@app.route('/')
def index():
    """Main dashboard page"""
    return render_template('index.html')

@app.route('/results')
def results_page():
    """Assessment results page"""
    return render_template('results.html')

@app.route('/assessment')
def assessment_page():
    """Patient assessment page"""
    return render_template('assessment.html')

@app.route('/triage')
def triage_page():
    """Quick triage page"""
    return render_template('triage.html')

@socketio.on('connect')
def on_connect():
    """Handle client connection"""
    print(f"Client connected: {request.sid}")
    emit('status', {'message': 'Connected to Healthcare Multi-Agent System'})
    
    # Start message broadcaster if not already running
    global message_broadcast_thread
    if message_broadcast_thread is None or not message_broadcast_thread.is_alive():
        message_broadcast_thread = threading.Thread(target=message_broadcaster, daemon=True)
        message_broadcast_thread.start()

@socketio.on('disconnect')
def on_disconnect():
    """Handle client disconnection"""
    print(f"Client disconnected: {request.sid}")

@socketio.on('start_assessment')
def handle_start_assessment(data):
    """Start a complete patient assessment with improved error handling"""
    try:
        patient_complaint = data.get('complaint', '').strip()
        patient_id = data.get('patient_id', '').strip()
        
        if not patient_complaint:
            emit('error', {'message': 'Patient complaint is required'})
            return
        
        emit_agent_message("System", f"New assessment request: {patient_complaint}", "info")
        
        # Initialize system if needed
        try:
            initialize_healthcare_system()
        except Exception as e:
            emit('error', {'message': f'System initialization failed: {str(e)}'})
            return
        
        # Create session
        session_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:17]  # Include microseconds to avoid collisions
        active_sessions[session_id] = {
            'complaint': patient_complaint,
            'patient_id': patient_id,
            'start_time': datetime.now(),
            'status': 'initializing'
        }
        
        emit('session_started', {
            'session_id': session_id,
            'complaint': patient_complaint,
            'patient_id': patient_id
        })
        
        # Start assessment in background thread
        def run_assessment():
            try:
                active_sessions[session_id]['status'] = 'in_progress'
                emit_agent_message("System", f"Starting assessment for session {session_id}", "info")
                
                result = healthcare_system.process_patient_assessment(
                    patient_complaint=patient_complaint,
                    patient_id=patient_id
                )
                
                active_sessions[session_id]['status'] = 'completed'
                active_sessions[session_id]['result'] = result
                active_sessions[session_id]['end_time'] = datetime.now()
                
                socketio.emit('assessment_complete', {
                    'session_id': session_id,
                    'result': result
                })
                
                emit_agent_message("System", f"Assessment completed for session {session_id}", "success")
                
            except Exception as e:
                error_msg = f"Assessment failed for session {session_id}: {str(e)}"
                emit_agent_message("System", error_msg, "error")
                print(f"Assessment error traceback:\n{traceback.format_exc()}")
                
                active_sessions[session_id]['status'] = 'failed'
                active_sessions[session_id]['error'] = str(e)
                active_sessions[session_id]['end_time'] = datetime.now()
                
                socketio.emit('assessment_error', {
                    'session_id': session_id,
                    'error': str(e),
                    'details': traceback.format_exc() if app.debug else None
                })
        
        assessment_thread = threading.Thread(target=run_assessment, daemon=True)
        assessment_thread.start()
        
    except Exception as e:
        error_msg = f'Failed to start assessment: {str(e)}'
        emit('error', {'message': error_msg})
        print(f"Start assessment error: {traceback.format_exc()}")

@socketio.on('start_triage')
def handle_start_triage(data):
    """Start a quick triage assessment with improved error handling"""
    try:
        symptoms = data.get('symptoms', '').strip()
        
        if not symptoms:
            emit('error', {'message': 'Symptoms are required for triage'})
            return
        
        emit_agent_message("System", f"New triage request: {symptoms}", "info")
        
        # Initialize system if needed
        try:
            initialize_healthcare_system()
        except Exception as e:
            emit('error', {'message': f'System initialization failed: {str(e)}'})
            return
        
        # Start triage in background thread
        def run_triage():
            try:
                emit_agent_message("System", "Starting triage assessment", "info")
                
                result = healthcare_system.quick_triage_assessment(symptoms)
                
                socketio.emit('triage_complete', {
                    'symptoms': symptoms,
                    'result': result,
                    'timestamp': datetime.now().isoformat()
                })
                
                emit_agent_message("System", "Triage assessment completed", "success")
                
            except Exception as e:
                error_msg = f"Triage failed: {str(e)}"
                emit_agent_message("System", error_msg, "error")
                print(f"Triage error traceback:\n{traceback.format_exc()}")
                
                socketio.emit('triage_error', {
                    'symptoms': symptoms,
                    'error': str(e),
                    'details': traceback.format_exc() if app.debug else None,
                    'timestamp': datetime.now().isoformat()
                })
        
        triage_thread = threading.Thread(target=run_triage, daemon=True)
        triage_thread.start()
        
    except Exception as e:
        error_msg = f'Failed to start triage: {str(e)}'
        emit('error', {'message': error_msg})
        print(f"Start triage error: {traceback.format_exc()}")

@socketio.on('get_active_sessions')
def handle_get_sessions():
    """Get list of active sessions"""
    try:
        sessions_data = []
        for session_id, session_info in active_sessions.items():
            session_data = {
                'session_id': session_id,
                'complaint': session_info['complaint'],
                'patient_id': session_info.get('patient_id', ''),
                'start_time': session_info['start_time'].isoformat(),
                'status': session_info['status']
            }
            
            if 'end_time' in session_info:
                session_data['end_time'] = session_info['end_time'].isoformat()
                session_data['duration'] = (session_info['end_time'] - session_info['start_time']).total_seconds()
            
            if 'error' in session_info:
                session_data['error'] = session_info['error']
            
            sessions_data.append(session_data)
        
        # Sort by start time, most recent first
        sessions_data.sort(key=lambda x: x['start_time'], reverse=True)
        
        emit('active_sessions', {'sessions': sessions_data})
        
    except Exception as e:
        emit('error', {'message': f'Failed to retrieve sessions: {str(e)}'})
        print(f"Get sessions error: {traceback.format_exc()}")

@socketio.on('clear_sessions')
def handle_clear_sessions():
    """Clear completed and failed sessions"""
    try:
        global active_sessions
        before_count = len(active_sessions)
        
        # Keep only sessions that are still in progress
        active_sessions = {
            k: v for k, v in active_sessions.items() 
            if v['status'] in ['initializing', 'in_progress']
        }
        
        cleared_count = before_count - len(active_sessions)
        
        emit_agent_message("System", f"Cleared {cleared_count} completed sessions", "info")
        emit('sessions_cleared', {'cleared_count': cleared_count})
        
        # Send updated session list
        handle_get_sessions()
        
    except Exception as e:
        emit('error', {'message': f'Failed to clear sessions: {str(e)}'})

@app.route('/api/health')
def health_check():
    """Health check endpoint"""
    try:
        system_status = "initialized" if healthcare_system is not None else "not_initialized"
        
        # Get session statistics
        session_stats = {
            'total': len(active_sessions),
            'in_progress': len([s for s in active_sessions.values() if s['status'] in ['initializing', 'in_progress']]),
            'completed': len([s for s in active_sessions.values() if s['status'] == 'completed']),
            'failed': len([s for s in active_sessions.values() if s['status'] == 'failed'])
        }
        
        return jsonify({
            'status': 'healthy',
            'system_status': system_status,
            'session_stats': session_stats,
            'message_queue_size': agent_message_queue.qsize(),
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        return jsonify({
            'status': 'error',
            'error': str(e),
            'timestamp': datetime.now().isoformat()
        }), 500

@app.route('/api/sessions')
def get_sessions_api():
    """Get active sessions via REST API"""
    try:
        sessions_data = []
        for session_id, session_info in active_sessions.items():
            session_data = {
                'session_id': session_id,
                'complaint': session_info['complaint'],
                'patient_id': session_info.get('patient_id', ''),
                'start_time': session_info['start_time'].isoformat(),
                'status': session_info['status']
            }
            
            if 'end_time' in session_info:
                session_data['end_time'] = session_info['end_time'].isoformat()
                session_data['duration'] = (session_info['end_time'] - session_info['start_time']).total_seconds()
            
            sessions_data.append(session_data)
        
        # Sort by start time, most recent first
        sessions_data.sort(key=lambda x: x['start_time'], reverse=True)
        
        return jsonify({'sessions': sessions_data})
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.errorhandler(Exception)
def handle_exception(e):
    """Global exception handler"""
    if app.debug:
        print(f"Unhandled exception: {traceback.format_exc()}")
    
    return jsonify({
        'error': 'Internal server error',
        'message': str(e) if app.debug else 'An error occurred'
    }), 500

if __name__ == '__main__':
    print("🏥 Starting Healthcare Multi-Agent System Frontend")
    print("📊 Dashboard will be available at: http://localhost:5000")
    print("🔄 Real-time agent communication enabled")
    print("🐛 Debug mode enabled - detailed error messages will be shown")
    print("-" * 60)
    
    try:
        # Initialize the healthcare system
        initialize_healthcare_system()
        print("✅ Healthcare system initialized successfully")
    except Exception as e:
        print(f"⚠️  Healthcare system initialization failed: {e}")
        print("⚠️  The system will attempt to initialize on first use")
    
    # Run the Flask-SocketIO app
    socketio.run(app, debug=True, host='0.0.0.0', port=5000)