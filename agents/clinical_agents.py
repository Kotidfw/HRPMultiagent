from config import llm_config
from .base_agent import EnhancedAssistantAgent

class TriageAgent(EnhancedAssistantAgent):
    def __init__(self):
        super().__init__(
            name="Triage_Agent",
            system_message="""You are a Clinical Triage Agent implementing Emergency Severity Index (ESI) protocols. You MUST respond in a specific JSON format with esi_level, priority_score, recommendation, and rationale. Always err on the side of caution.""",
            llm_config=llm_config,
        )

class SummarizationAgent(EnhancedAssistantAgent):
    def __init__(self):
        super().__init__(
            name="Summarization_Agent",
            system_message="""You are a Clinical Summarization Agent creating structured medical documentation in the SOAP NOTE FORMAT (Subjective, Objective, Assessment, Plan).""",
            llm_config=llm_config,
        )

class DiagnosisSupportAgent(EnhancedAssistantAgent):
    def __init__(self):
        super().__init__(
            name="Diagnosis_Support_Agent",
            system_message="""You are a Clinical Diagnosis Support Agent providing an evidence-based differential diagnosis, recommendations for diagnostic tests, and clinical reasoning.""",
            llm_config=llm_config,
        )