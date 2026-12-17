from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, field_validator


class LoginRequest(BaseModel):
    email: str
    password: str


class UserCreate(BaseModel):
    email: str = Field(min_length=5, max_length=200)
    name: str = Field(min_length=2, max_length=120)
    role: str
    password: str = Field(min_length=6, max_length=128)

    @field_validator("role")
    @classmethod
    def valid_role(cls, v):
        if v not in ["admin", "doctor", "nurse", "caregiver", "researcher"]:
            raise ValueError("invalid role")
        return v


class UserUpdate(BaseModel):
    name: Optional[str] = None
    role: Optional[str] = None
    is_active: Optional[bool] = None
    password: Optional[str] = None


class PatientCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    age: int = Field(ge=0, le=120)
    gender: Optional[str] = None
    medical_history: Optional[str] = ""
    conditions: List[str] = []
    assigned_nurse_id: Optional[int] = None
    assigned_caregiver_id: Optional[int] = None
    start_date: Optional[str] = None
    care_plan: Optional[str] = ""
    required_equipment: List[str] = []
    monitoring_frequency: str = "q6h"
    baseline_vitals: Dict[str, Any] = {}
    monitoring_status: str = "monitored"


class PatientUpdate(BaseModel):
    name: Optional[str] = None
    age: Optional[int] = None
    gender: Optional[str] = None
    medical_history: Optional[str] = None
    conditions: Optional[List[str]] = None
    assigned_nurse_id: Optional[int] = None
    assigned_caregiver_id: Optional[int] = None
    care_plan: Optional[str] = None
    required_equipment: Optional[List[str]] = None
    monitoring_frequency: Optional[str] = None
    baseline_vitals: Optional[Dict[str, Any]] = None
    monitoring_status: Optional[str] = None
    is_active: Optional[bool] = None


class ReadingCreate(BaseModel):
    patient_id: int
    recorded_at: Optional[str] = None
    hr: Optional[float] = Field(default=None, ge=20, le=260)
    spo2: Optional[float] = Field(default=None, ge=30, le=100)
    sbp: Optional[float] = Field(default=None, ge=40, le=300)
    dbp: Optional[float] = Field(default=None, ge=20, le=200)
    temp: Optional[float] = Field(default=None, ge=30, le=45)
    rr: Optional[float] = Field(default=None, ge=4, le=70)
    glucose: Optional[float] = Field(default=None, ge=20, le=800)
    source: str = "manual"
    device_id: Optional[str] = None


class CareRecordCreate(BaseModel):
    patient_id: int
    patient_id_verified: bool = True
    infection_prevention_followed: bool = True
    med_admin_documented: Optional[bool] = None
    emergency_kit_checked: bool = True
    safety_checklist_pct: float = Field(default=100, ge=0, le=100)
    documentation_complete: bool = True


class CaregiverCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    role: str = "caregiver"
    qualifications: List[Dict[str, Any]] = []
    experience_years: float = 0
    status: str = "active"


class CaregiverUpdate(BaseModel):
    name: Optional[str] = None
    role: Optional[str] = None
    qualifications: Optional[List[Dict[str, Any]]] = None
    experience_years: Optional[float] = None
    status: Optional[str] = None


class CaregiverAssessmentCreate(BaseModel):
    category: str
    method: str  # theory_quiz | practical_assessment
    score: float = Field(ge=0, le=100)
    assessor_name: Optional[str] = None
    assessor_qualification: Optional[str] = None
    is_validated: bool = False
    expires_at: Optional[str] = None


class EquipmentCreate(BaseModel):
    name: str
    category: str
    manufacturer: Optional[str] = None
    model: Optional[str] = None
    serial_number: Optional[str] = None
    patient_id: Optional[int] = None
    purchase_date: Optional[str] = None
    install_date: Optional[str] = None
    calibration_due: Optional[str] = None
    next_maintenance: Optional[str] = None
    warranty_end: Optional[str] = None
    condition: str = "good"
    status: str = "operational"
    notes: Optional[str] = None


class EquipmentUpdate(BaseModel):
    name: Optional[str] = None
    category: Optional[str] = None
    manufacturer: Optional[str] = None
    model: Optional[str] = None
    serial_number: Optional[str] = None
    patient_id: Optional[int] = None
    condition: Optional[str] = None
    status: Optional[str] = None
    calibration_due: Optional[str] = None
    next_maintenance: Optional[str] = None
    notes: Optional[str] = None


class EquipmentServiceCreate(BaseModel):
    service_type: str
    performed_by: Optional[str] = None
    outcome: str = "passed"
    notes: Optional[str] = None


class IncidentCreate(BaseModel):
    patient_id: Optional[int] = None
    category: str
    occurred_at: Optional[str] = None
    severity: str = "medium"
    description: str = Field(min_length=3)
    reported_by: Optional[str] = None
    action_taken: Optional[str] = None


class IncidentUpdate(BaseModel):
    escalation_status: Optional[str] = None
    action_taken: Optional[str] = None
    resolution: Optional[str] = None
    root_cause: Optional[str] = None
    preventive_action: Optional[str] = None
    severity: Optional[str] = None


class CareProofConfigUpdate(BaseModel):
    pillars: Optional[List[Dict[str, Any]]] = None
    indicators: Optional[List[Dict[str, Any]]] = None


class EvidenceCreate(BaseModel):
    title: str
    authors: Optional[str] = None
    year: Optional[int] = None
    journal_or_org: Optional[str] = None
    doi_or_url: Optional[str] = None
    category: Optional[str] = None
    key_findings: Optional[str] = None
    limitations: Optional[str] = None
    relevance: Optional[str] = None


class ProtocolUpdate(BaseModel):
    sections: Dict[str, Any]
    status: Optional[str] = "proposed"


class DeviceCreate(BaseModel):
    provider: str = "mock"
    name: str
    endpoint: Optional[str] = None
    auth_type: str = "none"
    auth_secret: Optional[str] = None
    device_identifier: Optional[str] = None
    patient_mapping: Dict[str, Any] = {}
    refresh_interval_s: int = 30
    supported_params: List[str] = []


class DeviceUpdate(BaseModel):
    name: Optional[str] = None
    endpoint: Optional[str] = None
    auth_type: Optional[str] = None
    auth_secret: Optional[str] = None
    device_identifier: Optional[str] = None
    patient_mapping: Optional[Dict[str, Any]] = None
    refresh_interval_s: Optional[int] = None
    supported_params: Optional[List[str]] = None


class ReportCreate(BaseModel):
    report_type: str
    format: str = "pdf"
    patient_id: Optional[int] = None
    params: Dict[str, Any] = {}


class SettingsUpdate(BaseModel):
    early_warning: Optional[Dict[str, Any]] = None


class SimulatorStart(BaseModel):
    scenario: str = "mixed"  # normal | mixed | deterioration | outage
    interval_s: float = 3.0
    patient_ids: Optional[List[int]] = None


class SimulatorInject(BaseModel):
    patient_id: int
    event: str  # abnormal | sudden_change | missing | delayed | disconnect | recovery


class OutcomeCreate(BaseModel):
    patient_id: int
    satisfaction: float = Field(ge=0, le=10)
    adverse_events: int = Field(ge=0, default=0)
    unplanned_transfers: int = Field(ge=0, default=0)
    readmissions: int = Field(ge=0, default=0)
    care_plan_adherence_pct: float = Field(ge=0, le=100)
    continuity_notes: Optional[str] = None


class AlertAck(BaseModel):
    note: Optional[str] = None
