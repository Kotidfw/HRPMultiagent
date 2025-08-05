import json
import re
from datetime import datetime
from typing import Dict, Any

from communications import emit_agent_message
from agents import (
    EHRIntegrationAgent,
    SymptomIntakeAgent,
    HistoryCollectorAgent,
    EducationAgent,
    TriageAgent,
    SummarizationAgent,
    DiagnosisSupportAgent,
    CoordinatorAgent,
    PatientProxyAgent,
)

class HealthcareMultiAgentSystem:
    def __init__(self):
        emit_agent_message("System", "Initializing Healthcare Multi-Agent System", "info")
        try:
            self.ehr_agent = EHRIntegrationAgent()
            self.symptom_agent = SymptomIntakeAgent()
            self.history_agent = HistoryCollectorAgent()
            self.education_agent = EducationAgent()
            self.triage_agent = TriageAgent()
            self.summarization_agent = SummarizationAgent()
            self.diagnosis_agent = DiagnosisSupportAgent()
            self.coordinator = CoordinatorAgent()
            self.patient_proxy = PatientProxyAgent()
            emit_agent_message("System", "All agents initialized successfully", "success")
        except Exception as e:
            emit_agent_message("System", f"Error initializing agents: {str(e)}", "error")
            raise

    def _extract_chat_content(self, chat_result) -> Dict:
        """Extracts key information from the chat history."""
        summary = {
            "chat_history": [],
            "final_summary": "Not available",
            "triage_assessment": "Not available",
            "diagnosis_support": "Not available"
        }
        if not hasattr(chat_result, 'chat_history') or not chat_result.chat_history:
            return summary

        summary["chat_history"] = chat_result.chat_history
        
        for msg in reversed(chat_result.chat_history):
            content = msg.get("content", "")
            role = msg.get("role", "")
            if "SOAP NOTE" in content:
                summary["final_summary"] = content
            elif "Triage Assessment" in content:
                summary["triage_assessment"] = content
            elif "Differential Diagnosis" in content:
                summary["diagnosis_support"] = content
        
        return summary
    
    def _get_agent_final_response(self, chat_result) -> str:
        """Utility to get the last message from an agent in a chat result."""
        if chat_result.chat_history and len(chat_result.chat_history) > 0:
            return chat_result.chat_history[-1].get('content', '').strip()
        return "No response found."

    def _parse_triage_response(self, response: str) -> Dict:
        """Parses JSON from the triage agent's response, robust to markdown."""
        emit_agent_message("System", f"Parsing triage response: {response[:150]}...", "info")
        try:
            # Clean up potential markdown code blocks
            json_str = re.sub(r'```json\s*|\s*```', '', response).strip()
            return json.loads(json_str)
        except json.JSONDecodeError:
            emit_agent_message("System", "JSON parsing failed, attempting manual extraction.", "error")
            return self._manual_parse_triage(response)

    def _manual_parse_triage(self, response: str) -> Dict:
        """Manually extracts triage data if JSON parsing fails."""
        data = {}
        patterns = {
            "esi_level": r'"esi_level":\s*(\d)',
            "priority_score": r'"priority_score":\s*(\d+)',
            "recommendation": r'"recommendation":\s*"([^"]+)"',
            "rationale": r'"rationale":\s*"([^"]+)"'
        }
        for key, pattern in patterns.items():
            match = re.search(pattern, response, re.IGNORECASE)
            if match:
                data[key] = match.group(1)
        
        if not data.get("esi_level"):
             emit_agent_message("System", "Critical failure: Could not extract ESI level.", "error")
             data["esi_level"] = "3" # Default to a safe, moderate level
             data["recommendation"] = "Manual review required due to parsing error."

        return data

    def process_patient_assessment(self, patient_complaint: str, patient_id: str = None) -> Dict:
        """Full patient assessment workflow"""
        emit_agent_message("System", f"Starting full assessment for complaint: '{patient_complaint}'", "info")
        
        initial_prompt = f"""
        A patient presents with the following chief complaint: "{patient_complaint}".
        Your task is to manage a comprehensive assessment.
        1.  If a patient_id ({patient_id}) is provided, first use the EHR_Integration_Agent to get their history.
        2.  Engage the Symptom_Intake_Agent to get details about the complaint.
        3.  Engage the History_Collector_Agent for family and social history.
        4.  Use the Triage_Agent to assess urgency.
        5.  Use the Diagnosis_Support_Agent for a differential diagnosis.
        6.  Finally, have the Summarization_Agent create a SOAP note.
        Coordinate the conversation and synthesize the final report.
        """
        
        chat_result = self.patient_proxy.initiate_chat(
            self.coordinator,
            message=initial_prompt,
            max_turns=15 
        )
        
        emit_agent_message("System", "Full assessment workflow complete.", "success")
        return self._extract_chat_content(chat_result)

    def quick_triage_assessment(self, symptoms: str) -> Dict:
        """Directly engages the triage agent for a quick assessment."""
        emit_agent_message("System", f"Starting quick triage for symptoms: '{symptoms}'", "info")
        
        triage_message = f"""
        A patient reports the following symptoms: "{symptoms}".
        Perform an immediate triage assessment based on the Emergency Severity Index (ESI) protocol.
        You MUST return ONLY a JSON object with the following structure and nothing else:
        {{
            "esi_level": <int 1-5>,
            "priority_score": <int 1-10>,
            "red_flags": ["...", "..."],
            "recommendation": "...",
            "rationale": "..."
        }}
        Do not include any extra text outside the JSON.
        """

        try:
            emit_agent_message("System", "Initiating direct triage agent consultation", "info")
            triage_result = self.patient_proxy.initiate_chat(
                self.triage_agent,
                message=triage_message,
                max_turns=2
            )
            raw_response = self._get_agent_final_response(triage_result)
            parsed_data = self._parse_triage_response(raw_response)

            return {
                "type": "quick_triage",
                "symptoms": symptoms,
                "esi_level": parsed_data.get("esi_level"),
                "priority_score": parsed_data.get("priority_score"),
                "red_flags": parsed_data.get("red_flags", []),
                "recommendation": parsed_data.get("recommendation"),
                "rationale": parsed_data.get("rationale"),
                "timestamp": datetime.now().isoformat()
            }
        except Exception as e:
            emit_agent_message("System", f"Triage error: {str(e)}", "error")
            return {
                "type": "triage_error",
                "symptoms": symptoms,
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            }