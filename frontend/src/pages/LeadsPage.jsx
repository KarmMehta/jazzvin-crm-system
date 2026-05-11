import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { LeadsAPI, PIPELINE_STAGES } from '../api/client.js'
import StatusBadge from '../components/StatusBadge.jsx'

export default function LeadsPage() {
  const [leads, setLeads] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [stageFilter, setStageFilter] = useState('')
  const [enriching, setEnriching] = useState(false)
  const [enrichMsg, setEnrichMsg] = useState('')
  const [outreaching, setOutreaching] = useState(false)
  const [outreachMsg, setOutreachMsg] = useState('')

  const load = async () => {
    setLoading(true)
    setError('')
    try {
      const params = {}
      if (search) params.search = search
      if (stageFilter) params.pipeline_stage = stageFilter
      const data = await LeadsAPI.list(params)
      setLeads(Array.isArray(data) ? data : data.results || [])
    } catch (err) {
      setError(err?.response?.data?.detail || err.message || 'Failed to load leads')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stageFilter])

  const onStageChange = async (leadId, stage) => {
    try {
      const updated = await LeadsAPI.setStage(leadId, stage)
      setLeads((prev) => prev.map((l) => (l.id === updated.id ? { ...l, ...updated } : l)))
    } catch (err) {
      alert(err?.response?.data?.detail || 'Failed to update stage')
      load()
    }
  }

  const onEnrichAll = async () => {
    setEnriching(true)
    setEnrichMsg('')
    try {
      const result = await LeadsAPI.enrichPending()
      setEnrichMsg(
        `Processed ${result.processed}: ${result.enriched} enriched, ${result.not_found} not found, ${result.failed} failed.`,
      )
      await load()
    } catch (err) {
      setEnrichMsg(err?.response?.data?.detail || 'Enrichment failed.')
    } finally {
      setEnriching(false)
    }
  }

  const onOutreachAll = async () => {
    setOutreaching(true)
    setOutreachMsg('')
    try {
      const r = await LeadsAPI.outreachPending()
      const s = r.summary || {}
      setOutreachMsg(
        `Outreach for ${s.processed} leads — WhatsApp: ${s.whatsapp_sent} sent, ` +
          `${s.whatsapp_failed} failed, ${s.whatsapp_skipped} skipped. ` +
          `Email: ${s.email_sent} sent, ${s.email_failed} failed, ${s.email_skipped} skipped.`,
      )
      await load()
    } catch (err) {
      setOutreachMsg(err?.response?.data?.detail || 'Outreach failed.')
    } finally {
      setOutreaching(false)
    }
  }

  return (
    <div>
      <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-3 mb-4">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Leads</h1>
          <p className="text-sm text-slate-600">
            {leads.length} lead{leads.length === 1 ? '' : 's'} shown
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={onEnrichAll}
            disabled={enriching || outreaching}
            className="inline-flex items-center rounded-md bg-white border border-slate-300 px-3 py-2 text-sm font-medium text-slate-800 shadow-sm hover:bg-slate-50 disabled:opacity-50"
          >
            {enriching ? 'Enriching…' : 'Enrich all pending'}
          </button>
          <button
            onClick={onOutreachAll}
            disabled={enriching || outreaching}
            title="Send WhatsApp + Email to every enriched lead with pending or failed outreach"
            className="inline-flex items-center rounded-md bg-emerald-600 px-3 py-2 text-sm font-medium text-white shadow-sm hover:bg-emerald-700 disabled:opacity-50"
          >
            {outreaching ? 'Sending outreach…' : 'Send outreach (enriched)'}
          </button>
          <Link
            to="/upload"
            className="inline-flex items-center rounded-md bg-brand-500 px-3 py-2 text-sm font-medium text-white shadow-sm hover:bg-brand-600"
          >
            Upload CSV
          </Link>
        </div>
      </div>

      <div className="flex flex-wrap gap-2 mb-4">
        <input
          type="text"
          placeholder="Search name, company, email…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && load()}
          className="flex-1 min-w-[200px] rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-brand-500"
        />
        <select
          value={stageFilter}
          onChange={(e) => setStageFilter(e.target.value)}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm bg-white"
        >
          <option value="">All stages</option>
          {PIPELINE_STAGES.map((s) => (
            <option key={s.value} value={s.value}>{s.label}</option>
          ))}
        </select>
        <button
          onClick={load}
          className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm hover:bg-slate-50"
        >
          Refresh
        </button>
      </div>

      {enrichMsg && (
        <div className="mb-4 text-sm rounded-md bg-sky-50 border border-sky-200 text-sky-800 px-3 py-2">
          {enrichMsg}
        </div>
      )}

      {outreachMsg && (
        <div className="mb-4 text-sm rounded-md bg-emerald-50 border border-emerald-200 text-emerald-800 px-3 py-2">
          {outreachMsg}
        </div>
      )}

      {error && (
        <div className="mb-4 rounded-md bg-rose-50 border border-rose-200 text-rose-800 px-3 py-2 text-sm">
          {error}
        </div>
      )}

      {loading ? (
        <div className="text-slate-500 text-sm">Loading…</div>
      ) : leads.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 p-8 text-center text-slate-600">
          No leads yet. <Link to="/upload" className="text-brand-600 font-medium hover:underline">Upload a CSV</Link> to get started.
        </div>
      ) : (
        <div className="table-scroll overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50 text-slate-600">
              <tr>
                <th className="px-3 py-2 text-left font-medium">Name</th>
                <th className="px-3 py-2 text-left font-medium">Company</th>
                <th className="px-3 py-2 text-left font-medium">Email</th>
                <th className="px-3 py-2 text-left font-medium">Phone</th>
                <th className="px-3 py-2 text-left font-medium">Enrichment</th>
                <th className="px-3 py-2 text-left font-medium">WhatsApp</th>
                <th className="px-3 py-2 text-left font-medium">Email</th>
                <th className="px-3 py-2 text-left font-medium">Stage</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {leads.map((l) => (
                <tr key={l.id} className="hover:bg-slate-50">
                  <td className="px-3 py-2">
                    <Link to={`/leads/${l.id}`} className="text-brand-600 hover:underline font-medium">
                      {l.full_name || <span className="text-slate-400">(not enriched)</span>}
                    </Link>
                    <div className="text-xs text-slate-500 truncate max-w-[220px]">{l.linkedin_url}</div>
                  </td>
                  <td className="px-3 py-2">{l.company_name || <span className="text-slate-400">—</span>}</td>
                  <td className="px-3 py-2">
                    {l.email ? (
                      <a href={`mailto:${l.email}`} className="text-brand-600 hover:underline break-all">{l.email}</a>
                    ) : <span className="text-slate-400">—</span>}
                  </td>
                  <td className="px-3 py-2">
                    {l.phone ? (
                      <a href={`tel:${l.phone}`} className="text-brand-600 hover:underline whitespace-nowrap">{l.phone}</a>
                    ) : <span className="text-slate-400">—</span>}
                  </td>
                  <td className="px-3 py-2"><StatusBadge value={l.enrichment_status} /></td>
                  <td className="px-3 py-2"><StatusBadge value={l.whatsapp_status} /></td>
                  <td className="px-3 py-2"><StatusBadge value={l.email_status} /></td>
                  <td className="px-3 py-2">
                    <select
                      value={l.pipeline_stage}
                      onChange={(e) => onStageChange(l.id, e.target.value)}
                      className="rounded-md border border-slate-300 bg-white px-2 py-1 text-xs"
                    >
                      {PIPELINE_STAGES.map((s) => (
                        <option key={s.value} value={s.value}>{s.label}</option>
                      ))}
                    </select>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
