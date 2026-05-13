import { Download, Gauge, History, ScanSearch, SquarePen } from 'lucide-react'
import { NavLink, Route, Routes, useLocation, useNavigate, useParams } from 'react-router-dom'
import { useEffect, useState, useTransition } from 'react'
import { fetchSubmissionResult } from './api'
import { DashboardPage } from './pages/DashboardPage'
import { ResultPage } from './pages/ResultPage'
import { UploadPage } from './pages/UploadPage'

const navItems = [
  { to: '/', label: 'Evaluate', icon: ScanSearch },
  { to: '/dashboard', label: 'Dashboard', icon: History }
]

function Shell({ children }) {
  return (
    <div className="min-h-screen overflow-hidden bg-transparent text-slate-100">
      <div className="pointer-events-none absolute inset-0 opacity-70">
        <div className="absolute left-[-8rem] top-16 h-72 w-72 rounded-full bg-wire/15 blur-3xl" />
        <div className="absolute right-[-4rem] top-24 h-96 w-96 rounded-full bg-signal/10 blur-3xl" />
        <div className="absolute bottom-0 left-1/3 h-80 w-80 rounded-full bg-flare/10 blur-3xl" />
      </div>

      <div className="relative mx-auto flex min-h-screen w-full max-w-7xl flex-col px-4 py-6 sm:px-6 lg:px-8">
        <header className="mesh-panel mb-6 flex items-center justify-between rounded-[28px] border border-white/10 px-5 py-4 shadow-glow backdrop-blur">
          <div>
            <div className="font-mono text-xs uppercase tracking-[0.35em] text-wire">AutoED Checker</div>
            <h1 className="mt-2 text-2xl font-semibold text-white sm:text-3xl">Engineering Drawing Evaluation Workspace</h1>
          </div>
          <div className="hidden items-center gap-2 md:flex">
            {navItems.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                className={({ isActive }) =>
                  `flex items-center gap-2 rounded-full px-4 py-2 text-sm transition ${
                    isActive ? 'bg-white text-slate-950' : 'text-slate-300 hover:bg-white/10 hover:text-white'
                  }`
                }
              >
                <Icon className="h-4 w-4" />
                {label}
              </NavLink>
            ))}
          </div>
        </header>

        <div className="mb-6 grid gap-4 lg:grid-cols-[1.4fr_0.8fr]">
          <section className="mesh-panel animate-rise rounded-[32px] border border-white/10 px-6 py-8 shadow-glow backdrop-blur">
            <div className="max-w-3xl">
              <div className="font-mono text-xs uppercase tracking-[0.35em] text-signal">Visual Thesis</div>
              <p className="mt-4 text-balance text-4xl font-semibold leading-tight text-white sm:text-5xl">
                Compare lines, angles, and structure with a grading surface built for fast instructor review.
              </p>
              <p className="mt-4 max-w-2xl text-base text-slate-300 sm:text-lg">
                Upload a model drawing and a student submission, run OpenCV-based evaluation, inspect the highlighted
                differences, and export classroom results in one place.
              </p>
            </div>
          </section>

          <section className="grid gap-4">
            <InfoPanel
              icon={Gauge}
              title="Scoring Model"
              body="Weighted grading blends line presence, angle accuracy, position accuracy, and shape correctness into a 0-100 score."
            />
            <InfoPanel
              icon={SquarePen}
              title="Feedback Engine"
              body="Human-readable comments summarize missing lines, angle drift, and placement errors for quick instructional feedback."
            />
            <InfoPanel
              icon={Download}
              title="Export Ready"
              body="Submission history can be exported as Excel, CSV, or JSON for audit trails, analytics, or LMS handoff."
            />
          </section>
        </div>

        <main className="flex-1">{children}</main>
      </div>
    </div>
  )
}

function InfoPanel({ icon: Icon, title, body }) {
  return (
    <div className="rounded-[28px] border border-white/10 bg-white/5 p-5 shadow-glow backdrop-blur-sm">
      <div className="flex items-start gap-3">
        <div className="mt-0.5 rounded-2xl bg-white/10 p-2 text-wire">
          <Icon className="h-5 w-5" />
        </div>
        <div>
          <h2 className="text-lg font-semibold text-white">{title}</h2>
          <p className="mt-2 text-sm leading-6 text-slate-300">{body}</p>
        </div>
      </div>
    </div>
  )
}

function ResultLoader() {
  const location = useLocation()
  const navigate = useNavigate()
  const { id } = useParams()
  const [result, setResult] = useState(location.state?.result ?? null)
  const [error, setError] = useState('')
  const [isPending, startTransition] = useTransition()

  useEffect(() => {
    const submissionId = location.state?.submissionId ?? id
    if (result || !submissionId) return

    startTransition(() => {
      fetchSubmissionResult(submissionId)
        .then((data) => setResult(data))
        .catch((requestError) => setError(requestError.message))
    })
  }, [id, location.state, result])

  useEffect(() => {
    if (!id && !location.state?.submissionId && !result) {
      navigate('/')
    }
  }, [id, location.state, navigate, result])

  return <ResultPage result={result} isLoading={isPending && !result} error={error} />
}

export default function App() {
  return (
    <Shell>
      <Routes>
        <Route path="/" element={<UploadPage />} />
        <Route path="/result/:id" element={<ResultLoader />} />
        <Route path="/dashboard" element={<DashboardPage />} />
      </Routes>
    </Shell>
  )
}
