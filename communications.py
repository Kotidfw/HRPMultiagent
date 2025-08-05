import queue
from datetime import datetime

# Global event queue for agent communications
agent_message_queue = queue.Queue()

def emit_agent_message(agent_name: str, message: str, message_type: str = "info"):
    """Emit agent messages to the queue for real-time display"""
    event_data = {
        "timestamp": datetime.now().isoformat(),
        "agent_name": agent_name,
        "message": message,
        "message_type": message_type
    }
    agent_message_queue.put(event_data)
    print(f"[{agent_name}]: {message}")