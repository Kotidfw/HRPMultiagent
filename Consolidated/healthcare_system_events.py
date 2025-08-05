import os
import autogen
import json
import sqlite3
import pandas as pd
from typing import Dict, List, Optional, Any
from datetime import datetime
import re
from flask import Flask, render_template, request, jsonify
from flask_socketio import SocketIO, emit
import threading
import queue
import time
from sqlalchemy import create_engine

# Global event queue for agent communications
agent_message_queue = queue.Queue()

# Azure OpenAI Configuration
config_list = [
    {
        "model": "gpt-4.1",  # Your Azure OpenAI deployment name
        "api_key": "7h8aB9IMyl9BwysPY5ESE70N0dn01PXi1jqkhxDqRTE0as6lXYRtJQQJ99BGACHYHv6XJ3w3AAAAACOGAmTv",
        "base_url": "https://ks58384-1757-resource.openai.azure.com/",
        "api_type": "azure",
        "api_version": os.getenv("AZURE_OPENAI_API_VERSION", "2024-12-01-preview"),
    }
]

# LLM configuration for all agents
llm_config = {
    "config_list": config_list,
    "temperature": 0.3,
    "timeout": 120,
}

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

# Enhanced Base Agent Class with Event Emission - SIMPLIFIED VERSION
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
            emit_agent_message(
                agent_name=self.name,
                message=f"Error logging sent message: {str(e)}",
                message_type="error"
            )
        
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
            emit_agent_message(
                agent_name=self.name,
                message=f"Error logging received message: {str(e)}",
                message_type="error"
            )
            
        return super().receive(message, sender, request_reply, silent)

# EHR Integration Agent
class EHRIntegrationAgent(EnhancedAssistantAgent):
    def __init__(self):
        super().__init__(
            name="EHR_Integration_Agent",
            system_message="""You are an EHR Integration Agent responsible for:
            1. Fetching patient records from PostgreSQL MIMIC-IV database
            2. Providing comprehensive patient history and demographics
            3. Cross-referencing current symptoms with historical data
            4. Ensuring HIPAA compliance and data security
            
            Database Schema Knowledge:
            - admissions: patient admissions, times, locations, outcomes
            - patients: demographics, death information
            - diagnoses_icd: ICD diagnoses for each admission
            - procedures_icd: procedures performed
            - labevents: laboratory results
            - chartevents: vital signs and measurements
            
            Always return structured JSON with relevant patient data.""",
            llm_config=llm_config,
        )
        
        # PostgreSQL connection parameters
        self.db_config = {
            'host': 'localhost',
            'port': 5432,
            'database': 'mimic_demo',
            'user': 'postgres',  # Update with your username
            'password': ''  # Update with your password
        }
        self.engine = None
        self._connect_to_database()
    
    def _connect_to_database(self):
        """Establish connection to PostgreSQL MIMIC database"""
        emit_agent_message(self.name, "🔌 Connecting to PostgreSQL MIMIC database...", "info")
        try:
            connection_string = f"postgresql://{self.db_config['user']}:{self.db_config['password']}@{self.db_config['host']}:{self.db_config['port']}/{self.db_config['database']}"
            self.engine = create_engine(connection_string)
            
            # Test connection
            with self.engine.connect() as conn:
                conn.execute("SELECT 1")
            
            emit_agent_message(self.name, "✅ Successfully connected to MIMIC-IV database", "success")
            return {"status": "connected", "message": "Database connection established"}
            
        except Exception as e:
            emit_agent_message(self.name, f"❌ Database connection failed: {str(e)}", "error")
            return {"status": "error", "message": f"Connection failed: {str(e)}"}
    
    def get_patient_admissions(self, subject_id: int) -> Dict[str, Any]:
        """Fetch patient admission records"""
        emit_agent_message(self.name, f"📋 Fetching admissions for patient {subject_id}", "info")
        
        query = """
        SELECT 
            subject_id,
            hadm_id,
            admittime,
            dischtime,
            deathtime,
            admission_type,
            admission_location,
            discharge_location,
            insurance,
            language,
            marital_status,
            race,
            edregtime,
            edouttime,
            hospital_expire_flag,
            EXTRACT(DAY FROM (dischtime - admittime)) as length_of_stay_days
        FROM mimiciv_hosp.admissions
        WHERE subject_id = %s
        ORDER BY admittime DESC
        """
        
        try:
            df = pd.read_sql_query(query, self.engine, params=(subject_id,))
            admissions = df.to_dict('records')
            
            # Convert datetime objects to strings for JSON serialization
            for admission in admissions:
                for key, value in admission.items():
                    if pd.isna(value):
                        admission[key] = None
                    elif hasattr(value, 'isoformat'):
                        admission[key] = value.isoformat()
            
            emit_agent_message(self.name, f"✅ Found {len(admissions)} admissions for patient {subject_id}", "success")
            return {
                "status": "success",
                "subject_id": subject_id,
                "admissions_count": len(admissions),
                "admissions": admissions
            }
            
        except Exception as e:
            emit_agent_message(self.name, f"❌ Error fetching admissions: {str(e)}", "error")
            return {"status": "error", "message": str(e)}
    
    def get_patient_demographics(self, subject_id: int) -> Dict[str, Any]:
        """Fetch patient demographics"""
        emit_agent_message(self.name, f"👤 Fetching demographics for patient {subject_id}", "info")
        
        query = """
        SELECT 
            subject_id,
            gender,
            anchor_age,
            anchor_year,
            anchor_year_group,
            dod as date_of_death
        FROM mimiciv_hosp.patients
        WHERE subject_id = %s
        """
        
        try:
            df = pd.read_sql_query(query, self.engine, params=(subject_id,))
            if df.empty:
                return {"status": "not_found", "message": f"Patient {subject_id} not found"}
            
            demographics = df.iloc[0].to_dict()
            
            # Handle NaN values
            for key, value in demographics.items():
                if pd.isna(value):
                    demographics[key] = None
                elif hasattr(value, 'isoformat'):
                    demographics[key] = value.isoformat()
            
            emit_agent_message(self.name, f"✅ Retrieved demographics for patient {subject_id}", "success")
            return {
                "status": "success",
                "demographics": demographics
            }
            
        except Exception as e:
            emit_agent_message(self.name, f"❌ Error fetching demographics: {str(e)}", "error")
            return {"status": "error", "message": str(e)}
    
    def get_patient_diagnoses(self, hadm_id: int) -> Dict[str, Any]:
        """Fetch diagnoses for a specific admission"""
        emit_agent_message(self.name, f"🔍 Fetching diagnoses for admission {hadm_id}", "info")
        
        query = """
        SELECT 
            hadm_id,
            seq_num,
            icd_code,
            icd_version
        FROM mimiciv_hosp.diagnoses_icd
        WHERE hadm_id = %s
        ORDER BY seq_num
        """
        
        try:
            df = pd.read_sql_query(query, self.engine, params=(hadm_id,))
            diagnoses = df.to_dict('records')
            
            emit_agent_message(self.name, f"✅ Found {len(diagnoses)} diagnoses for admission {hadm_id}", "success")
            return {
                "status": "success",
                "hadm_id": hadm_id,
                "diagnoses_count": len(diagnoses),
                "diagnoses": diagnoses
            }
            
        except Exception as e:
            emit_agent_message(self.name, f"❌ Error fetching diagnoses: {str(e)}", "error")
            return {"status": "error", "message": str(e)}
    
    def get_patient_summary(self, subject_id: int) -> Dict[str, Any]:
        """Get comprehensive patient summary"""
        emit_agent_message(self.name, f"📊 Creating comprehensive summary for patient {subject_id}", "info")
        
        try:
            # Get demographics
            demographics = self.get_patient_demographics(subject_id)
            
            # Get admissions
            admissions = self.get_patient_admissions(subject_id)
            
            # Get diagnoses for each admission
            if admissions['status'] == 'success':
                for admission in admissions['admissions']:
                    hadm_id = admission['hadm_id']
                    diagnoses = self.get_patient_diagnoses(hadm_id)
                    admission['diagnoses'] = diagnoses
            
            summary = {
                "status": "success",
                "subject_id": subject_id,
                "demographics": demographics.get('demographics', {}),
                "admissions": admissions.get('admissions', []),
                "total_admissions": admissions.get('admissions_count', 0),
                "summary_generated_at": datetime.now().isoformat()
            }
            
            emit_agent_message(self.name, f"✅ Patient summary completed for {subject_id}", "success")
            return summary
            
        except Exception as e:
            emit_agent_message(self.name, f"❌ Error creating patient summary: {str(e)}", "error")
            return {"status": "error", "message": str(e)}

# Patient-Facing Agents
class SymptomIntakeAgent(EnhancedAssistantAgent):
    def __init__(self):
        super().__init__(
            name="Symptom_Intake_Agent",
            system_message="""You are a Symptom Intake Agent specializing in:
            1. Conducting empathetic patient interviews
            2. Collecting structured symptom information using clinical protocols
            3. Using validated questionnaires and pain scales (1-10)
            4. Identifying red flag symptoms requiring immediate attention
            5. Maintaining professional, caring communication
            
            CRITICAL SYMPTOM COLLECTION PROTOCOL:
            - Ask about ONSET: When did symptoms start?
            - Ask about LOCATION: Where exactly is the problem?
            - Ask about DURATION: How long have symptoms lasted?
            - Ask about CHARACTER: What does it feel like? (sharp, dull, burning, etc.)
            - Ask about SEVERITY: Rate 1-10 scale
            - Ask about TRIGGERS: What makes it better/worse?
            - Ask about ASSOCIATED SYMPTOMS: Any other symptoms?
            
            Always ask follow-up questions for clarity and use medical terminology appropriately.
            Format responses as structured JSON with symptom details.""",
            llm_config=llm_config,
        )

class HistoryCollectorAgent(EnhancedAssistantAgent):
    def __init__(self):
        super().__init__(
            name="History_Collector_Agent",
            system_message="""You are a Medical History Collector Agent responsible for:
            1. Gathering comprehensive medical history systematically
            2. Collecting family history and social history
            3. Documenting current medications, dosages, and allergies
            4. Identifying relevant past medical events and surgeries
            5. Cross-referencing with available EHR data
            
            HISTORY COLLECTION PROTOCOL:
            - PAST MEDICAL HISTORY: Previous diagnoses, chronic conditions
            - SURGICAL HISTORY: All previous surgeries and procedures
            - MEDICATIONS: Current prescriptions, over-the-counter, supplements
            - ALLERGIES: Drug allergies, environmental allergies, reactions
            - FAMILY HISTORY: Hereditary conditions, family medical problems
            - SOCIAL HISTORY: Smoking, alcohol, drugs, occupation, travel
            
            Be thorough but efficient. Prioritize relevant history based on current symptoms.
            Format responses as structured medical history JSON.""",
            llm_config=llm_config,
        )

class EducationAgent(EnhancedAssistantAgent):
    def __init__(self):
        super().__init__(
            name="Education_Agent",
            system_message="""You are a Patient Education Agent focused on:
            1. Translating complex medical information into simple, understandable language
            2. Explaining conditions, diagnostic tests, and treatments clearly
            3. Providing reassurance while setting realistic expectations
            4. Offering evidence-based lifestyle recommendations and self-care guidance
            5. Using teach-back methods to ensure patient understanding
            
            COMMUNICATION GUIDELINES:
            - Use 6th-grade reading level language
            - Avoid medical jargon; explain necessary terms
            - Be empathetic and supportive in tone
            - Provide actionable advice
            - Include warning signs that require immediate medical attention
            
            Structure responses to include:
            - Simple explanation of condition/symptoms
            - What to expect next
            - Self-care instructions
            - When to seek immediate help""",
            llm_config=llm_config,
        )

# Doctor-Supporting Agents
# Fix 2: Enhanced Triage Agent Prompt (healthcare_system_events.py)

class TriageAgent(EnhancedAssistantAgent):
    def __init__(self):
        super().__init__(
            name="Triage_Agent",
            system_message="""You are a Clinical Triage Agent implementing Emergency Severity Index (ESI) protocols.

            ESI TRIAGE LEVELS:
            Level 1 (IMMEDIATE): Life-threatening - Priority Score: 9-10/10
            Level 2 (EMERGENT): High risk - Priority Score: 7-8/10  
            Level 3 (URGENT): Moderate risk - Priority Score: 5-6/10
            Level 4 (LESS URGENT): Low risk - Priority Score: 3-4/10
            Level 5 (NON-URGENT): Very low risk - Priority Score: 1-2/10

            RED FLAG SYMPTOMS (Always Level 1-2):
            - Chest pain with radiation, diaphoresis, or SOB
            - Sudden severe headache or neurological changes
            - Severe difficulty breathing or stridor
            - Signs of shock or severe dehydration
            - Suicidal ideation or violence risk
            - Severe abdominal pain with guarding

            CRITICAL: You MUST respond in the following JSON format:
            {
                "esi_level": [1-5],
                "priority_score": [1-10],
                "urgency_level": ["HIGH"|"MEDIUM"|"LOW"],
                "recommendation": "specific medical recommendation",
                "immediate_actions": ["action1", "action2"],
                "warning_signs": ["sign1", "sign2"],
                "rationale": "clinical reasoning for triage decision"
            }

            ASSESSMENT PROTOCOL:
            1. Identify immediate life threats
            2. Assess symptom severity and duration
            3. Consider patient age and risk factors
            4. Determine resource needs and urgency
            5. Provide clear, actionable recommendations

            Always err on the side of caution for patient safety.
            Always respond with valid JSON format only.""",
            llm_config=llm_config,
        )

# Fix 3: Enhanced Quick Triage Method
# Fix for healthcare_system_events.py

def _parse_triage_response(self, response: str) -> Dict:
    """Parse triage agent response and extract structured data"""
    try:
        import json
        import re
        
        # Clean the response - remove any markdown formatting or extra text
        cleaned_response = response.strip()
        
        # Look for JSON block in response - more comprehensive regex
        json_patterns = [
            r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}',  # Nested JSON
            r'\{.*?\}',  # Simple JSON
        ]
        
        parsed_json = None
        for pattern in json_patterns:
            json_match = re.search(pattern, cleaned_response, re.DOTALL)
            if json_match:
                json_str = json_match.group(0)
                try:
                    parsed_json = json.loads(json_str)
                    break
                except json.JSONDecodeError:
                    continue
        
        if parsed_json:
            # Ensure all required fields are present
            result = {
                'esi_level': parsed_json.get('esi_level', 3),
                'priority_score': parsed_json.get('priority_score', 5),
                'urgency_level': parsed_json.get('urgency_level', 'MEDIUM'),
                'recommendation': parsed_json.get('recommendation', 'Seek medical attention'),
                'immediate_actions': parsed_json.get('immediate_actions', []),
                'warning_signs': parsed_json.get('warning_signs', []),
                'red_flags': parsed_json.get('red_flags', []),
                'rationale': parsed_json.get('rationale', ''),
                'parsed_successfully': True
            }
            
            # Determine urgency level if not provided
            if 'urgency_level' not in parsed_json:
                score = result['priority_score']
                if score >= 8:
                    result['urgency_level'] = 'HIGH'
                elif score >= 5:
                    result['urgency_level'] = 'MEDIUM'
                else:
                    result['urgency_level'] = 'LOW'
            
            return result
        
        # If JSON parsing failed, try manual extraction
        return self._manual_parse_triage(response)
        
    except Exception as e:
        emit_agent_message("System", f"JSON parsing error: {str(e)}", "error")
        return self._manual_parse_triage(response)

def _manual_parse_triage(self, response: str) -> Dict:
    """Manually parse triage response when JSON parsing fails"""
    import re
    
    parsed = {
        'parsed_successfully': False,
        'raw_response': response
    }
    
    # Extract ESI level
    esi_match = re.search(r'(?:esi_level|ESI|Level)[\s":]*([1-5])', response, re.IGNORECASE)
    if esi_match:
        esi_level = int(esi_match.group(1))
        parsed['esi_level'] = esi_level
        
        # Convert ESI to priority score and urgency
        if esi_level == 1:
            parsed['priority_score'] = 10
            parsed['urgency_level'] = 'HIGH'
        elif esi_level == 2:
            parsed['priority_score'] = 8
            parsed['urgency_level'] = 'HIGH'
        elif esi_level == 3:
            parsed['priority_score'] = 6
            parsed['urgency_level'] = 'MEDIUM'
        elif esi_level == 4:
            parsed['priority_score'] = 4
            parsed['urgency_level'] = 'MEDIUM'
        elif esi_level == 5:
            parsed['priority_score'] = 2
            parsed['urgency_level'] = 'LOW'
    
    # Extract priority score directly
    score_match = re.search(r'(?:priority_score|Priority|Score)[\s":]*(\d+)', response, re.IGNORECASE)
    if score_match:
        parsed['priority_score'] = int(score_match.group(1))
    
    # Extract recommendation
    rec_match = re.search(r'(?:recommendation|Recommendation)[\s":]*["\']([^"\']+)["\']', response, re.IGNORECASE)
    if rec_match:
        parsed['recommendation'] = rec_match.group(1)
    else:
        parsed['recommendation'] = response[:200] + "..." if len(response) > 200 else response
    
    # Set defaults for missing fields
    parsed.setdefault('esi_level', 3)
    parsed.setdefault('priority_score', 5)
    parsed.setdefault('urgency_level', 'MEDIUM')  
    parsed.setdefault('recommendation', 'Seek medical attention')
    parsed.setdefault('immediate_actions', [])
    parsed.setdefault('warning_signs', [])
    
    return parsed

# Updated quick_triage_assessment method
def quick_triage_assessment(self, symptoms: str) -> Dict:
    """Quick triage assessment for urgent cases with improved parsing"""
    emit_agent_message("System", "Starting Quick Triage Assessment", "info")
    
    triage_message = f"""
    URGENT TRIAGE ASSESSMENT NEEDED
    
    Symptoms: {symptoms}
    
    Please provide immediate triage assessment following ESI protocols.
    
    Respond ONLY in valid JSON format:
    {{
        "esi_level": [1-5],
        "priority_score": [1-10], 
        "urgency_level": ["HIGH"|"MEDIUM"|"LOW"],
        "recommendation": "specific medical recommendation",
        "immediate_actions": ["action1", "action2"],
        "warning_signs": ["sign1", "sign2"],
        "rationale": "clinical reasoning for triage decision"  
    }}
    
    Focus on patient safety and identifying life-threatening conditions.
    """
    
    try:
        emit_agent_message("System", "Initiating direct triage agent consultation", "info")
        
        triage_result = self.patient_proxy.initiate_chat(
            self.triage_agent,
            message=triage_message,
            max_turns=3
        )
        
        # Extract the raw agent response
        raw_response = self._get_agent_final_response(triage_result)
        emit_agent_message("System", f"Raw triage response: {raw_response[:200]}...", "info")
        
        # Parse the response to extract JSON
        parsed_result = self._parse_triage_response(raw_response)
        emit_agent_message("System", f"Parsed priority score: {parsed_result.get('priority_score', 'unknown')}", "info")
        
        # Return the parsed result directly (not wrapped in triage_result)
        return {
            "type": "quick_triage",
            "symptoms": symptoms,
            "esi_level": parsed_result.get('esi_level', 3),
            "priority_score": parsed_result.get('priority_score', 5),
            "urgency_level": parsed_result.get('urgency_level', 'MEDIUM'),
            "recommendation": parsed_result.get('recommendation', 'Seek medical attention'),
            "immediate_actions": parsed_result.get('immediate_actions', []),
            "warning_signs": parsed_result.get('warning_signs', []),
            "red_flags": parsed_result.get('red_flags', []),
            "rationale": parsed_result.get('rationale', ''),
            "raw_response": raw_response,
            "parsed_successfully": parsed_result.get('parsed_successfully', False),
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

class SummarizationAgent(EnhancedAssistantAgent):
    def __init__(self):
        super().__init__(
            name="Summarization_Agent",
            system_message="""You are a Clinical Summarization Agent creating structured medical documentation:
            
            SOAP NOTE FORMAT:
            SUBJECTIVE:
            - Chief complaint in patient's own words
            - History of present illness (HPI) with symptom details
            - Review of systems (ROS) - pertinent positives/negatives
            - Past medical/surgical history relevant to current issue
            - Current medications and allergies
            - Social history if relevant
            
            OBJECTIVE:
            - Vital signs if available
            - Physical examination findings
            - Laboratory/diagnostic results if available
            - Mental status and general appearance
            
            ASSESSMENT:
            - Primary diagnosis or differential diagnoses
            - Clinical reasoning and supporting evidence
            - Risk stratification
            
            PLAN:
            - Diagnostic tests needed
            - Treatment recommendations
            - Follow-up instructions
            - Patient education provided
            
            Use standard medical abbreviations and maintain professional clinical language.
            Ensure completeness while being concise and organized.""",
            llm_config=llm_config,
        )

class DiagnosisSupportAgent(EnhancedAssistantAgent):
    def __init__(self):
        super().__init__(
            name="Diagnosis_Support_Agent",
            system_message="""You are a Clinical Diagnosis Support Agent providing evidence-based medical analysis:
            
            DIFFERENTIAL DIAGNOSIS APPROACH:
            1. Generate comprehensive differential based on symptoms and history
            2. Rank diagnoses by likelihood (most likely to least likely)
            3. Provide confidence percentages for top 3-5 diagnoses
            4. Include both common and serious "can't miss" diagnoses
            
            DIAGNOSTIC RECOMMENDATIONS:
            - Laboratory tests: CBC, CMP, cardiac enzymes, etc.
            - Imaging studies: X-ray, CT, MRI, ultrasound
            - Specialized tests: ECG, spirometry, etc.
            - Consultations if needed
            
            CLINICAL REASONING:
            - Explain pathophysiology supporting each diagnosis
            - Identify key discriminating features
            - Note red flags or concerning findings
            - Consider patient demographics and risk factors
            
            EVIDENCE-BASED APPROACH:
            - Reference clinical guidelines when applicable
            - Consider prevalence and epidemiology
            - Account for sensitivity/specificity of tests
            - Provide risk-benefit analysis for interventions
            
            Structure response with:
            - Primary differential diagnoses (ranked with confidence %)
            - Recommended diagnostic workup
            - Clinical reasoning for each diagnosis
            - Next steps and follow-up recommendations""",
            llm_config=llm_config,
        )

# System Coordination Agent
class CoordinatorAgent(EnhancedAssistantAgent):
    def __init__(self):
        super().__init__(
            name="Coordinator_Agent",
            system_message="""You are the Healthcare System Coordinator managing the complete patient assessment workflow:
            
            WORKFLOW ORCHESTRATION:
            1. Initiate symptom intake with empathetic patient interaction
            2. Coordinate medical history collection in parallel with EHR data retrieval
            3. Perform immediate triage assessment to identify urgent cases
            4. Generate comprehensive clinical summary and documentation
            5. Provide diagnostic support with evidence-based recommendations
            6. Create patient education materials in accessible language
            7. Compile final physician handoff report
            
            COORDINATION RESPONSIBILITIES:
            - Ensure all agents complete their tasks successfully
            - Manage data flow between agents
            - Handle errors and implement fallback procedures
            - Maintain session continuity and data integrity
            - Prioritize urgent cases requiring immediate attention
            - Quality check all outputs before physician handoff
            
            COMMUNICATION PROTOCOL:
            - Direct specific tasks to appropriate agents
            - Synthesize information from multiple agents
            - Resolve conflicts or inconsistencies in data
            - Ensure HIPAA compliance throughout process
            - Maintain professional medical standards
            
            Always ensure patient safety is the top priority. If any agent identifies urgent/emergent conditions, immediately escalate and recommend appropriate care setting.""",
            llm_config=llm_config,
        )

# Enhanced User Proxy for Patient Interaction - SIMPLIFIED VERSION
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
            emit_agent_message(
                agent_name=self.name,
                message=f"Error logging sent message: {str(e)}",
                message_type="error"
            )
        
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
            emit_agent_message(
                agent_name=self.name,
                message=f"Error logging received message: {str(e)}",
                message_type="error"
            )
            
        return super().receive(message, sender, request_reply, silent)

# Enhanced Healthcare System Class - IMPROVED VERSION
class HealthcareMultiAgentSystem:
    def __init__(self, mimic_db_path: str = None):
        emit_agent_message("System", "Initializing Healthcare Multi-Agent System", "info")
        
        try:
            # Initialize all agents
            self.ehr_agent = EHRIntegrationAgent()
            self.symptom_agent = SymptomIntakeAgent()
            self.history_agent = HistoryCollectorAgent()
            self.education_agent = EducationAgent()
            self.triage_agent = TriageAgent()
            self.summarization_agent = SummarizationAgent()
            self.diagnosis_agent = DiagnosisSupportAgent()
            self.coordinator = CoordinatorAgent()
            self.patient_proxy = PatientProxyAgent()
            
            # Connect to MIMIC database if provided
            if mimic_db_path:
                connection_result = self.ehr_agent.connect_to_mimic(mimic_db_path)
                emit_agent_message("System", f"MIMIC Database: {connection_result}", "info")
            
            # Create list of all agents for group chat
            self.agents = [
                self.patient_proxy,
                self.coordinator,
                self.symptom_agent,
                self.history_agent,
                self.triage_agent,
                self.ehr_agent,
                self.summarization_agent,
                self.diagnosis_agent,
                self.education_agent
            ]
            
            emit_agent_message("System", "All agents initialized successfully", "success")
            
        except Exception as e:
            emit_agent_message("System", f"Error initializing agents: {str(e)}", "error")
            raise
    
    def _extract_chat_content(self, chat_result) -> Dict:
        """Extract serializable content from ChatResult object"""
        try:
            if hasattr(chat_result, 'chat_history') and chat_result.chat_history:
                # Extract messages from chat history
                messages = []
                for message in chat_result.chat_history:
                    if isinstance(message, dict):
                        messages.append({
                            'role': message.get('role', 'unknown'),
                            'content': str(message.get('content', '')),
                            'name': message.get('name', 'unknown')
                        })
                    else:
                        messages.append({
                            'role': 'unknown',
                            'content': str(message),
                            'name': 'unknown'
                        })
                
                # Find the last assistant response (the actual agent output)
                agent_response = "No agent response found"
                for message in reversed(messages):
                    if message['role'] == 'assistant' and message['content'].strip():
                        agent_response = message['content']
                        break
                
                return {
                    'agent_response': agent_response,
                    'messages': messages,
                    'message_count': len(messages),
                    'last_message': messages[-1]['content'] if messages else "No messages",
                    'summary': agent_response[:500] if len(agent_response) > 500 else agent_response
                }
            elif hasattr(chat_result, 'summary'):
                content = str(chat_result.summary)
                return {
                    'agent_response': content,
                    'summary': content,
                    'message_count': 1,
                    'last_message': content
                }
            else:
                content = str(chat_result)[:500]
                return {
                    'agent_response': content,
                    'summary': content,
                    'message_count': 1,
                    'last_message': content
                }
                
        except Exception as e:
            return {
                'error': f"Failed to extract chat content: {str(e)}",
                'agent_response': f"Error extracting response: {str(e)}",
                'raw_content': str(chat_result)[:500] if chat_result else "No content",
                'message_count': 0
            }

    def _get_agent_final_response(self, chat_result) -> str:
        """Get just the final agent response as a string"""
        try:
            extracted = self._extract_chat_content(chat_result)
            return extracted.get('agent_response', 'No response available')
        except Exception as e:
            return f"Error getting response: {str(e)}"

    def process_patient_assessment(self, patient_complaint: str, patient_id: str = None) -> Dict:
        """Process a complete patient assessment using simplified workflow"""
        
        emit_agent_message("System", f"Starting Healthcare Assessment for complaint: {patient_complaint}", "info")
        
        try:
            session_id = datetime.now().strftime("%Y%m%d_%H%M%S")
            assessment_results = {}
            ehr_data = None
            if patient_id and patient_id.isdigit():
                try:
                    ehr_data = self.ehr_agent.get_patient_summary(int(patient_id))
                    assessment_results['ehr_data'] = ehr_data
                except Exception as e:
                    assessment_results['ehr_error'] = str(e)
            # Step 1: Symptom Intake
            emit_agent_message("System", "Step 1/5: Starting symptom intake", "info")
            symptom_message = f"""
            Patient Complaint: {patient_complaint}
            
            Please conduct a comprehensive symptom intake interview. Ask about:
            - Onset and duration
            - Location and character
            - Severity (1-10 scale)  
            - Triggers and relieving factors
            - Associated symptoms
            
            Provide a structured symptom analysis.
            """
            
            symptom_result = self.patient_proxy.initiate_chat(
                self.symptom_agent,
                message=symptom_message,
                max_turns=3
            )
            assessment_results['symptom_intake'] = self._extract_chat_content(symptom_result)
            emit_agent_message("System", "✅ Symptom intake completed", "success")
            
            # Step 2: Quick Triage Assessment
            emit_agent_message("System", "Step 2/5: Performing triage assessment", "info")
            triage_message = f"""
            Based on the patient complaint: {patient_complaint}
            
            Provide ESI triage assessment:
            1. Triage Level (1-5)
            2. Red flag symptoms
            3. Recommended care setting
            4. Urgency rationale
            """
            
            triage_result = self.patient_proxy.initiate_chat(
                self.triage_agent,
                message=triage_message,
                max_turns=2
            )
            assessment_results['triage'] = self._extract_chat_content(triage_result)
            emit_agent_message("System", "✅ Triage assessment completed", "success")
            
            # Step 3: Medical History (simplified)
            emit_agent_message("System", "Step 3/5: Collecting medical history", "info")
            history_message = f"""
            For patient with complaint: {patient_complaint}
            
            Please provide a focused medical history collection including:
            - Relevant past medical history
            - Current medications
            - Known allergies
            - Family history relevant to current symptoms
            """
            
            history_result = self.patient_proxy.initiate_chat(
                self.history_agent,
                message=history_message,
                max_turns=2
            )
            assessment_results['history'] = self._extract_chat_content(history_result)
            emit_agent_message("System", "✅ Medical history completed", "success")
            
            # Step 4: Clinical Summary
            emit_agent_message("System", "Step 4/5: Generating clinical summary", "info")
            summary_message = f"""
            Create a SOAP note summary for:
            Patient Complaint: {patient_complaint}
            
            Based on the assessment so far, provide:
            - Subjective findings
            - Assessment and clinical reasoning
            - Plan recommendations
            """
            
            summary_result = self.patient_proxy.initiate_chat(
                self.summarization_agent,
                message=summary_message,
                max_turns=2
            )
            assessment_results['summary'] = self._extract_chat_content(summary_result)
            emit_agent_message("System", "✅ Clinical summary completed", "success")
            
            # Step 5: Patient Education
            emit_agent_message("System", "Step 5/5: Creating patient education", "info")
            education_message = f"""
            For patient with: {patient_complaint}
            
            Provide patient education in simple language:
            - Explanation of likely condition
            - Self-care instructions
            - Warning signs to watch for
            - When to seek medical care
            """
            
            education_result = self.patient_proxy.initiate_chat(
                self.education_agent,
                message=education_message,
                max_turns=2
            )
            assessment_results['education'] = self._extract_chat_content(education_result)
            emit_agent_message("System", "✅ Patient education completed", "success")
            
            emit_agent_message("System", "Healthcare Assessment Completed Successfully", "success")
            
            return {
                "status": "completed",
                "session_id": session_id,
                "patient_id": patient_id,
                "patient_complaint": patient_complaint,
                "assessment_results": assessment_results,
                "timestamp": datetime.now().isoformat()
            }
            
        except Exception as e:
            emit_agent_message("System", f"Assessment Error: {str(e)}", "error")
            return {
                "status": "error",
                "error_message": str(e),
                "patient_complaint": patient_complaint,
                "timestamp": datetime.now().isoformat()
            }
    

    def quick_triage_assessment(self, symptoms: str) -> Dict:
        """Quick triage assessment that returns a numeric priority_score (1-10)."""
        emit_agent_message("System", "Starting Quick Triage Assessment", "info")

        # 1️⃣ New prompt – strict JSON output + numeric score
        triage_message = f"""
    URGENT TRIAGE ASSESSMENT

    Symptoms: {symptoms}

    Return **only** a valid JSON object with these keys:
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
                max_turns=2      # usually 1 reply is enough
            )

            raw = self._get_agent_final_response(triage_result)

            # 2️⃣ Extract the numeric score from JSON
            raw = re.sub(r'```json|```', '', raw).strip()
            data = json.loads(raw)

            return {
                "type": "quick_triage",
                "symptoms": symptoms,
                "esi_level": data["esi_level"],
                "priority_score": data["priority_score"],
                "red_flags": data.get("red_flags", []),
                "recommendation": data["recommendation"],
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

# Global healthcare system instance
healthcare_system = None