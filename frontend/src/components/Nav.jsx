import { NavLink } from 'react-router-dom'

const linkBase =
  'px-3 py-2 rounded-md text-sm font-medium transition-colors'
const active = 'bg-brand-500 text-white'
const inactive = 'text-slate-700 hover:bg-slate-200'

export default function Nav() {
  return (
    <header className="sticky top-0 z-10 bg-white/90 backdrop-blur border-b border-slate-200">
      <div className="mx-auto max-w-6xl px-4 py-3 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <div className="w-8 h-8 rounded-md bg-brand-500 text-white grid place-items-center font-bold">L</div>
          <span className="font-semibold text-slate-900">Lead CRM</span>
        </div>
        <nav className="flex items-center gap-1">
          <NavLink
            to="/"
            end
            className={({ isActive }) => `${linkBase} ${isActive ? active : inactive}`}
          >
            Leads
          </NavLink>
          <NavLink
            to="/upload"
            className={({ isActive }) => `${linkBase} ${isActive ? active : inactive}`}
          >
            Upload
          </NavLink>
        </nav>
      </div>
    </header>
  )
}
