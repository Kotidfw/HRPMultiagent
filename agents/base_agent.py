import autogen
from communications import emit_agent_message

# Enhanced Base Agent Class with Event Emission
class EnhancedAssistantAgent(autogen.AssistantAgent):
    def __init__(self, name, system_message, llm_config):
        super().__init__(name=name, system_message=system_message, llm_config=llm_config)

    def send(self, message, recipient, request_reply=None, silent=False):
        """Override send to capture outgoing messages"""
        try:
            recipient_name = recipient.name if recipient and hasattr(recipient, 'name') else "unknown"
            message_content = str(message)[:1000] if message else "Empty message"
            emit_agent_message(
                agent_name=self.name,
                message=f"Sending to {recipient_name}: {message_content}...",
                message_type="sent"
            )
        except Exception as e:
            emit_agent_message(self.name, f"Error logging sent message: {str(e)}", "error")
        return super().send(message, recipient, request_reply, silent)

    def receive(self, message, sender, request_reply=None, silent=False):
        """Override receive to capture incoming messages"""
        try:
            sender_name = sender.name if sender and hasattr(sender, 'name') else "unknown"
            message_content = str(message)[:1000] if message else "Empty message"
            emit_agent_message(
                agent_name=self.name,
                message=f"Received from {sender_name}: {message_content}...",
                message_type="received"
            )
        except Exception as e:
            emit_agent_message(self.name, f"Error logging received message: {str(e)}", "error")
        return super().receive(message, sender, request_reply, silent)

# Enhanced User Proxy for Patient Interaction
class PatientProxyAgent(autogen.UserProxyAgent):
    def __init__(self):
        super().__init__(
            name="Patient_Proxy",
            human_input_mode="NEVER",
            is_termination_msg=lambda x: x.get("content", "").rstrip().endswith("ASSESSMENT_COMPLETE"),
            code_execution_config={"use_docker": False},
            system_message="""You represent the patient in this healthcare assessment system.
            You will provide patient responses and symptoms to the medical agents.
            The assessment is complete when all agents have provided their analysis."""
        )

    def send(self, message, recipient, request_reply=None, silent=False):
        """Override send to capture outgoing messages"""
        try:
            recipient_name = recipient.name if recipient and hasattr(recipient, 'name') else "unknown"
            message_content = str(message)[:1000] if message else "Empty message"
            emit_agent_message(
                agent_name=self.name,
                message=f"Sending to {recipient_name}: {message_content}...",
                message_type="sent"
            )
        except Exception as e:
            emit_agent_message(self.name, f"Error logging sent message: {str(e)}", "error")
        return super().send(message, recipient, request_reply, silent)

    def receive(self, message, sender, request_reply=None, silent=False):
        """Override receive to capture incoming messages"""
        try:
            sender_name = sender.name if sender and hasattr(sender, 'name') else "unknown"
            message_content = str(message)[:1000] if message else "Empty message"
            emit_agent_message(
                agent_name=self.name,
                message=f"Received from {sender_name}: {message_content}...",
                message_type="received"
            )
        except Exception as e:
            emit_agent_message(self.name, f"Error logging received message: {str(e)}", "error")
        return super().receive(message, sender, request_reply, silent)