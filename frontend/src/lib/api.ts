export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

// The API reports failures as {"detail": "..."}, which would otherwise be shown to the learner as
// a raw JSON envelope; anything else is passed through unchanged.
export function errorMessage(body: string, fallback: string): string {
  try {
    const parsed = JSON.parse(body) as { detail?: unknown }
    if (typeof parsed?.detail === 'string') return parsed.detail
  } catch {
    // not JSON, show it as it came
  }
  return body || fallback
}

async function parse<T>(res: Response): Promise<T> {
  if (!res.ok) throw new ApiError(res.status, errorMessage(await res.text(), res.statusText))
  return (await res.json()) as T
}

const json = (method: 'POST' | 'PATCH', body: unknown): RequestInit => ({
  method,
  headers: { 'content-type': 'application/json' },
  body: JSON.stringify(body),
})

export const api = {
  get: <T>(path: string) => fetch(path).then((res) => parse<T>(res)),
  post: <T>(path: string, body: unknown) => fetch(path, json('POST', body)).then((res) => parse<T>(res)),
  patch: <T>(path: string, body: unknown) =>
    fetch(path, json('PATCH', body)).then((res) => parse<T>(res)),
  // FormData goes out untouched: the browser has to set the multipart boundary itself.
  postForm: <T>(path: string, form: FormData) =>
    fetch(path, { method: 'POST', body: form }).then((res) => parse<T>(res)),
}
