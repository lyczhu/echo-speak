export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

async function parse<T>(res: Response): Promise<T> {
  if (!res.ok) throw new ApiError(res.status, await res.text())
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
