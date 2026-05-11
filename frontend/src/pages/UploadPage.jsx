import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { LeadsAPI } from '../api/client.js'

export default function UploadPage() {
  const [file, setFile] = useState(null)
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const navigate = useNavigate()

  const onUpload = async (e) => {
    e.preventDefault()
    if (!file) return
    setBusy(true)
    setError('')
    setResult(null)
    try {
      const data = await LeadsAPI.uploadCSV(file)
      setResult(data)
    } catch (err) {
      setError(err?.response?.data?.detail || err.message || 'Upload failed')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="max-w-2xl mx-auto">
      <h1 className="text-2xl font-semibold text-slate-900 mb-2">Upload LinkedIn CSV</h1>
      <p className="text-slate-600 mb-6">
        Upload a CSV with a single <code className="px-1 py-0.5 rounded bg-slate-200">Linkedin URL</code> column.
        Duplicates are skipped automatically.
      </p>

      <form
        onSubmit={onUpload}
        className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm space-y-4"
      >
        <label className="block">
          <span className="block text-sm font-medium text-slate-700 mb-1">CSV file</span>
          <input
            type="file"
            accept=".csv,text/csv"
            onChange={(e) => setFile(e.target.files?.[0] || null)}
            className="block w-full text-sm file:mr-4 file:py-2 file:px-4 file:rounded-md file:border-0 file:bg-brand-500 file:text-white hover:file:bg-brand-600"
          />
        </label>

        <div className="flex items-center gap-3">
          <button
            type="submit"
            disabled={!file || busy}
            className="inline-flex items-center rounded-md bg-brand-500 px-4 py-2 text-white font-medium shadow-sm hover:bg-brand-600 disabled:opacity-50"
          >
            {busy ? 'Uploading…' : 'Upload CSV'}
          </button>
          <button
            type="button"
            onClick={() => navigate('/')}
            className="text-sm text-slate-600 hover:text-slate-900"
          >
            Back to leads
          </button>
        </div>

        {error && (
          <div className="rounded-md bg-rose-50 border border-rose-200 p-3 text-rose-800 text-sm">
            {error}
          </div>
        )}

        {result && (
          <div className="rounded-md bg-emerald-50 border border-emerald-200 p-4 text-emerald-900 text-sm space-y-1">
            <div><strong>{result.created}</strong> new leads created.</div>
            <div><strong>{result.skipped_duplicates}</strong> duplicates skipped.</div>
            <div><strong>{result.invalid_rows}</strong> invalid rows ignored.</div>
            <button
              className="mt-2 text-brand-600 font-medium hover:underline"
              onClick={() => navigate('/')}
            >
              View leads →
            </button>
          </div>
        )}
      </form>
    </div>
  )
}
