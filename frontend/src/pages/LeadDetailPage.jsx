import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { LeadsAPI, PIPELINE_STAGES } from '../api/client.js'
import StatusBadge from '../components/StatusBadge.jsx'

export default function LeadDetailPage() {
  const { id } = useParams()
  const [lead, setLead] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [working, setWorking] = useState('')

  const load = async () => {
    setLoading(true)
    setError('')
    try {
      const data = await LeadsAPI.get(id)
      setLead(data)
    } catch (err) {
      setError(err?.response?.data?.detail || err.message || 'Failed to load lead')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id])

  const run = async (label, fn) => {
    setWorking(label)
    try {
      const updated = await fn()
      // /outreach/ returns {lead, whatsapp, email}; per-channel returns the lead
      const next = updated && updated.lead ? updated.lead : updated
      setLead((prev) => ({ ...prev, ...next }))
      if (updated && (updated.whatsapp || updated.email)) {
        // Re-fetch to pick up any activity log entries from the combined call.
        load()
      }
    } catch (err) {
      alert(err?.response?.data?.detail || err.message || `${label} failed`)
      // Backend may have already persisted a failed status; re-fetch so the UI
      // reflects the real state (e.g. whatsapp_status=failed, last_error=...).
      load()
    } finally {
      setWorking('')
    }
  }

  const onStageChange = async (stage) => {
    try {
      const updated = await LeadsAPI.setStage(id, stage)
      setLead((prev) => ({ ...prev, ...updated }))
    } catch (err) {
      alert(err?.response?.data?.detail || 'Failed to update stage')
      load()
    }
  }

  if (loading) return <div className="text-slate-500 text-sm">Loading…</div>
  if (error) return <div className="rounded-md bg-rose-50 border border-rose-200 text-rose-800 px-3 py-2 text-sm">{error}</div>
  if (!lead) return null

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div>
          <Link to="/" className="text-sm text-brand-600 hover:underline">← Back to leads</Link>
          <h1 className="text-2xl font-semibold text-slate-900 mt-1">
            {lead.full_name || '(not enriched)'}
          </h1>
          <a
            href={lead.linkedin_url}
            target="_blank"
            rel="noreferrer"
            className="text-sm text-slate-500 hover:text-brand-600 break-all"
          >
            {lead.linkedin_url}
          </a>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => run('Enriching', () => LeadsAPI.enrich(lead.id))}
            disabled={!!working}
            className="rounded-md bg-white border border-slate-300 px-3 py-2 text-sm font-medium hover:bg-slate-50 disabled:opacity-50"
          >
            {working === 'Enriching' ? 'Enriching…' : 'Enrich'}
          </button>
          <button
            onClick={() => run('Sending WhatsApp', () => LeadsAPI.sendWhatsapp(lead.id))}
            disabled={!!working || !lead.phone}
            title={!lead.phone ? 'No phone number' : ''}
            className="rounded-md bg-emerald-600 px-3 py-2 text-sm font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
          >
            {working === 'Sending WhatsApp' ? 'Sending…' : 'Send WhatsApp'}
          </button>
          <button
            onClick={() => run('Sending Email', () => LeadsAPI.sendEmail(lead.id))}
            disabled={!!working || !lead.email}
            title={!lead.email ? 'No email' : ''}
            className="rounded-md bg-brand-500 px-3 py-2 text-sm font-medium text-white hover:bg-brand-600 disabled:opacity-50"
          >
            {working === 'Sending Email' ? 'Sending…' : 'Send Email'}
          </button>
          <button
            onClick={() => run('Sending Outreach', () => LeadsAPI.outreach(lead.id))}
            disabled={!!working || (!lead.email && !lead.phone)}
            title={!lead.email && !lead.phone ? 'No phone or email' : 'Send WhatsApp + Email'}
            className="rounded-md bg-violet-600 px-3 py-2 text-sm font-medium text-white hover:bg-violet-700 disabled:opacity-50"
          >
            {working === 'Sending Outreach' ? 'Sending…' : 'Send Outreach'}
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <InfoCard title="Contact">
          <Row label="Email">
            {lead.email ? (
              <a href={`mailto:${lead.email}`} className="text-brand-600 hover:underline break-all">{lead.email}</a>
            ) : <span className="text-slate-400">—</span>}
          </Row>
          <Row label="Phone">
            {lead.phone ? (
              <a href={`tel:${lead.phone}`} className="text-brand-600 hover:underline">{lead.phone}</a>
            ) : <span className="text-slate-400">—</span>}
          </Row>
          <Row label="Location">{lead.location || <span className="text-slate-400">—</span>}</Row>
        </InfoCard>

        <InfoCard title="Work">
          <Row label="Company">{lead.company_name || <span className="text-slate-400">—</span>}</Row>
          <Row label="Job title">{lead.job_title || <span className="text-slate-400">—</span>}</Row>
          <Row label="First / Last">
            {(lead.first_name || '—') + ' / ' + (lead.last_name || '—')}
          </Row>
        </InfoCard>

        <InfoCard title="Pipeline">
          <Row label="Stage">
            <select
              value={lead.pipeline_stage}
              onChange={(e) => onStageChange(e.target.value)}
              className="rounded-md border border-slate-300 bg-white px-2 py-1 text-sm"
            >
              {PIPELINE_STAGES.map((s) => (
                <option key={s.value} value={s.value}>{s.label}</option>
              ))}
            </select>
          </Row>
          <Row label="Enrichment"><StatusBadge value={lead.enrichment_status} /></Row>
          <Row label="WhatsApp"><StatusBadge value={lead.whatsapp_status} /></Row>
          <Row label="Email"><StatusBadge value={lead.email_status} /></Row>
        </InfoCard>

        <InfoCard title="Timestamps">
          <Row label="Created">{formatDate(lead.created_at)}</Row>
          <Row label="Updated">{formatDate(lead.updated_at)}</Row>
          {lead.last_error && (
            <Row label="Last error">
              <span className="text-rose-700 text-sm break-all">{lead.last_error}</span>
            </Row>
          )}
        </InfoCard>
      </div>

      <section>
        <h2 className="text-lg font-semibold text-slate-900 mb-2">Activity</h2>
        <div className="rounded-xl border border-slate-200 bg-white divide-y divide-slate-100">
          {(lead.activities || []).length === 0 ? (
            <div className="px-4 py-3 text-sm text-slate-500">No activity yet.</div>
          ) : (
            (lead.activities || []).map((a) => (
              <div key={a.id} className="px-4 py-3 text-sm flex items-start gap-3">
                <div className="w-36 shrink-0 text-slate-500">{formatDate(a.created_at)}</div>
                <div className="flex-1">
                  <div className="font-medium text-slate-900">{formatAction(a.action)}</div>
                  {a.message && <div className="text-slate-600">{a.message}</div>}
                </div>
              </div>
            ))
          )}
        </div>
      </section>
    </div>
  )
}

function InfoCard({ title, children }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <h3 className="text-sm font-semibold text-slate-500 uppercase tracking-wide mb-3">{title}</h3>
      <div className="space-y-2">{children}</div>
    </div>
  )
}

function Row({ label, children }) {
  return (
    <div className="flex items-center justify-between gap-3">
      <div className="text-sm text-slate-500">{label}</div>
      <div className="text-sm text-slate-900 text-right">{children}</div>
    </div>
  )
}

function formatAction(a) {
  return (a || '').replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())
}

function formatDate(s) {
  if (!s) return '—'
  try {
    return new Date(s).toLocaleString()
  } catch {
    return s
  }
}
