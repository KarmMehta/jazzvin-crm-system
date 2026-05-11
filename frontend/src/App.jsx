import { Route, Routes } from 'react-router-dom'
import Nav from './components/Nav.jsx'
import LeadsPage from './pages/LeadsPage.jsx'
import UploadPage from './pages/UploadPage.jsx'
import LeadDetailPage from './pages/LeadDetailPage.jsx'

export default function App() {
  return (
    <div className="min-h-screen flex flex-col">
      <Nav />
      <main className="flex-1 mx-auto w-full max-w-6xl px-4 py-6">
        <Routes>
          <Route path="/" element={<LeadsPage />} />
          <Route path="/upload" element={<UploadPage />} />
          <Route path="/leads/:id" element={<LeadDetailPage />} />
        </Routes>
      </main>
      <footer className="text-center text-xs text-slate-500 py-4">
        Lead Automation CRM · Phase 1
      </footer>
    </div>
  )
}
