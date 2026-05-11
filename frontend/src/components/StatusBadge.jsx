const COLOR_MAP = {
  pending: 'bg-slate-100 text-slate-700 ring-slate-200',
  in_progress: 'bg-amber-100 text-amber-800 ring-amber-200',
  enriched: 'bg-emerald-100 text-emerald-800 ring-emerald-200',
  sent: 'bg-emerald-100 text-emerald-800 ring-emerald-200',
  failed: 'bg-rose-100 text-rose-800 ring-rose-200',
  not_found: 'bg-slate-100 text-slate-600 ring-slate-200',
  new: 'bg-slate-100 text-slate-700 ring-slate-200',
  contacted: 'bg-sky-100 text-sky-800 ring-sky-200',
  replied: 'bg-indigo-100 text-indigo-800 ring-indigo-200',
  interested: 'bg-violet-100 text-violet-800 ring-violet-200',
  converted: 'bg-emerald-100 text-emerald-800 ring-emerald-200',
}

export default function StatusBadge({ value, label }) {
  const key = (value || '').toLowerCase()
  const cls = COLOR_MAP[key] || 'bg-slate-100 text-slate-700 ring-slate-200'
  return (
    <span
      className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${cls}`}
    >
      {label || value || '—'}
    </span>
  )
}
