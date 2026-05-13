import { ImagePlus, LoaderCircle, SendHorizonal } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { createSubmission, fetchSubmissionResult } from '../api'

function FileDrop({ label, file, onChange }) {
  const preview = file ? URL.createObjectURL(file) : ''

  return (
    <label className="group cursor-pointer rounded-[30px] border border-dashed border-white/15 bg-white/[0.03] p-5 transition hover:border-wire/60 hover:bg-white/[0.05]">
      <div className="flex min-h-72 flex-col justify-between">
        <div>
          <div className="font-mono text-xs uppercase tracking-[0.28em] text-slate-400">{label}</div>
          <div className="mt-3 flex items-center gap-3 text-white">
            <div className="rounded-2xl bg-white/10 p-3 text-wire">
              <ImagePlus className="h-5 w-5" />
            </div>
            <div>
              <p className="text-lg font-semibold">{file ? file.name : 'Drop image or click to browse'}</p>
              <p className="mt-1 text-sm text-slate-400">PNG, JPG, or JPEG supported for the MVP.</p>
            </div>
          </div>
        </div>

        <div className="mt-6 overflow-hidden rounded-[24px] border border-white/10 bg-slate-950/70">
          {preview ? (
            <img src={preview} alt={label} className="h-64 w-full object-contain" />
          ) : (
            <div className="flex h-64 items-center justify-center text-sm text-slate-500">
              Preview appears here after upload
            </div>
          )}
        </div>
      </div>
      <input
        type="file"
        accept="image/png,image/jpeg,image/jpg"
        className="hidden"
        onChange={(event) => onChange(event.target.files?.[0] ?? null)}
      />
    </label>
  )
}

export function UploadPage() {
  const navigate = useNavigate()
  const [studentId, setStudentId] = useState('')
  const [referenceImage, setReferenceImage] = useState(null)
  const [studentImage, setStudentImage] = useState(null)
  const [error, setError] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)

  async function handleSubmit(event) {
    event.preventDefault()
    if (!studentId.trim() || !referenceImage || !studentImage) {
      setError('Student ID, reference image, and student image are all required.')
      return
    }

    setError('')
    setIsSubmitting(true)

    try {
      const submission = await createSubmission({
        studentId: studentId.trim(),
        referenceImage,
        studentImage
      })
      const result = await fetchSubmissionResult(submission.submission_id)
      navigate(`/result/${submission.submission_id}`, {
        state: {
          submissionId: submission.submission_id,
          result
        }
      })
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <div className="grid gap-6 xl:grid-cols-[1.2fr_0.8fr]">
      <form onSubmit={handleSubmit} className="mesh-panel rounded-[32px] border border-white/10 p-6 shadow-glow backdrop-blur">
        <div className="mb-6 flex items-end justify-between gap-4">
          <div>
            <div className="font-mono text-xs uppercase tracking-[0.32em] text-wire">Upload Workspace</div>
            <h2 className="mt-3 text-2xl font-semibold text-white">Run an automated drawing check</h2>
          </div>
          <div className="hidden rounded-full border border-white/10 px-4 py-2 text-sm text-slate-300 md:block">
            Target runtime under 5 seconds
          </div>
        </div>

        <div className="grid gap-5">
          <label className="block">
            <span className="mb-2 block font-mono text-xs uppercase tracking-[0.28em] text-slate-400">Student ID</span>
            <input
              type="text"
              value={studentId}
              onChange={(event) => setStudentId(event.target.value)}
              placeholder="ED-2026-001"
              className="w-full rounded-2xl border border-white/10 bg-slate-950/70 px-4 py-3 text-white outline-none transition placeholder:text-slate-500 focus:border-wire/60"
            />
          </label>

          <div className="grid gap-5 lg:grid-cols-2">
            <FileDrop label="Reference drawing" file={referenceImage} onChange={setReferenceImage} />
            <FileDrop label="Student drawing" file={studentImage} onChange={setStudentImage} />
          </div>
        </div>

        {error ? <div className="mt-4 rounded-2xl border border-red-400/30 bg-red-500/10 px-4 py-3 text-sm text-red-100">{error}</div> : null}

        <button
          type="submit"
          disabled={isSubmitting}
          className="mt-6 inline-flex items-center gap-3 rounded-full bg-white px-6 py-3 text-sm font-semibold text-slate-950 transition hover:scale-[1.01] disabled:cursor-not-allowed disabled:opacity-60"
        >
          {isSubmitting ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <SendHorizonal className="h-4 w-4" />}
          {isSubmitting ? 'Evaluating submission...' : 'Submit for evaluation'}
        </button>
      </form>

      <aside className="space-y-6">
        <div className="rounded-[32px] border border-white/10 bg-white/[0.03] p-6 shadow-glow backdrop-blur">
          <div className="font-mono text-xs uppercase tracking-[0.28em] text-signal">Pipeline</div>
          <ol className="mt-4 space-y-4 text-sm text-slate-300">
            <li>1. Preprocess both images with grayscale conversion, Gaussian blur, thresholding, and Canny edges.</li>
            <li>2. Align student work with ORB feature matching so scale and rotation differences are normalized.</li>
            <li>3. Compare line count, angle drift, shape presence, and spatial alignment against the reference.</li>
            <li>4. Generate a colored overlay for missing, extra, and misaligned structures plus readable feedback.</li>
          </ol>
        </div>

        <div className="rounded-[32px] border border-white/10 bg-white/[0.03] p-6 shadow-glow backdrop-blur">
          <div className="font-mono text-xs uppercase tracking-[0.28em] text-flare">Weighted Rubric</div>
          <div className="mt-4 space-y-3 text-sm text-slate-300">
            <div className="flex items-center justify-between rounded-2xl bg-white/5 px-4 py-3">
              <span>Line presence</span>
              <span className="font-mono text-wire">40%</span>
            </div>
            <div className="flex items-center justify-between rounded-2xl bg-white/5 px-4 py-3">
              <span>Angle accuracy</span>
              <span className="font-mono text-wire">25%</span>
            </div>
            <div className="flex items-center justify-between rounded-2xl bg-white/5 px-4 py-3">
              <span>Position accuracy</span>
              <span className="font-mono text-wire">25%</span>
            </div>
            <div className="flex items-center justify-between rounded-2xl bg-white/5 px-4 py-3">
              <span>Shape correctness</span>
              <span className="font-mono text-wire">10%</span>
            </div>
          </div>
        </div>
      </aside>
    </div>
  )
}
