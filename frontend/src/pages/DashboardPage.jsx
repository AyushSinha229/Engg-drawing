import { Download, Eye, RefreshCw } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { fetchSubmissions, getExportUrl } from '../api'

function ExportLinks() {
  const formats = ['xlsx', 'csv', 'json']
  return (
    <div className="flex flex-wrap gap-3">
      {formats.map((format) => (
        <a
          key={format}
          href={getExportUrl(format)}
          className="inline-flex items-center gap-2 rounded-full border border-white/10 px-4 py-2 text-sm text-slate-300 transition hover:bg-white/10 hover:text-white"
        >
          <Download className="h-4 w-4" />
          Export {format.toUpperCase()}
        </a>
      ))}
    </div>
  )
}

export function DashboardPage() {
  const [items, setItems] = useState([])
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  async function loadSubmissions() {
    setLoading(true)
    setError('')
    try {
      const data = await fetchSubmissions()
      setItems(data.items)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadSubmissions()
  }, [])

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 rounded-[32px] border border-white/10 bg-white/[0.03] p-6 shadow-glow backdrop-blur lg:flex-row lg:items-center lg:justify-between">
        <div>
          <div className="font-mono text-xs uppercase tracking-[0.3em] text-wire">Dashboard</div>
          <h2 className="mt-3 text-3xl font-semibold text-white">Submission history and exports</h2>
          <p className="mt-2 max-w-2xl text-sm text-slate-300">
            Review saved evaluations, open a detailed result, and export scoring data for spreadsheets or downstream systems.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={loadSubmissions}
            className="inline-flex items-center gap-2 rounded-full border border-white/10 px-4 py-2 text-sm text-slate-300 transition hover:bg-white/10 hover:text-white"
          >
            <RefreshCw className="h-4 w-4" />
            Refresh
          </button>
          <ExportLinks />
        </div>
      </div>

      <div className="overflow-hidden rounded-[32px] border border-white/10 bg-slate-950/40 shadow-glow backdrop-blur">
        <div className="grid grid-cols-[1.1fr_0.5fr_1.4fr_0.8fr] gap-4 border-b border-white/10 px-6 py-4 font-mono text-xs uppercase tracking-[0.24em] text-slate-400">
          <div>Student ID</div>
          <div>Score</div>
          <div>Errors</div>
          <div>Action</div>
        </div>

        {loading ? <div className="px-6 py-8 text-sm text-slate-300">Loading submissions...</div> : null}
        {error ? <div className="px-6 py-8 text-sm text-red-200">Failed to load submissions: {error}</div> : null}
        {!loading && !error && items.length === 0 ? (
          <div className="px-6 py-8 text-sm text-slate-300">No submissions have been evaluated yet.</div>
        ) : null}

        {!loading && !error
          ? items.map((item) => (
              <div
                key={item.id}
                className="grid grid-cols-[1.1fr_0.5fr_1.4fr_0.8fr] gap-4 border-b border-white/10 px-6 py-5 text-sm text-slate-300 last:border-b-0"
              >
                <div className="font-semibold text-white">{item.student_id}</div>
                <div className="font-mono text-wire">{item.score}%</div>
                <div className="line-clamp-2">{item.errors_summary}</div>
                <div>
                  <Link
                    to={`/result/${item.id}`}
                    state={{ submissionId: item.id }}
                    className="inline-flex items-center gap-2 rounded-full border border-white/10 px-3 py-2 text-xs uppercase tracking-[0.18em] text-slate-300 transition hover:bg-white/10 hover:text-white"
                  >
                    <Eye className="h-4 w-4" />
                    Open
                  </Link>
                </div>
              </div>
            ))
          : null}
      </div>
    </div>
  )
}
