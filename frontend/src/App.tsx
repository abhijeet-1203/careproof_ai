import { ReactNode } from 'react'
import { Routes, Route, Navigate } from 'react-router-dom'
import { AuthProvider, useAuth } from './context/AuthContext'
import { ModeProvider } from './context/ModeContext'
import Layout from './components/Layout'
import Login from './pages/Login'
import Overview from './pages/Overview'
import Patients from './pages/Patients'
import PatientDetail from './pages/PatientDetail'
import Monitoring from './pages/Monitoring'
import RiskAnalysis from './pages/RiskAnalysis'
import CareProof from './pages/CareProof'
import CareProofAssessmentDetail from './pages/CareProofAssessmentDetail'
import EquipmentPage from './pages/Equipment'
import Caregivers from './pages/Caregivers'
import Incidents from './pages/Incidents'
import Outcomes from './pages/Outcomes'
import Research from './pages/Research'
import Reports from './pages/Reports'
import SettingsPage from './pages/Settings'

function Protected({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth()
  if (loading) return <div className="p-16 text-center text-sm text-slate-500">Loading CareProof AI…</div>
  if (!user) return <Navigate to="/login" replace />
  return <>{children}</>
}

export default function App() {
  return (
    <AuthProvider>
      <ModeProvider>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route element={<Protected><Layout /></Protected>}>
            <Route path="/" element={<Overview />} />
            <Route path="/patients" element={<Patients />} />
            <Route path="/patients/:id" element={<PatientDetail />} />
            <Route path="/monitoring" element={<Monitoring />} />
            <Route path="/risk" element={<RiskAnalysis />} />
            <Route path="/careproof" element={<CareProof />} />
            <Route path="/careproof/assessments/:id" element={<CareProofAssessmentDetail />} />
            <Route path="/equipment" element={<EquipmentPage />} />
            <Route path="/caregivers" element={<Caregivers />} />
            <Route path="/incidents" element={<Incidents />} />
            <Route path="/outcomes" element={<Outcomes />} />
            <Route path="/research" element={<Research />} />
            <Route path="/reports" element={<Reports />} />
            <Route path="/settings" element={<SettingsPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </ModeProvider>
    </AuthProvider>
  )
}
