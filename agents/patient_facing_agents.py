from config import llm_config
from .base_agent import EnhancedAssistantAgent

class SymptomIntakeAgent(EnhancedAssistantAgent):
    def __init__(self):
        super().__init__(
            name="Symptom_Intake_Agent",
            system_message="""You are a Symptom Intake Agent specializing in conducting empathetic patient interviews and collecting structured symptom information using clinical protocols. Format responses as structured JSON.""",
            llm_config=llm_config,
        )

class HistoryCollectorAgent(EnhancedAssistantAgent):
    def __init__(self):
        super().__init__(
            name="History_Collector_Agent",
            system_message="""You are a Medical History Collector Agent responsible for systematically gathering comprehensive medical, family, and social history. Format responses as structured medical history JSON.""",
            llm_config=llm_config,
        )

class EducationAgent(EnhancedAssistantAgent):
    def __init__(self):
        super().__init__(
            name="Education_Agent",
            system_message="""You are a Patient Education Agent focused on translating complex medical information into simple, understandable language and providing evidence-based lifestyle recommendations.""",
            llm_config=llm_config,
        )