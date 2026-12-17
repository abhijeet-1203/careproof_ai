from sqlalchemy import (Column, Integer, String, Float, Boolean, Text, DateTime, Date, ForeignKey, JSON)
from sqlalchemy.orm import relationship
from .database import Base
from .security import utcnow


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    email = Column(String(200), unique=True, nullable=False, index=True)
    name = Column(String(120), nullable=False)
    role = Column(String(30), nullable=False, default="nurse")
    password_hash = Column(String(300), nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=utcnow)


class Patient(Base):
    __tablename__ = "patients"
    id = Column(Integer, primary_key=True)
    code = Column(String(20), unique=True, nullable=False, index=True)
    name = Column(String(160), nullable=False)
    age = Column(Integer)
    gender = Column(String(20))
    medical_history = Column(Text)
    conditions = Column(JSON, default=list)
    assigned_nurse_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    assigned_caregiver_id = Column(Integer, ForeignKey("caregivers.id"), nullable=True)
    start_date = Column(Date)
    care_plan = Column(Text)
    required_equipment = Column(JSON, default=list)
    monitoring_frequency = Column(String(20), default="q6h")  # q4h | q6h | q8h | daily
    readings_per_day = Column(Integer, default=4)
    baseline_vitals = Column(JSON, default=dict)
    monitoring_status = Column(String(20), default="monitored")  # monitored | paused | discharged
    is_active = Column(Boolean, default=True)
    tier = Column(String(20), default="average")  # synthetic performance tier used for demo data generation
    created_at = Column(DateTime, default=utcnow)


class VitalReading(Base):
    __tablename__ = "vital_readings"
    id = Column(Integer, primary_key=True)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False, index=True)
    recorded_at = Column(DateTime, nullable=False, index=True)
    received_at = Column(DateTime, nullable=False)
    hr = Column(Float)
    spo2 = Column(Float)
    sbp = Column(Float)
    dbp = Column(Float)
    temp = Column(Float)
    rr = Column(Float)
    glucose = Column(Float, nullable=True)
    source = Column(String(30), nullable=False, default="monitoring_record", index=True)
    is_simulated = Column(Boolean, default=True)
    device_id = Column(String(80), nullable=True)
    quality_status = Column(String(20), default="valid")  # valid | suspect | error
    quality_flags = Column(JSON, default=list)
    scenario = Column(String(40), default="normal")
    simulated_label = Column(Integer, nullable=True)


class Caregiver(Base):
    __tablename__ = "caregivers"
    id = Column(Integer, primary_key=True)
    code = Column(String(20), unique=True, nullable=False)
    name = Column(String(160), nullable=False)
    role = Column(String(30), default="caregiver")  # nurse | caregiver | physiotherapist
    qualifications = Column(JSON, default=list)
    experience_years = Column(Float, default=0)
    joined_date = Column(Date)
    status = Column(String(20), default="active")
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)


class CaregiverTraining(Base):
    __tablename__ = "caregiver_training"
    id = Column(Integer, primary_key=True)
    caregiver_id = Column(Integer, ForeignKey("caregivers.id"), nullable=False, index=True)
    title = Column(String(200), nullable=False)
    category = Column(String(60), nullable=False)
    completed_at = Column(Date)
    expires_at = Column(Date, nullable=True)


class CaregiverAssessment(Base):
    __tablename__ = "caregiver_assessments"
    id = Column(Integer, primary_key=True)
    caregiver_id = Column(Integer, ForeignKey("caregivers.id"), nullable=False, index=True)
    category = Column(String(60), nullable=False)
    method = Column(String(30), nullable=False)  # theory_quiz | practical_assessment
    score = Column(Float, nullable=False)
    assessor_name = Column(String(120), nullable=True)
    assessor_qualification = Column(String(160), nullable=True)
    is_validated = Column(Boolean, default=False)
    assessed_at = Column(DateTime, default=utcnow)
    expires_at = Column(Date, nullable=True)


class Equipment(Base):
    __tablename__ = "equipment"
    id = Column(Integer, primary_key=True)
    code = Column(String(24), unique=True, nullable=False)
    name = Column(String(160), nullable=False)
    category = Column(String(60), nullable=False)
    manufacturer = Column(String(120))
    model = Column(String(120))
    serial_number = Column(String(120))
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=True, index=True)
    purchase_date = Column(Date)
    install_date = Column(Date)
    last_inspection = Column(Date, nullable=True)
    calibration_date = Column(Date, nullable=True)
    calibration_due = Column(Date, nullable=True)
    next_maintenance = Column(Date, nullable=True)
    warranty_end = Column(Date, nullable=True)
    condition = Column(String(20), default="good")
    status = Column(String(30), default="operational")
    last_functional_check = Column(Date, nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow)


class EquipmentService(Base):
    __tablename__ = "equipment_services"
    id = Column(Integer, primary_key=True)
    equipment_id = Column(Integer, ForeignKey("equipment.id"), nullable=False, index=True)
    service_type = Column(String(30), nullable=False)  # calibration|preventive_maintenance|inspection|fault_report|replacement|retirement
    performed_at = Column(DateTime, default=utcnow)
    performed_by = Column(String(120))
    outcome = Column(String(20), default="passed")  # passed | failed | resolved | open
    notes = Column(Text)
    verified = Column(Boolean, default=True)


class CareProcessRecord(Base):
    __tablename__ = "care_process_records"
    id = Column(Integer, primary_key=True)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False, index=True)
    caregiver_id = Column(Integer, ForeignKey("caregivers.id"), nullable=True)
    recorded_at = Column(DateTime, default=utcnow, index=True)
    patient_id_verified = Column(Boolean, default=True)
    infection_prevention_followed = Column(Boolean, default=True)
    med_admin_documented = Column(Boolean, nullable=True)
    emergency_kit_checked = Column(Boolean, default=True)
    safety_checklist_pct = Column(Float, default=100.0)
    documentation_complete = Column(Boolean, default=True)
    source = Column(String(30), default="monitoring_record")


class Incident(Base):
    __tablename__ = "incidents"
    id = Column(Integer, primary_key=True)
    code = Column(String(24), unique=True, nullable=False)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=True, index=True)
    category = Column(String(50), nullable=False)
    occurred_at = Column(DateTime, nullable=False)
    severity = Column(String(20), default="medium")
    description = Column(Text)
    reported_by = Column(String(160))
    action_taken = Column(Text)
    escalation_status = Column(String(30), default="open")  # open|acknowledged|escalated|under_investigation|resolved|closed
    resolution = Column(Text, nullable=True)
    root_cause = Column(Text, nullable=True)
    preventive_action = Column(Text, nullable=True)
    closed_by = Column(String(160), nullable=True)
    closed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow)


class Alert(Base):
    __tablename__ = "alerts"
    id = Column(Integer, primary_key=True)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False, index=True)
    reading_id = Column(Integer, ForeignKey("vital_readings.id"), nullable=True)
    level = Column(String(30), nullable=False)  # informational|review_required|urgent_escalation
    title = Column(String(240), nullable=False)
    reason = Column(Text, nullable=False)
    data_used = Column(JSON, default=dict)
    status = Column(String(20), default="open")  # open|acknowledged|resolved
    acknowledged_by = Column(String(160), nullable=True)
    acknowledged_at = Column(DateTime, nullable=True)
    resolved_by = Column(String(160), nullable=True)
    resolved_at = Column(DateTime, nullable=True)
    resolution_note = Column(Text, nullable=True)
    source = Column(String(30), default="rule_engine")
    created_at = Column(DateTime, default=utcnow)


class RiskAssessment(Base):
    __tablename__ = "risk_assessments"
    id = Column(Integer, primary_key=True)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False, index=True)
    assessed_at = Column(DateTime, default=utcnow, index=True)
    risk_level = Column(String(20), nullable=False)  # normal | review | urgent
    risk_score = Column(Float)
    class_probabilities = Column(JSON, default=dict)
    anomaly_score = Column(Float, nullable=True)
    is_anomaly = Column(Boolean, default=False)
    anomaly_count = Column(Integer, default=0)
    trend_direction = Column(String(20), default="stable")
    trend_details = Column(JSON, default=dict)
    missingness = Column(JSON, default=dict)
    top_factors = Column(JSON, default=list)
    window_start = Column(DateTime, nullable=True)
    window_end = Column(DateTime, nullable=True)
    data_source = Column(String(40), default="monitoring_record")
    model_version = Column(String(20), default="1.0.0")
    is_simulated = Column(Boolean, default=True)


class CareProofPillar(Base):
    __tablename__ = "careproof_pillars"
    id = Column(Integer, primary_key=True)
    code = Column(String(20), unique=True, nullable=False)
    name = Column(String(120), nullable=False)
    weight = Column(Float, default=20.0)
    description = Column(Text)
    sort_order = Column(Integer, default=0)


class CareProofIndicator(Base):
    __tablename__ = "careproof_indicators"
    id = Column(Integer, primary_key=True)
    pillar = Column(String(20), nullable=False)
    code = Column(String(20), unique=True, nullable=False)
    name = Column(String(200), nullable=False)
    description = Column(Text)
    weight = Column(Float, default=5.0)
    orientation = Column(String(12), default="positive")  # positive | negative
    critical = Column(Boolean, default=False)
    required_performance = Column(Float, default=1.0)
    unit = Column(String(60), default="ratio")
    active = Column(Boolean, default=True)


class CareProofAssessment(Base):
    __tablename__ = "careproof_assessments"
    id = Column(Integer, primary_key=True)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False, index=True)
    assessed_at = Column(DateTime, default=utcnow, index=True)
    period_start = Column(Date, nullable=True)
    period_end = Column(Date, nullable=True)
    total_score = Column(Float)
    max_score = Column(Float, default=100.0)
    pillar_scores = Column(JSON, default=list)
    indicator_scores = Column(JSON, default=list)
    evidence_completeness = Column(Float, default=0.0)
    critical_failures = Column(JSON, default=list)
    gate_status = Column(String(20), default="pass")  # pass | blocked
    score_band = Column(String(120))
    recommendations = Column(JSON, default=list)
    methodology_version = Column(String(60))
    data_source = Column(String(40), default="monitoring_record")
    created_by = Column(String(160), nullable=True)


class OutcomeRecord(Base):
    __tablename__ = "outcome_records"
    id = Column(Integer, primary_key=True)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False, index=True)
    period_start = Column(Date)
    period_end = Column(Date)
    satisfaction = Column(Float)  # 0-10
    adverse_events = Column(Integer, default=0)
    unplanned_transfers = Column(Integer, default=0)
    readmissions = Column(Integer, default=0)
    care_plan_adherence_pct = Column(Float, default=100.0)
    continuity_notes = Column(Text, nullable=True)
    recorded_at = Column(DateTime, default=utcnow)


class ResearchEvidence(Base):
    __tablename__ = "research_evidence"
    id = Column(Integer, primary_key=True)
    ref_code = Column(String(20), unique=True, nullable=False)
    title = Column(String(400), nullable=False)
    authors = Column(String(400))
    year = Column(Integer)
    journal_or_org = Column(String(300))
    doi_or_url = Column(Text)
    category = Column(String(60))
    key_findings = Column(Text)
    limitations = Column(Text)
    relevance = Column(Text)
    verified = Column(Boolean, default=True)
    created_at = Column(DateTime, default=utcnow)


class ResearchProtocol(Base):
    __tablename__ = "research_protocol"
    id = Column(Integer, primary_key=True)
    sections = Column(JSON, default=dict)
    status = Column(String(30), default="proposed")
    updated_at = Column(DateTime, default=utcnow)
    updated_by = Column(String(160), nullable=True)


class DeviceConfig(Base):
    __tablename__ = "device_configs"
    id = Column(Integer, primary_key=True)
    provider = Column(String(30), nullable=False)  # mock | rest_api | mqtt | webhook
    name = Column(String(160), nullable=False)
    endpoint = Column(String(400), nullable=True)
    auth_type = Column(String(30), default="none")  # none | api_key | bearer
    auth_secret_masked = Column(String(40), nullable=True)
    device_identifier = Column(String(120), nullable=True)
    patient_mapping = Column(JSON, default=dict)
    refresh_interval_s = Column(Integer, default=30)
    supported_params = Column(JSON, default=list)
    status = Column(String(30), default="not_configured")  # mock_ready | configured | not_configured | disconnected | error
    status_note = Column(Text, nullable=True)
    last_connected_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow)


class ReportRecord(Base):
    __tablename__ = "reports"
    id = Column(Integer, primary_key=True)
    report_id = Column(String(30), unique=True, nullable=False)
    report_type = Column(String(60), nullable=False)
    format = Column(String(10), nullable=False)
    title = Column(String(300), nullable=False)
    patient_id = Column(Integer, nullable=True)
    file_path = Column(String(500), nullable=False)
    generated_at = Column(DateTime, default=utcnow)
    generated_by = Column(String(160))
    dataset_type = Column(String(60), default="synthetic")
    params = Column(JSON, default=dict)
    size_bytes = Column(Integer, default=0)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True)
    at = Column(DateTime, default=utcnow, index=True)
    user_email = Column(String(200))
    user_role = Column(String(30))
    action = Column(String(80), nullable=False)
    entity = Column(String(60))
    entity_id = Column(String(60))
    detail = Column(Text)
    ip_address = Column(String(64))


class SystemSetting(Base):
    __tablename__ = "system_settings"
    key = Column(String(80), primary_key=True)
    value = Column(JSON)
    updated_at = Column(DateTime, default=utcnow)
    updated_by = Column(String(160), nullable=True)
