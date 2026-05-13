const API_BASE = import.meta.env.VITE_API_BASE_URL

async function parseResponse(response) {
  if (!response.ok) {
    let message = 'Request failed.'
    try {
      const data = await response.json()
      message = data.detail ?? message
    } catch {
      // Ignore parse failures and fall back to generic message.
    }
    throw new Error(message)
  }
  return response.json()
}

export async function createSubmission({ studentId, referenceImage, studentImage }) {
  const formData = new FormData()
  formData.append('student_id', studentId)
  formData.append('reference_image', referenceImage)
  formData.append('student_image', studentImage)

  const response = await fetch(`${API_BASE}/upload`, {
    method: 'POST',
    body: formData
  })
  return parseResponse(response)
}

export async function fetchSubmissionResult(id) {
  const response = await fetch(`${API_BASE}/result/${id}`)
  return parseResponse(response)
}

export async function fetchSubmissions() {
  const response = await fetch(`${API_BASE}/submissions`)
  return parseResponse(response)
}

export function getExportUrl(format) {
  return `${API_BASE}/export?format=${format}`
}

export function getAssetUrl(path) {
  if (!path) return ''
  if (path.startsWith('http')) return path
  return `${API_BASE}${path}`
}
