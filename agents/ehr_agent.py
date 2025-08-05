import pandas as pd
from typing import Dict, Any
from sqlalchemy import create_engine, text
from communications import emit_agent_message
from config import llm_config, db_config
from .base_agent import EnhancedAssistantAgent

class EHRIntegrationAgent(EnhancedAssistantAgent):
    def __init__(self):
        super().__init__(
            name="EHR_Integration_Agent",
            system_message="""You are an EHR Integration Agent. Your role is to fetch patient records from a PostgreSQL MIMIC-IV database. You must provide comprehensive patient history and ensure data security. Always return structured JSON.""",
            llm_config=llm_config,
        )
        self.db_config = db_config
        self.engine = None
        self._connect_to_database()
        
        # Register functions for the agent to use
        self.register_function(
            function_map={
                "get_patient_summary": lambda subject_id: self.get_patient_summary(int(subject_id)),
            }
        )

    def _connect_to_database(self):
        """Establish connection to PostgreSQL MIMIC database"""
        emit_agent_message(self.name, "🔌 Connecting to PostgreSQL MIMIC database...", "info")
        try:
            connection_string = f"postgresql://{self.db_config['user']}:{self.db_config.get('password', '')}@{self.db_config['host']}:{self.db_config['port']}/{self.db_config['database']}"
            self.engine = create_engine(connection_string)
            with self.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            emit_agent_message(self.name, "✅ Successfully connected to MIMIC-IV database", "success")
        except Exception as e:
            emit_agent_message(self.name, f"❌ Database connection failed: {str(e)}", "error")
            self.engine = None

    def _execute_query(self, query: str, params: Dict = None) -> pd.DataFrame:
        """Executes a SQL query and returns a DataFrame."""
        if not self.engine:
            emit_agent_message(self.name, "Cannot execute query, no database connection.", "error")
            return pd.DataFrame()
        try:
            with self.engine.connect() as connection:
                return pd.read_sql_query(sql=text(query), con=connection, params=params)
        except Exception as e:
            emit_agent_message(self.name, f"Query failed: {e}", "error")
            return pd.DataFrame()

    def get_patient_admissions(self, subject_id: int) -> Dict[str, Any]:
        """Fetch patient admission records"""
        query = "SELECT hadm_id, admittime, dischtime, admission_type, admission_location FROM admissions WHERE subject_id = :subject_id ORDER BY admittime DESC LIMIT 5"
        df = self._execute_query(query, {'subject_id': subject_id})
        return {"admissions": df.to_dict('records')} if not df.empty else {}

    def get_patient_demographics(self, subject_id: int) -> Dict[str, Any]:
        """Fetch patient demographics"""
        query = "SELECT gender, anchor_age, anchor_year FROM patients WHERE subject_id = :subject_id"
        df = self._execute_query(query, {'subject_id': subject_id})
        return {"demographics": df.to_dict('records')[0]} if not df.empty else {}

    def get_patient_diagnoses(self, hadm_id: int) -> Dict[str, Any]:
        """Fetch diagnoses for a specific admission"""
        query = """
        SELECT d.long_title 
        FROM diagnoses_icd di 
        JOIN d_icd_diagnoses d ON di.icd_code = d.icd_code AND di.icd_version = d.icd_version
        WHERE di.hadm_id = :hadm_id ORDER BY di.seq_num
        """
        df = self._execute_query(query, {'hadm_id': hadm_id})
        return {"diagnoses": df['long_title'].tolist()} if not df.empty else {}

    def get_patient_summary(self, subject_id: int) -> Dict[str, Any]:
        """Get comprehensive patient summary"""
        emit_agent_message(self.name, f"Fetching summary for patient ID: {subject_id}", "info")
        demographics = self.get_patient_demographics(subject_id)
        admissions_data = self.get_patient_admissions(subject_id)
        
        if not admissions_data.get("admissions"):
            return {"error": "No admission records found for this patient."}

        # Get diagnoses for the most recent admission
        most_recent_admission_id = admissions_data["admissions"][0]['hadm_id']
        diagnoses = self.get_patient_diagnoses(most_recent_admission_id)
        
        summary = {
            **demographics,
            "admissions": admissions_data["admissions"],
            "recent_diagnoses": diagnoses.get("diagnoses", [])
        }
        emit_agent_message(self.name, f"Successfully compiled summary for patient ID: {subject_id}", "success")
        return summary