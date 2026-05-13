import { AlertTriangle, ChevronLeft, Crosshair, DraftingCompass, LocateFixed, Shapes } from 'lucide-react'
import { Link } from 'react-router-dom'
import { getAssetUrl } from '../api'

const toneClasses = {
  wire: 'bg-wire/10 text-wire',
  signal: 'bg-signal/10 text-signal',
  flare: 'bg-flare/10 text-flare'
}

function StatCard({ icon: Icon, label, value, tone = 'wire' }) {
  return (
    <div className="rounded-[28px] border border-white/10 bg-white/[0.03] p-5 shadow-glow backdrop-blur">
      <div className="flex items-center gap-3">
        <div className={`rounded-2xl p-3 ${toneClasses[tone] ?? toneClasses.wire}`}>
          <Icon className="h-5 w-5" />
        </div>
        <div>
          <div className="font-mono text-xs uppercase tracking-[0.28em] text-slate-400">{label}</div>
          <div className="mt-2 text-2xl font-semibold text-white">{value}</div>
        </div>
      </div>
    </div>
  )
}

function ImagePanel({ title, src }) {
  return (
    <div className="overflow-hidden rounded-[30px] border border-white/10 bg-slate-950/70 shadow-glow">
      <div className="border-b border-white/10 px-5 py-4">
        <div className="font-mono text-xs uppercase tracking-[0.28em] text-slate-400">{title}</div>
      </div>
      <img src={src} alt={title} className="h-[28rem] w-full object-contain" />
    </div>
  )
}

export function ResultPage({ result, isLoading, error }) {
  if (isLoading) {
    return (
      <div className="rounded-[32px] border border-white/10 bg-white/[0.03] p-10 text-center text-slate-300 shadow-glow">
        Processing and loading the evaluation result...
      </div>
    )
  }

  if (error) {
    return (
      <div className="rounded-[32px] border border-red-400/30 bg-red-500/10 p-8 text-red-100 shadow-glow">
        Failed to load result: {error}
      </div>
    )
  }

  if (!result) return null

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-4">
        <div>
          <div className="font-mono text-xs uppercase tracking-[0.3em] text-wire">Result</div>
          <h2 className="mt-3 text-3xl font-semibold text-white">Submission {result.student_id}</h2>
        </div>
        <Link
          to="/"
          className="inline-flex items-center gap-2 rounded-full border border-white/10 px-4 py-2 text-sm text-slate-300 transition hover:bg-white/10 hover:text-white"
        >
          <ChevronLeft className="h-4 w-4" />
          New evaluation
        </Link>
      </div>

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <StatCard icon={DraftingCompass} label="Final score" value={`${result.score}%`} />
        <StatCard icon={Shapes} label="Structure similarity" value={`${result.breakdown.structure_similarity_score}%`} tone="flare" />
        <StatCard icon={Crosshair} label="Line matching" value={`${result.breakdown.line_matching_score}%`} />
        <StatCard icon={LocateFixed} label="Alignment quality" value={`${result.breakdown.alignment_quality_score}%`} tone="signal" />
      </div>

      <div className="grid gap-6 xl:grid-cols-[1.15fr_0.85fr]">
        <section className="space-y-6">
          <div className="grid gap-6 lg:grid-cols-2">
            <ImagePanel title="Reference drawing" src={getAssetUrl(result.reference_image_url)} />
            <ImagePanel title="Student drawing" src={getAssetUrl(result.student_image_url)} />
          </div>
          <ImagePanel title="Difference overlay" src={getAssetUrl(result.diff_image_url)} />
        </section>

        <aside className="space-y-6">
          <div className="rounded-[32px] border border-white/10 bg-white/[0.03] p-6 shadow-glow backdrop-blur">
            <div className="font-mono text-xs uppercase tracking-[0.28em] text-signal">Feedback</div>
            <div className="mt-4 space-y-3">
              {result.feedback.map((item) => (
                <div key={item} className="rounded-2xl border border-white/10 bg-slate-950/50 px-4 py-3 text-sm text-slate-300">
                  {item}
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-[32px] border border-white/10 bg-white/[0.03] p-6 shadow-glow backdrop-blur">
            <div className="flex items-center gap-3">
              <AlertTriangle className="h-5 w-5 text-flare" />
              <div className="font-mono text-xs uppercase tracking-[0.28em] text-flare">Detected issues</div>
            </div>
            <p className="mt-4 text-sm leading-6 text-slate-300">{result.errors_summary}</p>

            <div className="mt-6 grid gap-3 text-sm text-slate-300">
              <div className="flex items-center justify-between rounded-2xl bg-white/5 px-4 py-3">
                <span>Average angle deviation</span>
                <span className="font-mono text-white">{result.metrics.line_matching.average_angle_deviation}&deg;</span>
              </div>
              <div className="flex items-center justify-between rounded-2xl bg-white/5 px-4 py-3">
                <span>Average position offset</span>
                <span className="font-mono text-white">{result.metrics.line_matching.average_midpoint_offset}px</span>
              </div>
              <div className="flex items-center justify-between rounded-2xl bg-white/5 px-4 py-3">
                <span>Reference lines</span>
                <span className="font-mono text-white">{result.metrics.line_matching.reference_count}</span>
              </div>
              <div className="flex items-center justify-between rounded-2xl bg-white/5 px-4 py-3">
                <span>Student lines</span>
                <span className="font-mono text-white">{result.metrics.line_matching.student_count}</span>
              </div>
              <div className="flex items-center justify-between rounded-2xl bg-white/5 px-4 py-3">
                <span>Alignment method</span>
                <span className="font-mono text-white">{result.metrics.alignment_quality.method}</span>
              </div>
              <div className="flex items-center justify-between rounded-2xl bg-white/5 px-4 py-3">
                <span>Noise penalty</span>
                <span className="font-mono text-white">{result.breakdown.noise_penalty_score}</span>
              </div>
            </div>
          </div>
        </aside>
      </div>
    </div>
  )
}
