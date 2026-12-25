import { endSession, getToken } from '@/lib/session'

const NETWORK_MESSAGE = "We couldn't reach Twiggy. Check your connection and try again."
const SERVER_MESSAGE = 'Something went wrong on our side. Try again in a moment.'

interface ErrorBody {
  detail?: string | { loc: (string | number)[]; msg: string }[]
  dish_id?: string
  warning?: string
}

/** Any failed request. Its message can always be shown to the user. */
export class ApiError extends Error {
  readonly status: number // 0 means there was no answer at all
  readonly fields: Record<string, string> // message by field name
  readonly unsafe: { dishId: string; warning: string } | null

  constructor(status: number, body: ErrorBody | null) {
    const fields: Record<string, string> = {}
    let message = status === 0 ? NETWORK_MESSAGE : SERVER_MESSAGE
    if (typeof body?.detail === 'string') {
      message = body.detail
    } else if (Array.isArray(body?.detail)) {
      for (const { loc, msg } of body.detail) fields[String(loc.at(-1))] ??= msg
      message = body.detail.map(({ msg }) => msg).join('. ') || message
    }
    super(message)
    this.status = status
    this.fields = fields
    this.unsafe =
      status === 422 && body?.warning != null && body.dish_id != null
        ? { dishId: body.dish_id, warning: body.warning }
        : null
  }

  /** The request may or may not have taken effect. */
  get isUncertain() {
    return this.status === 0 || this.status >= 500
  }
}

export function messageOf(error: unknown) {
  return error instanceof ApiError ? error.message : SERVER_MESSAGE
}

// How far the server's clock is ahead of ours, so that a wrong clock can't expire a bill early.
let clockOffset = 0
export const serverNow = () => Date.now() + clockOffset

type Method = 'GET' | 'POST' | 'PUT' | 'DELETE'

interface Options {
  body?: unknown
  signal?: AbortSignal
}

/** Send a request, and return the reply with its text, or without it if it should be streamed. */
async function send(method: Method, path: string, { body, signal }: Options, stream: boolean) {
  const token = getToken()
  const headers = new Headers()
  if (token) headers.set('Authorization', `Bearer ${token}`)
  const isFile = body instanceof Blob
  if (body !== undefined) headers.set('Content-Type', isFile ? body.type : 'application/json')

  let response: Response
  let text = ''
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers,
      body: body === undefined || isFile ? body : JSON.stringify(body),
      signal,
    })
    if (!stream || !response.ok) text = await response.text()
  } catch (error) {
    if (signal?.aborted) throw error
    throw new ApiError(0, null)
  }

  const date = Date.parse(response.headers.get('Date') ?? '')
  if (!Number.isNaN(date)) clockOffset = date - Date.now()

  const data = parseJson(text)
  if (response.ok) return { response, data }
  // Without a token this is the login form, where 401 means a wrong password.
  if (response.status === 401 && token) endSession(token)
  throw new ApiError(response.status, data as ErrorBody | null)
}

export async function request<T>(method: Method, path: string, options: Options = {}): Promise<T> {
  return (await send(method, path, options, false)).data as T
}

/** For a reply that is a file, such as sound. */
export async function requestBlob(method: Method, path: string, options: Options = {}): Promise<Blob> {
  const { response } = await send(method, path, options, true)
  try {
    return await response.blob()
  } catch (error) {
    if (options.signal?.aborted) throw error
    throw new ApiError(0, null)
  }
}

/**
 * Yield each event of a stream as it arrives. The browser's own EventSource can't send our token.
 * Leaving the loop, or aborting the signal, closes the connection.
 */
export async function* stream<T>(method: Method, path: string, options: Options = {}): AsyncGenerator<T> {
  const { response } = await send(method, path, options, true)
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader()
  let unread = ''
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) return
      const lines = (unread + value).split('\n')
      unread = lines.pop()! // the last line may not be complete yet
      for (const line of lines) {
        if (line.startsWith('data:')) yield JSON.parse(line.slice(5)) as T
      }
    }
  } catch (error) {
    if (options.signal?.aborted) throw error
    throw new ApiError(0, null)
  } finally {
    void reader.cancel().catch(() => {})
  }
}

function parseJson(text: string): unknown {
  try {
    return JSON.parse(text)
  } catch {
    return null // an empty 204, or an error page from a proxy
  }
}
