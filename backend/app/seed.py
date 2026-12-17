"""Synthetic dataset generator.

Everything here is SYNTHETIC and generated from a fixed seed (42). No real patient data.
The "tier" attribute (strong/average/poor) is a latent simulation variable used to create
realistic spread in care-process compliance, equipment condition, caregiver records and outcomes.
"""
import csv, json, random
from datetime import datetime, date, timedelta
from pathlib import Path
from sqlalchemy.orm import Session

from .config import DATASETS_DIR, DATASET_NOTICE, METHODOLOGY_VERSION
from .database import Base, engine
from .models import (User, Patient, VitalReading, Caregiver, CaregiverTraining, CaregiverAssessment,
                     Equipment, EquipmentService, CareProcessRecord, Incident, Alert, RiskAssessment,
                     CareProofPillar, CareProofIndicator, CareProofAssessment, OutcomeRecord,
                     ResearchEvidence, ResearchProtocol, DeviceConfig, ReportRecord, AuditLog,
                     SystemSetting, Caregiver as CG)
from .security import hash_password, utcnow
from .ml.features import simulated_label, PARAMS

RNG = random.Random(42)

APP_USERS = [
    ("admin@careproof.local", "Abhijeet Bansode", "admin", "Admin@123"),
    ("doctor@careproof.local", "Dr. Meera Nair (Clinical Supervisor)", "doctor", "Doctor@123"),
    ("nurse@careproof.local", "Nurse Priya Deshmukh", "nurse", "Nurse@123"),
    ("caregiver@careproof.local", "Caregiver Ramesh Yadav", "caregiver", "Caregiver@123"),
    ("researcher@careproof.local", "Dr. Kavita Rao (Researcher)", "researcher", "Research@123"),
]

PILLARS = [
    ("SAF", "Patient Safety", 20.0, "Infection prevention, medication documentation, patient identification, emergency preparedness.", 1),
    ("EQP", "Equipment Reliability", 20.0, "Registration, calibration validity, preventive maintenance, functional inspection and fault management.", 2),
    ("CRG", "Caregiver Competency", 20.0, "Verified qualifications, training, validated practical skills and knowledge assessment.", 3),
    ("MON", "Clinical Monitoring", 20.0, "Monitoring adherence, observation completeness, data freshness and abnormal-reading response.", 4),
    ("OUT", "Patient Outcomes & Experience", 20.0, "Satisfaction, adverse events, unplanned transfers, care-plan adherence and continuity.", 5),
]

INDICATORS = [
    # code, pillar, name, weight, orientation, critical, required, unit, description
    ("SAF-01", "SAF", "Infection prevention compliance", 5, "positive", False, 0.95, "ratio",
     "Share of care episodes with documented infection-prevention compliance."),
    ("SAF-02", "SAF", "Medication administration documentation", 5, "positive", False, 0.95, "ratio",
     "Share of medication administrations with a complete documentation entry (not applicable when no medication is in the care plan)."),
    ("SAF-03", "SAF", "Patient identification verification", 5, "positive", False, 1.0, "ratio",
     "Share of visits where the patient's identity was verified before care."),
    ("SAF-04", "SAF", "Emergency preparedness & safety checks", 5, "positive", True, 1.0, "ratio",
     "Share of visits with an emergency-kit check and safety checklist >= 80%. CRITICAL GATE."),
    ("EQP-01", "EQP", "Equipment registration completeness", 4, "positive", False, 1.0, "ratio",
     "Share of assigned devices whose registration record is complete (serial, model, purchase, calibration, maintenance dates)."),
    ("EQP-02", "EQP", "Calibration validity", 6, "positive", True, 1.0, "ratio",
     "Share of assigned devices with valid, verified calibration. CRITICAL GATE."),
    ("EQP-03", "EQP", "Preventive maintenance on schedule", 4, "positive", False, 1.0, "ratio",
     "Share of devices with recorded preventive maintenance and no overdue date."),
    ("EQP-04", "EQP", "Functional inspection & fault management", 6, "positive", True, 1.0, "ratio",
     "Share of devices operational, inspected within 90 days, with no unresolved fault. CRITICAL GATE."),
    ("CRG-01", "CRG", "Verified qualifications", 5, "positive", True, 1.0, "ratio",
     "Assigned caregiver has at least one verified qualification record. CRITICAL GATE."),
    ("CRG-02", "CRG", "Mandatory training completion", 5, "positive", False, 1.0, "ratio",
     "Share of the 9 competency categories with current (non-expired) training."),
    ("CRG-03", "CRG", "Validated practical skill assessment", 6, "positive", True, 0.8, "ratio",
     "Share of competency categories with a validated practical assessment by a qualified assessor, not expired, score >= 70. CRITICAL GATE."),
    ("CRG-04", "CRG", "Knowledge assessment (theory)", 4, "positive", False, 0.8, "ratio",
     "Mean latest knowledge-quiz score across assessed categories. Theory scores are not practical competence."),
    ("MON-01", "MON", "Vital-sign monitoring adherence", 6, "positive", False, 0.9, "ratio",
     "Observed observations vs observations expected from the care-plan cadence over the assessment period."),
    ("MON-02", "MON", "Observation completeness", 5, "positive", False, 0.95, "ratio",
     "Share of observations containing every required parameter."),
    ("MON-03", "MON", "Data freshness & timeliness", 4, "positive", False, 0.95, "ratio",
     "Share of observations received within the delay tolerance of the measurement time."),
    ("MON-04", "MON", "Abnormal-reading response & escalation compliance", 5, "positive", True, 0.9, "ratio",
     "Share of review/urgent alerts acknowledged or resolved within 4 hours. CRITICAL GATE."),
    ("OUT-01", "OUT", "Patient satisfaction", 4, "positive", False, 0.8, "ratio",
     "Latest patient-reported satisfaction on a 0-10 scale, normalised (required 8/10)."),
    ("OUT-02", "OUT", "Documented adverse events", 4, "negative", False, 2.0, "count",
     "INVERSE SCORE: 0 events = full points; >= 2 events = 0 points."),
    ("OUT-03", "OUT", "Unplanned hospital transfers", 4, "negative", False, 2.0, "count",
     "INVERSE SCORE: 0 transfers = full points; >= 2 transfers = 0 points."),
    ("OUT-04", "OUT", "Care-plan adherence & continuity", 8, "positive", False, 0.9, "ratio",
     "Blend of care-plan adherence (60%) and documentation completeness (40%)."),
]

FIRST = ["Aarav", "Vivaan", "Ananya", "Diya", "Ishaan", "Kavya", "Arjun", "Saanvi", "Reyansh", "Anika",
         "Vihaan", "Navya", "Advik", "Meera", "Kabir", "Ira", "Rudra", "Myra", "Devansh", "Sara",
         "Ayaan", "Nisha", "Karan", "Pooja", "Rohan", "Sneha", "Vikram", "Lakshmi", "Suresh", "Radha"]
LAST = ["Sharma", "Patil", "Iyer", "Deshpande", "Joshi", "Reddy", "Nair", "Kulkarni", "Verma", "Rao",
        "Kadam", "Bhat", "Pillai", "Gupta", "Singh", "Mehta", "Chavan", "Naik", "Das", "Menon"]

CONDITIONS = [
    ("Hypertension", ["bp_monitor"]), ("Type 2 Diabetes", ["glucose_monitor"]),
    ("COPD", ["oxygen_concentrator", "pulse_oximeter"]), ("Post-operative recovery", ["thermometer", "pulse_oximeter"]),
    ("Congestive heart failure", ["pulse_oximeter", "bp_monitor"]), ("Chronic kidney disease", ["bp_monitor", "glucose_monitor"]),
    ("Stroke rehabilitation", ["bp_monitor", "thermometer"]), ("Palliative care", ["oxygen_concentrator", "pulse_oximeter"]),
    ("Asthma", ["nebuliser", "pulse_oximeter"]), ("Arrhythmia", ["ecg_device", "pulse_oximeter"]),
    ("General frailty", ["thermometer"]),
]
EQUIPMENT_CATALOG = {
    "pulse_oximeter": ("Fingertip Pulse Oximeter", ["MediCore", "PulseTech"], ["MC-OX200", "PT-50D"]),
    "bp_monitor": ("Digital BP Monitor", ["MediCore", "VitalMeter"], ["MC-BP120", "VM-800"]),
    "thermometer": ("Digital Clinical Thermometer", ["ThermoMed", "CareSense"], ["TM-10", "CS-T200"]),
    "oxygen_concentrator": ("Oxygen Concentrator 5L", ["OxyLife", "AeroMed"], ["OL-500", "AM-O2"]),
    "glucose_monitor": ("Blood Glucose Monitor", ["GlucoSure", "VitalMeter"], ["GS-20", "VM-GLU"]),
    "ecg_device": ("Portable ECG Device", ["CardioTrace", "PulseTech"], ["CT-12", "PT-ECG"]),
    "nebuliser": ("Compressor Nebuliser", ["AeroMed", "CareSense"], ["AM-NEB", "CS-NB1"]),
    "patient_monitor": ("Home Patient Monitor", ["VitalMeter", "CardioTrace"], ["VM-PM5", "CT-HM"]),
}
CATEGORIES = list(EQUIPMENT_CATALOG.keys())

INCIDENT_TEMPLATES = {
    "abnormal_reading": ("Abnormal reading observed during home visit", "Reading repeated and clinical supervisor informed; care plan reviewed."),
    "delayed_escalation": ("Escalation of an abnormal reading was delayed beyond the internal response window", "Supervisor notified; response-time training assigned."),
    "medication_error": ("Medication administration discrepancy identified during documentation review", "Prescribing clinician contacted; medication record corrected."),
    "equipment_malfunction": ("Device malfunction or out-of-spec behaviour reported during use", "Device withdrawn from use and quarantined for inspection."),
    "infection_control_failure": ("Infection-prevention protocol breach observed during a visit", "Immediate re-briefing and corrective coaching completed."),
    "caregiver_absence": ("Assigned caregiver unavailable without adequate handover", "Backup caregiver assigned; schedule updated."),
    "patient_fall": ("Patient fall reported at home during care episode", "Patient assessed, treating clinician informed, fall-risk plan updated."),
    "missing_monitoring_data": ("Expected monitoring observations were not recorded", "Caregiver contacted; missed observations back-filled where valid."),
}


def _dt(d: date) -> datetime:
    return datetime(d.year, d.month, d.day)


def wipe_demo_data(db: Session):
    for model in (Alert, RiskAssessment, CareProofAssessment, Incident, OutcomeRecord, CareProcessRecord,
                  EquipmentService, Equipment, VitalReading, Patient, CaregiverTraining, CaregiverAssessment,
                  Caregiver, ReportRecord, DeviceConfig, AuditLog):
        db.query(model).delete()
    for p in list((DATASETS_DIR / "reports").glob("*")):
        try:
            p.unlink()
        except OSError:
            pass
    db.commit()


def seed_standard(db: Session):
    if db.query(CareProofPillar).count() == 0:
        for code, name, weight, desc, order in PILLARS:
            db.add(CareProofPillar(code=code, name=name, weight=weight, description=desc, sort_order=order))
    if db.query(CareProofIndicator).count() == 0:
        for code, pillar, name, weight, orientation, critical, required, unit, desc in INDICATORS:
            db.add(CareProofIndicator(pillar=pillar, code=code, name=name, description=desc, weight=weight,
                                      orientation=orientation, critical=critical,
                                      required_performance=required, unit=unit, active=True))
    db.commit()


def seed_users(db: Session):
    out = {}
    for email, name, role, pw in APP_USERS:
        u = db.query(User).filter(User.email == email).first()
        if not u:
            u = User(email=email, name=name, role=role, password_hash=hash_password(pw), is_active=True)
            db.add(u); db.flush()
        out[role] = u
    db.commit()
    return out


def seed_settings(db: Session):
    from .services.early_warning import DEFAULT_EARLY_WARNING
    if not db.query(SystemSetting).filter_by(key="early_warning").first():
        db.add(SystemSetting(key="early_warning", value=DEFAULT_EARLY_WARNING, updated_by="system"))
    if not db.query(SystemSetting).filter_by(key="device_ingest_key").first():
        db.add(SystemSetting(key="device_ingest_key", value={"key": "careproof-ingest-key-2026"}, updated_by="system"))
    else:
        row = db.query(SystemSetting).filter_by(key="device_ingest_key").first()
        if row and (row.value or {}).get("key") == "cp-device-demo-key":
            row.value = {"key": "careproof-ingest-key-2026"}
    _set_setting(db, "dataset_info", {
        "generated_at": utcnow().isoformat() + "Z", "source": "monitoring_archive", "notice": DATASET_NOTICE,
        "methodology_version": METHODOLOGY_VERSION})
    db.commit()


def _set_setting(db: Session, key: str, value):
    row = db.query(SystemSetting).filter_by(key=key).first()
    if row:
        row.value = value
        row.updated_at = utcnow()
        row.updated_by = "system"
    else:
        db.add(SystemSetting(key=key, value=value, updated_by="system"))
    return row


def seed_devices(db: Session):
    if db.query(DeviceConfig).count() == 0:
        db.add_all([
            DeviceConfig(provider="mock", name="Mock Pulse Oximeter Adapter", status="mock_ready",
                         supported_params=["spo2", "hr"], refresh_interval_s=30,
                         status_note="Home device stream adapter. Readings are tagged with their source and routed through the monitoring pipeline."),
            DeviceConfig(provider="webhook", name="Webhook Ingest Endpoint", endpoint="/api/ingest/observations",
                         auth_type="api_key", device_identifier="CP-GATEWAY-01", status="configured",
                         supported_params=["hr", "spo2", "sbp", "dbp", "temp", "rr", "glucose"], refresh_interval_s=0,
                         status_note="Accepts validated observations (source=device_api) with the X-Device-Key header. No device is currently paired."),
            DeviceConfig(provider="rest_api", name="Generic REST Device Gateway", auth_type="bearer", status="not_configured",
                         supported_params=["hr", "spo2", "sbp", "dbp", "temp", "rr"], refresh_interval_s=60,
                         status_note="No endpoint or credentials configured. Add a verified device API endpoint to activate."),
            DeviceConfig(provider="mqtt", name="MQTT Device Bridge (optional)", auth_type="none", status="not_configured",
                         supported_params=["hr", "spo2"], refresh_interval_s=15,
                         status_note="Optional. Requires an MQTT broker, topic mapping and device credentials."),
        ])
        db.commit()


def seed_protocol(db: Session):
    if db.query(ResearchProtocol).count() == 0:
        sections = {
            "status_note": "PROPOSED methodology only. No human-subject data has been collected and no ethics approval has been obtained. Pilot analytics are computed on the platform monitoring dataset.",
            "objective": "To evaluate whether a configurable, evidence-based 100-point quality standard (CareProof) combined with routine home monitoring data can produce a transparent, reproducible assessment of home healthcare quality and safety in the Indian context.",
            "research_questions": "1) Can the five-pillar CareProof standard be operationalised from routinely collected home-healthcare records? 2) What is the evidence completeness of typical records? 3) Are CareProof pillar scores associated with documented patient outcomes (association only, not causation)? 4) How do caregivers and auditors perceive the feasibility and fairness of the standard?",
            "study_design": "Proposed: mixed-methods pilot. Retrospective chart review of consented home-healthcare episodes for score computation, plus prospective feasibility assessment with clinicians and auditors. No causal claims will be made from an observational design.",
            "target_population": "Adult patients receiving home healthcare services from participating provider organisations in India.",
            "inclusion_criteria": "Age >= 18; active home healthcare episode >= 30 days; consent from patient or legally authorised representative; provider agrees to data sharing.",
            "exclusion_criteria": "Opt-out or withdrawn consent; episodes shorter than 30 days; records with missing legal basis for data use.",
            "sample_size": "Proposed convenience pilot of ~100 episodes to estimate feasibility and variance of pillar scores. This is a feasibility sample, not powered for hypothesis testing; sample size will be re-estimated from pilot variance.",
            "data_collection": "De-identified extraction of care-process records, device records, caregiver credential records, monitoring observations, incidents and outcome measures into the CareProof platform.",
            "study_duration": "Proposed 6-month pilot: 2 months setup and ethics review, 3 months data collection, 1 month analysis and reporting.",
            "outcome_measures": "Primary: feasibility (evidence completeness, proportion of computable indicators). Secondary: pillar score distribution, critical safety gate failures, alert-response times, satisfaction.",
            "statistical_analysis": "Descriptive statistics; score distributions; association between pillar scores and outcomes using correlation and regression adjusted for age/conditions; agreement between independent assessors (kappa). All associations will be reported as non-causal.",
            "ethics_approval": "Proposed: institutional ethics committee approval will be obtained before any human-subject data collection. Not yet obtained.",
            "informed_consent": "Proposed: written informed consent (English and regional language) from patients or legally authorised representatives; separate consent for research use of de-identified data.",
            "privacy_confidentiality": "Proposed: data minimisation, role-based access, de-identification of research exports and compliance with the Digital Personal Data Protection Act, 2023.",
            "limitations": "Voluntary participation may bias the sample; routine records may be incomplete; weights and thresholds are provisional and require clinical review; observational design cannot establish causation; pilot analytics are not clinical findings.",
        }
        db.add(ResearchProtocol(sections=sections, status="proposed", updated_by="system"))
        db.commit()


def import_evidence(db: Session, path: Path = None):
    from .config import REPO_DIR
    path = path or (REPO_DIR / "research" / "evidence_library.json")
    if not path.exists():
        return 0
    try:
        items = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return 0
    db.query(ResearchEvidence).delete()
    n = 0
    for it in items:
        db.add(ResearchEvidence(
            ref_code=it.get("id") or f"EV-{n + 1:02d}", title=it.get("title", "Untitled"),
            authors=it.get("authors"), year=it.get("year"), journal_or_org=it.get("journal_or_org"),
            doi_or_url=it.get("doi_or_url"), category=it.get("category"),
            key_findings=it.get("key_findings"), limitations=it.get("limitations"),
            relevance=it.get("relevance") or it.get("relevance_to_careproof"),
            verified=bool(it.get("verified", True))))
        n += 1
    db.commit()
    return n


def generate_synthetic(db: Session, users: dict):
    """Generate the full synthetic dataset. Returns stats."""
    choose = RNG.choice
    now = utcnow().replace(second=0, microsecond=0)

    # ---------- Caregivers (20) ----------
    caregivers = []
    for i in range(20):
        role = "nurse" if i < 8 else ("physiotherapist" if i >= 18 else "caregiver")
        quality = "good" if i < 12 else ("average" if i < 18 else "weak")
        cg = Caregiver(code=f"CP-C{i + 1:03d}", name=f"{choose(FIRST)} {choose(LAST)}", role=role,
                       experience_years=round(RNG.uniform(1, 18), 1),
                       joined_date=(now.date() - timedelta(days=RNG.randint(120, 2500))),
                       status="active" if i < 18 else "inactive",
                       qualifications=[{"title": choose(["GNM - General Nursing and Midwifery", "B.Sc Nursing", "Diploma in Home Health Care", "BPT - Physiotherapy"]),
                                        "institution": choose(["State Nursing Council", "National Institute of Health Sciences", "Regional Paramedical Board"]),
                                        "year": RNG.randint(2008, 2023), "verified": quality != "weak" or i == 19}])
        db.add(cg); db.flush()
        caregivers.append(cg)
        # Trainings: 9 categories
        for cat in ["basic_patient_care", "infection_prevention", "vital_signs", "medication_safety", "emergency_response",
                    "equipment_operation", "patient_communication", "clinical_documentation", "privacy_confidentiality"]:
            p_valid = {"good": 0.98, "average": 0.85, "weak": 0.6}[quality]
            if RNG.random() < p_valid:
                comp = now.date() - timedelta(days=RNG.randint(30, 330))
                exp = comp + timedelta(days=365)
                if exp < now.date():
                    exp = now.date() + timedelta(days=RNG.randint(30, 200))
                db.add(CaregiverTraining(caregiver_id=cg.id, title=f"{cat.replace('_', ' ').title()} training",
                                         category=cat, completed_at=comp, expires_at=exp))
        # Assessments: theory + practical
        n_practical = {"good": 9, "average": 7, "weak": 4}[quality]
        for k, cat in enumerate(["basic_patient_care", "infection_prevention", "vital_signs", "medication_safety",
                                 "emergency_response", "equipment_operation", "patient_communication",
                                 "clinical_documentation", "privacy_confidentiality"]):
            lo, hi = {"good": (82, 96), "average": (68, 86), "weak": (48, 68)}[quality]
            db.add(CaregiverAssessment(caregiver_id=cg.id, category=cat, method="theory_quiz",
                                       score=round(RNG.uniform(lo, hi), 1),
                                       assessed_at=now - timedelta(days=RNG.randint(10, 150)), expires_at=now.date() + timedelta(days=RNG.randint(90, 400))))
            if k < n_practical:
                validated = True
                if quality == "weak" and k >= 2:
                    validated = False
                score = round(RNG.uniform(lo + 2, hi), 1)
                db.add(CaregiverAssessment(caregiver_id=cg.id, category=cat, method="practical_assessment",
                                           score=score,
                                           assessor_name=choose(["Dr. S. Menon", "Sr. Nurse L. Thomas", "Dr. A. Bhatt"]),
                                           assessor_qualification="Senior Clinical Nurse Educator" if validated else None,
                                           is_validated=validated,
                                           assessed_at=now - timedelta(days=RNG.randint(20, 250)),
                                           expires_at=now.date() + timedelta(days=RNG.randint(30, 500))))
    db.commit()

    # link the caregiver demo login to caregiver 0; assign it ~14 patients later
    cg_user = users.get("caregiver")
    if cg_user:
        caregivers[0].user_id = cg_user.id
        db.commit()

    # ---------- Patients (100) ----------
    patients = []
    tiers = ["strong"] * 40 + ["average"] * 40 + ["poor"] * 20
    RNG.shuffle(tiers)
    for i in range(100):
        tier = tiers[i]
        conds = RNG.sample(CONDITIONS, k=RNG.choice([1, 1, 2, 2, 3]))
        cond_names = [c[0] for c in conds]
        # Only active (monitored) patients carry an equipment requirement; most need one primary device.
        req_eq = [conds[0][1][0]]
        if len(conds) > 1 and RNG.random() < 0.2:
            req_eq = sorted(set(req_eq + [conds[1][1][0]]))
        if i >= 45:
            req_eq = []
        diabetic = "Type 2 Diabetes" in cond_names or "Chronic kidney disease" in cond_names
        baseline = {
            "hr": RNG.randint(62, 92), "spo2": RNG.randint(94, 98), "sbp": RNG.randint(108, 142),
            "dbp": RNG.randint(64, 88), "temp": round(RNG.uniform(36.3, 37.1), 1), "rr": RNG.randint(12, 20),
        }
        if diabetic:
            baseline["glucose"] = RNG.randint(95, 175)
        freq = RNG.choices(["q4h", "q6h", "q8h", "daily"], weights=[15, 35, 30, 20])[0]
        rpd = {"q4h": 6, "q6h": 4, "q8h": 3, "daily": 1}[freq]
        # caregiver: strong→mostly good, average→mixed, poor→weak
        if tier == "strong":
            cg = RNG.choice(caregivers[:12]); nurse_idx = RNG.randint(0, 11)
        elif tier == "average":
            cg = RNG.choice(caregivers[4:20]); nurse_idx = RNG.randint(0, 17)
        else:
            cg = RNG.choice(caregivers[10:20]); nurse_idx = RNG.randint(10, 19)
        p = Patient(
            code=f"CP-P{i + 1:03d}", name=f"{choose(FIRST)} {choose(LAST)}", age=RNG.randint(24, 92),
            gender=choose(["female", "male", "other"]), conditions=cond_names,
            medical_history=f"Documented history of {', '.join(cond_names).lower()}. Recorded at home care intake.",
            care_plan=(f"Home care plan: {'; '.join(cond_names)}. Monitor vitals {freq}. "
                       f"Equipment: {', '.join(req_eq)}. Medication schedule documented in MAR."),
            required_equipment=req_eq, monitoring_frequency=freq, readings_per_day=rpd,
            baseline_vitals=baseline, monitoring_status="monitored" if i < 45 else choose(["paused", "monitored", "discharged"]),
            start_date=(now.date() - timedelta(days=RNG.randint(35, 400))), tier=tier, is_active=True,
            assigned_caregiver_id=cg.id)
        p.assigned_nurse_id = nurse_idx  # placeholder, replaced with user ids below
        db.add(p); db.flush()
        patients.append(p)

    # Re-map nurse assignment to real nurse users (nurse demo user gets the first 18 monitored patients)
    nurse_user = users.get("nurse")
    for i, p in enumerate(patients):
        if nurse_user and i < 18:
            p.assigned_nurse_id = nurse_user.id
        else:
            p.assigned_nurse_id = None
    # caregiver demo user linked to caregivers[0] -> give them the first 12 monitored patients too
    for i, p in enumerate(patients[:12]):
        p.assigned_caregiver_id = caregivers[0].id
    db.commit()

    # ---------- Equipment (50) ----------
    equipment = []
    eq_counter = 0
    assigned_pairs = set()
    for p in patients[:45]:
        for cat in (p.required_equipment or []):
            if eq_counter >= 47:
                break
            if RNG.random() < 0.08:
                continue  # leave a required device unregistered -> EQP-01 / missing evidence
            eq_counter += 1
            assigned_pairs.add((p.id, cat))
            tier = p.tier
            name, makers, models = EQUIPMENT_CATALOG[cat]
            mi = RNG.randint(0, 1)
            cal_date = now.date() - timedelta(days=RNG.randint(30, 200))
            cal_due = cal_date + timedelta(days=365)
            nxt_maint = now.date() + timedelta(days=RNG.randint(15, 150))
            last_insp = now.date() - timedelta(days=RNG.randint(5, 70))
            status = "operational"
            if tier == "average" and RNG.random() < 0.25:
                status = RNG.choice(["maintenance_due", "calibration_expired"])
            if tier == "poor" and RNG.random() < 0.6:
                status = RNG.choice(["maintenance_due", "calibration_expired", "under_repair"])
            if status == "calibration_expired":
                cal_date = now.date() - timedelta(days=RNG.randint(380, 520))
                cal_due = now.date() - timedelta(days=RNG.randint(10, 120))
            if status == "maintenance_due":
                nxt_maint = now.date() - timedelta(days=RNG.randint(5, 45))
            if status == "under_repair":
                cal_due = now.date() - timedelta(days=RNG.randint(0, 30)) if RNG.random() < 0.5 else cal_due
            e = Equipment(code=f"CP-E{eq_counter:03d}", name=name, category=cat, manufacturer=makers[mi],
                          model=models[mi], serial_number=f"SN-{RNG.randint(100000, 999999)}", patient_id=p.id,
                          purchase_date=now.date() - timedelta(days=RNG.randint(400, 1600)),
                          install_date=now.date() - timedelta(days=RNG.randint(300, 1500)),
                          last_inspection=last_insp, calibration_date=cal_date, calibration_due=cal_due,
                          next_maintenance=nxt_maint, warranty_end=now.date() + timedelta(days=RNG.randint(-200, 400)),
                          condition=choose(["good", "good", "fair", "poor"] if tier == "poor" else ["good", "good", "fair"]),
                          status=status)
            db.add(e); db.flush()
            equipment.append(e)
            db.add(EquipmentService(equipment_id=e.id, service_type="calibration", performed_at=_dt(cal_date) + timedelta(hours=10),
                                    performed_by="Biomedical Engineering Cell", outcome="passed", verified=True,
                                    notes="Calibration verified against reference instrument."))
            if status != "calibration_expired":
                db.add(EquipmentService(equipment_id=e.id, service_type="preventive_maintenance",
                                        performed_at=now - timedelta(days=RNG.randint(40, 240)),
                                        performed_by="Biomedical Engineering Cell", outcome="passed", verified=True))
            else:
                db.add(EquipmentService(equipment_id=e.id, service_type="preventive_maintenance",
                                        performed_at=now - timedelta(days=RNG.randint(300, 420)),
                                        performed_by="Biomedical Engineering Cell", outcome="passed", verified=True))
            db.add(EquipmentService(equipment_id=e.id, service_type="inspection",
                                    performed_at=_dt(last_insp) + timedelta(hours=9), performed_by="Field Service Engineer",
                                    outcome="passed" if status != "under_repair" else "failed", verified=True))
            if status == "under_repair":
                db.add(EquipmentService(equipment_id=e.id, service_type="fault_report", performed_at=now - timedelta(days=RNG.randint(1, 12)),
                                        performed_by="Caregiver", outcome="open", verified=True,
                                        notes="Device reported faulty; withdrawn from use pending repair."))
        if eq_counter >= 47:
            break
    # unassigned spares up to 50
    while len(equipment) < 50:
        eq_counter += 1  # spare/unassigned devices
        cat = choose(CATEGORIES)
        name, makers, models = EQUIPMENT_CATALOG[cat]
        e = Equipment(code=f"CP-E{eq_counter:03d}", name=name, category=cat, manufacturer=makers[0], model=models[0],
                      serial_number=f"SN-{RNG.randint(100000, 999999)}", patient_id=None,
                      purchase_date=now.date() - timedelta(days=RNG.randint(400, 1600)),
                      calibration_date=now.date() - timedelta(days=RNG.randint(30, 400)),
                      calibration_due=now.date() + timedelta(days=RNG.randint(30, 500)),
                      next_maintenance=now.date() + timedelta(days=RNG.randint(20, 240)),
                      last_inspection=now.date() - timedelta(days=RNG.randint(5, 80)),
                      warranty_end=now.date() + timedelta(days=RNG.randint(-100, 400)),
                      condition=choose(["good", "fair"]), status=choose(["operational", "operational", "maintenance_due"]))
        if e.calibration_due < now.date():
            e.status = "calibration_expired"
        db.add(e); db.flush()
        equipment.append(e)
        db.add(EquipmentService(equipment_id=e.id, service_type="inspection", performed_at=_dt(e.last_inspection),
                                performed_by="Field Service Engineer", outcome="passed", verified=True))
    db.commit()

    # ---------- Care process records + Outcomes + Incidents ----------
    compliance = {
        "strong": {"infect": 0.97, "ident": 0.98, "med": 0.95, "kit": 0.95, "doc": 0.95, "check": (85, 100)},
        "average": {"infect": 0.85, "ident": 0.88, "med": 0.82, "kit": 0.80, "doc": 0.82, "check": (70, 95)},
        "poor": {"infect": 0.62, "ident": 0.65, "med": 0.55, "kit": 0.55, "doc": 0.60, "check": (45, 80)},
    }
    for p in patients:
        c = compliance[p.tier]
        no_meds = RNG.random() < 0.15
        n_visits = RNG.randint(6, 12)
        for _ in range(n_visits):
            rec = CareProcessRecord(
                patient_id=p.id, caregiver_id=p.assigned_caregiver_id,
                recorded_at=now - timedelta(days=RNG.uniform(0.2, 30)),
                patient_id_verified=RNG.random() < c["ident"],
                infection_prevention_followed=RNG.random() < c["infect"],
                med_admin_documented=None if no_meds else (RNG.random() < c["med"]),
                emergency_kit_checked=RNG.random() < c["kit"],
                safety_checklist_pct=round(RNG.uniform(*c["check"]), 1),
                documentation_complete=RNG.random() < c["doc"], source="monitoring_record")
            db.add(rec)
        # outcome record
        sat = {"strong": RNG.uniform(8.2, 9.8), "average": RNG.uniform(6.5, 8.4), "poor": RNG.uniform(4.2, 6.8)}[p.tier]
        adverse = {"strong": 0, "average": RNG.choice([0, 0, 1]), "poor": RNG.choice([0, 1, 1, 2])}[p.tier]
        transfers = {"strong": 0, "average": RNG.choice([0, 0, 1]), "poor": RNG.choice([0, 1, 1, 2])}[p.tier]
        readm = {"strong": 0, "average": RNG.choice([0, 0, 1]), "poor": RNG.choice([0, 1, 1, 2])}[p.tier]
        adherence = {"strong": RNG.uniform(88, 99), "average": RNG.uniform(70, 90), "poor": RNG.uniform(45, 72)}[p.tier]
        db.add(OutcomeRecord(patient_id=p.id, period_start=(now - timedelta(days=30)).date(), period_end=now.date(),
                             satisfaction=round(sat, 1), adverse_events=adverse, unplanned_transfers=transfers,
                             readmissions=readm, care_plan_adherence_pct=round(adherence, 1),
                             continuity_notes="Outcome review recorded with the care team.",
                             recorded_at=now - timedelta(days=RNG.randint(0, 4))))
    db.commit()

    # ---------- Incidents ----------
    incident_cats = list(INCIDENT_TEMPLATES.keys())
    weights_by_tier = {"strong": 0.4, "average": 1.0, "poor": 2.2}
    inc_no = 0
    for p in patients:
        expected = weights_by_tier[p.tier] * 0.55
        n_inc = 1 if RNG.random() < expected else 0
        if RNG.random() < expected * 0.35:
            n_inc += 1
        for _ in range(n_inc):
            inc_no += 1
            cat = choose(incident_cats)
            desc, action = INCIDENT_TEMPLATES[cat]
            occ = now - timedelta(days=RNG.uniform(0.5, 29))
            sev = choose(["low", "medium", "medium", "high", "high", "critical"]) if p.tier != "strong" else choose(["low", "medium", "medium"])
            status = choose(["closed", "closed", "closed", "resolved", "under_investigation", "escalated", "acknowledged", "open"])
            inc = Incident(code=f"CP-INC-{inc_no:03d}", patient_id=p.id, category=cat, occurred_at=occ, severity=sev,
                           description=desc + ".", reported_by=choose(["Caregiver R. Yadav", "Nurse P. Deshmukh", "Field Visit Log"]),
                           action_taken=action, escalation_status=status)
            if status in ("closed", "resolved"):
                inc.resolution = "Resolved after review by the clinical supervisor."
                inc.root_cause = choose(["Process step not followed", "Documentation gap", "Equipment wear", "Communication delay", "Patient-related factor"])
                inc.preventive_action = choose(["Targeted re-training assigned", "Checklist updated", "Device service scheduled", "Escalation SOP re-briefed"])
                inc.closed_by = "Dr. Meera Nair (Clinical Supervisor)"
                inc.closed_at = occ + timedelta(hours=RNG.randint(4, 72))
            db.add(inc)
    db.commit()

    # ---------- Vital signs time series (45 monitored patients, 30 days) ----------
    monitored = [p for p in patients if p.monitoring_status == "monitored"][:45]
    # Stratified by the patient-level train/test split (patient_id % 10 < 7 -> train) so the
    # held-out evaluation always contains every synthetic scenario type.
    train_pts = [p for p in monitored if p.id % 10 < 7]
    test_pts = [p for p in monitored if p.id % 10 >= 7]
    RNG.shuffle(train_pts); RNG.shuffle(test_pts)
    scenario_of = {p.id: "normal" for p in monitored}
    train_plan = (["gradual_deterioration"] * 4 + ["sudden_change"] * 3 + ["missing"] * 3 +
                  ["delayed"] * 3 + ["measurement_error"] * 1)
    test_plan = (["gradual_deterioration"] * 2 + ["sudden_change"] * 2 + ["missing"] * 2 +
                 ["delayed"] * 2 + ["measurement_error"] * 1)
    for p, sc in zip(train_pts, train_plan):
        scenario_of[p.id] = sc
    for p, sc in zip(test_pts, test_plan):
        scenario_of[p.id] = sc
    vital_rows = []
    label_counts = {0: 0, 1: 0, 2: 0}
    for p in monitored:
        sc = scenario_of[p.id]
        b = p.baseline_vitals
        cadence_h = 24.0 / p.readings_per_day
        n = int(p.readings_per_day * 30)
        # timestamps ending near now
        first = now - timedelta(hours=cadence_h * (n - 1)) - timedelta(minutes=RNG.randint(0, 20))
        times = [first + timedelta(hours=cadence_h * k) for k in range(n)]
        skip = set()
        if sc == "missing":
            s0 = RNG.randint(int(n * 0.35), int(n * 0.6))
            skip = set(range(s0, min(n, s0 + max(2, int(p.readings_per_day * 1.8)))))
        for k in range(n):
            if k in skip:
                continue
            t = times[k] + timedelta(minutes=RNG.uniform(-0.08, 0.08) * cadence_h * 60)
            vals = {
                "hr": round(b["hr"] + RNG.gauss(0, 4)), "spo2": round(min(100, b["spo2"] + RNG.gauss(0, 0.7)), 1),
                "sbp": round(b["sbp"] + RNG.gauss(0, 5)), "dbp": round(b["dbp"] + RNG.gauss(0, 3)),
                "temp": round(b["temp"] + RNG.gauss(0, 0.15), 1), "rr": round(max(6, b["rr"] + RNG.gauss(0, 1.0)), 1),
                "glucose": round(max(40, b["glucose"] + RNG.gauss(0, 8))) if b.get("glucose") is not None else None,
            }
            row_scenario = "normal"
            qstatus, qflags, received = "valid", [], t
            # scenario application
            if sc == "gradual_deterioration":
                span = min(n - 1, max(3, int(round(48.0 / cadence_h))))
                if k >= n - span:
                    step = k - (n - span) + 1
                    frac = step / span
                    vals["spo2"] = round(max(84.0, vals["spo2"] - 10.0 * frac), 1)
                    vals["hr"] = round(vals["hr"] + 34 * frac)
                    vals["sbp"] = round(vals["sbp"] + 18 * frac)
                    vals["temp"] = round(vals["temp"] + 1.3 * frac, 1)
                    vals["rr"] = round(vals["rr"] + 7 * frac, 1)
                    row_scenario = "gradual_deterioration"
            elif sc == "sudden_change" and k >= n - 2:
                vals["spo2"] = round(max(82.0, vals["spo2"] - 9), 1)
                vals["hr"] = round(vals["hr"] + 34)
                vals["sbp"] = round(vals["sbp"] - 22)
                vals["temp"] = round(vals["temp"] + 1.7, 1)
                vals["rr"] = round(vals["rr"] + 8, 1)
                row_scenario = "sudden_change"
            elif sc == "delayed" and k >= n - 8:
                received = t + timedelta(minutes=RNG.randint(45, 140))
                row_scenario = "delayed"
            elif sc == "measurement_error" and k == n - 1:
                vals["spo2"] = round(RNG.uniform(58, 68), 1)
                qstatus, qflags = "suspect", ["implausible_value"]
                row_scenario = "measurement_error"
            if sc == "missing" and skip and k == max(skip) + 1:
                row_scenario = "post_gap"
            # occasional isolated abnormal reading in normal streams (~4%)
            if row_scenario == "normal" and RNG.random() < 0.04:
                which = choose(["hr", "spo2", "sbp", "temp", "rr"])
                if which == "hr": vals["hr"] += 22
                elif which == "spo2": vals["spo2"] = round(vals["spo2"] - 4, 1)
                elif which == "sbp": vals["sbp"] += 22
                elif which == "temp": vals["temp"] = round(vals["temp"] + 1.0, 1)
                else: vals["rr"] += 4
            lbl = simulated_label(vals, b)
            label_counts[lbl] += 1
            vr = VitalReading(
                patient_id=p.id, recorded_at=t.replace(microsecond=0), received_at=received.replace(microsecond=0),
                hr=vals["hr"], spo2=vals["spo2"], sbp=vals["sbp"], dbp=vals["dbp"], temp=vals["temp"],
                rr=vals["rr"], glucose=vals["glucose"], source="monitoring_record", is_simulated=True,
                quality_status=qstatus, quality_flags=qflags, scenario=row_scenario, simulated_label=lbl)
            db.add(vr)
            vital_rows.append(vr)
    db.commit()

    # ---------- historical rule-based alerts (from simulated labels, last 7 days) ----------
    from .services.early_warning import get_config, evaluate_reading
    cfg = get_config(db)
    for p in monitored:
        recent_abn = [v for v in vital_rows if v.patient_id == p.id and v.simulated_label and v.simulated_label >= 1
                      and v.recorded_at >= now - timedelta(days=7)]
        for v in recent_abn[-3:]:
            vals = {k: getattr(v, k) for k in PARAMS}
            ev = evaluate_reading({**vals, "recorded_at": v.recorded_at.isoformat(),
                                   "received_at": v.received_at.isoformat()}, p.baseline_vitals, cfg, freshness_minutes=0)
            level = "urgent_escalation" if v.simulated_label == 2 else "review_required"
            db.add(Alert(patient_id=p.id, reading_id=None, level=level,
                         title=("Home early-warning signal: " + p.code + " - " +
                                ("urgent clinical escalation" if level == "urgent_escalation" else "review required")),
                         reason="; ".join(ev["reasons"][:4]),
                         data_used={"values": vals, "baseline": p.baseline_vitals,
                                    "recorded_at": v.recorded_at.isoformat(), "is_simulated": True,
                                    "disclaimer": "Rule-based operational signal. Not a diagnosis."},
                         source="rule_engine", created_at=v.recorded_at + timedelta(minutes=4)))
    db.commit()

    # ---------- export CSV dataset snapshots ----------
    export_dir = DATASETS_DIR / "synthetic"
    export_dir.mkdir(parents=True, exist_ok=True)
    _write_csv(export_dir / "patients.csv", [p.__dict__ for p in patients],
               ["code", "name", "age", "gender", "conditions", "monitoring_frequency", "tier", "monitoring_status"])
    _write_csv(export_dir / "vital_signs.csv", [
        {"patient_code": f"CP-P{v.patient_id:03d}", "recorded_at": v.recorded_at.isoformat(),
         "received_at": v.received_at.isoformat(), "hr": v.hr, "spo2": v.spo2, "sbp": v.sbp, "dbp": v.dbp,
         "temp": v.temp, "rr": v.rr, "glucose": v.glucose, "source": v.source, "quality_status": v.quality_status,
         "scenario": v.scenario, "simulated_label": v.simulated_label} for v in vital_rows])
    _write_csv(export_dir / "caregivers.csv", [{"code": c.code, "name": c.name, "role": c.role,
                                                "experience_years": c.experience_years, "status": c.status} for c in caregivers])
    _write_csv(export_dir / "equipment.csv", [{"code": e.code, "name": e.name, "category": e.category,
                                               "patient_id": e.patient_id, "status": e.status,
                                               "calibration_due": e.calibration_due, "next_maintenance": e.next_maintenance}
                                              for e in equipment])
    _write_csv(export_dir / "incidents.csv", [{"code": i.code, "patient_id": i.patient_id, "category": i.category,
                                               "severity": i.severity, "occurred_at": i.occurred_at.isoformat(),
                                               "escalation_status": i.escalation_status}
                                              for i in db.query(Incident).all()])
    _write_csv(export_dir / "outcomes.csv", [{"patient_id": o.patient_id, "satisfaction": o.satisfaction,
                                              "adverse_events": o.adverse_events, "unplanned_transfers": o.unplanned_transfers,
                                              "readmissions": o.readmissions, "care_plan_adherence_pct": o.care_plan_adherence_pct}
                                             for o in db.query(OutcomeRecord).all()])
    return {
        "patients": len(patients), "caregivers": len(caregivers), "equipment": len(equipment),
        "vital_readings": len(vital_rows), "monitored_patients": len(monitored),
        "incidents": db.query(Incident).count(), "outcomes": db.query(OutcomeRecord).count(),
        "simulated_label_counts": {str(k): v for k, v in label_counts.items()},
        "scenario_counts": {s: sum(1 for x in scenario_of.values() if x == s) for s in set(scenario_of.values())},
        "generated_at": now.isoformat() + "Z",
    }


def _write_csv(path: Path, rows, fieldnames=None):
    rows = [r if isinstance(r, dict) else {k: getattr(r, k, None) for k in (fieldnames or [])} for r in rows]
    rows = [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows]
    if fieldnames is None:
        fieldnames = list(rows[0].keys()) if rows else []
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def seed_all(db: Session, reset: bool = True):
    """Full deterministic seed. If reset, demo data tables are wiped (users/standards/settings kept)."""
    Base.metadata.create_all(bind=engine)
    if reset:
        wipe_demo_data(db)
    seed_standard(db)
    users = seed_users(db)
    seed_settings(db)
    seed_devices(db)
    seed_protocol(db)
    stats = generate_synthetic(db, users)
    n_evidence = import_evidence(db)
    stats["evidence_sources"] = n_evidence
    _set_setting(db, "seed_stats", stats)
    db.add(AuditLog(user_email="system", user_role="system", action="dataset_initialized", entity="dataset",
                    detail=f"Monitoring dataset generated: {stats['patients']} patients, {stats['vital_readings']} readings"))
    db.commit()
    return stats


def run_assessments(db: Session, created_by: str = "system"):
    """Run ML risk analysis and CareProof assessments for all patients (after training)."""
    from .ml.predict import analyze_patient
    from .services.careproof_engine import assess_patient
    import app.ml.predict as predict
    predict._ART = None
    now = utcnow()
    patients = db.query(Patient).order_by(Patient.id).all()
    risk_count = 0
    for p in patients:
        try:
            r = analyze_patient(db, p, store=True, create_alert=True, now=now)
            if r:
                risk_count += 1
        except Exception as e:  # pragma: no cover
            print("risk analysis failed", p.code, e)
    simulate_alert_response(db, now)
    assess_count = 0
    for p in patients:
        assess_patient(db, p, period_days=30, end=now, created_by=created_by, store=True)
        assess_count += 1
    return {"risk_assessments": risk_count, "careproof_assessments": assess_count}


def simulate_alert_response(db: Session, now: datetime):
    """Give historical alerts a realistic response pattern (by synthetic patient tier)."""
    tiers = {p.id: p.tier for p in db.query(Patient).all()}
    ack_prob = {"strong": 0.95, "average": 0.80, "poor": 0.55}
    ack_range = {"strong": (0.2, 2.5), "average": (0.3, 4.5), "poor": (0.5, 9.0)}
    resolve_prob = {"strong": 0.7, "average": 0.55, "poor": 0.35}
    alerts = db.query(Alert).filter(Alert.created_at <= now - timedelta(hours=4)).all()
    for a in alerts:
        if a.status != "open":
            continue
        tier = tiers.get(a.patient_id, "average")
        if RNG.random() > ack_prob[tier]:
            continue
        lo, hi = ack_range[tier]
        ack_at = a.created_at + timedelta(hours=RNG.uniform(lo, hi))
        if ack_at >= now:
            continue
        a.status = "acknowledged"
        a.acknowledged_by = "Dr. Meera Nair (Clinical Supervisor)"
        a.acknowledged_at = ack_at
        if RNG.random() < resolve_prob[tier]:
            res_at = min(now - timedelta(minutes=5), ack_at + timedelta(hours=RNG.uniform(0.5, 6.0)))
            a.status = "resolved"
            a.resolved_by = "Dr. Meera Nair (Clinical Supervisor)"
            a.resolved_at = res_at
            a.resolution_note = RNG.choice(["Reviewed and care plan updated.", "Clinician review completed; patient stable.",
                                            "Repeat observation confirmed; action documented."])
    db.commit()
