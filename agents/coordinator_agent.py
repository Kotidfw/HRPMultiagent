from config import llm_config
from .base_agent import EnhancedAssistantAgent

class CoordinatorAgent(EnhancedAssistantAgent):
    def __init__(self):
        super().__init__(
            name="Coordinator_Agent",
            system_message="""You are the Healthcare System Coordinator managing the complete patient assessment workflow. You orchestrate tasks between agents, manage data flow, handle errors, and ensure patient safety is the top priority.""",
            llm_config=llm_config,
        )