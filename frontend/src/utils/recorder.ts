/** Choosing a recording format and explaining microphone problems. No browser APIs are called here. */

/** In order of preference. Chrome, Edge and Firefox record WebM or Ogg. Safari records MP4. */
export const PREFERRED_TYPES = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4'] as const

export function pickMimeType(isTypeSupported: (type: string) => boolean): string | null {
  return PREFERRED_TYPES.find((t) => isTypeSupported(t)) ?? null
}

export type RecorderErrorCode =
  | 'unsupported'
  | 'insecure'
  | 'denied'
  | 'no_device'
  | 'in_use'
  | 'interrupted'
  | 'failed'

export interface RecorderError {
  code: RecorderErrorCode
  title: string
  help: string
}

const MESSAGES: Record<RecorderErrorCode, { title: string; help: string }> = {
  unsupported: {
    title: 'This browser cannot record audio',
    help: 'Use a current version of Chrome, Edge, Firefox or Safari. The mock test needs a microphone, because it assesses your speaking.',
  },
  insecure: {
    title: 'Recording needs a secure connection',
    help: 'Open the site with an address that starts with https://. Browsers block the microphone on other pages.',
  },
  denied: {
    title: 'Microphone access is blocked',
    help: 'Allow the microphone for this site in your browser settings (usually the lock or camera icon beside the address), then try again.',
  },
  no_device: {
    title: 'No microphone found',
    help: 'Connect a microphone or headset, check that it is not disabled in your system settings, then try again.',
  },
  in_use: {
    title: 'The microphone is busy',
    help: 'Another app or browser tab may be using it. Close it and try again.',
  },
  interrupted: {
    title: 'The recording was interrupted',
    help: 'The microphone stopped working, for example because a headset was unplugged. Reconnect it and try again.',
  },
  failed: {
    title: 'The microphone could not be started',
    help: 'Reload the page and try again. If it keeps happening, try another browser.',
  },
}

export function recorderError(code: RecorderErrorCode): RecorderError {
  return { code, ...MESSAGES[code] }
}

/** Maps the `name` of a getUserMedia or MediaRecorder error to something a learner can act on. */
export function classifyMediaError(name: string | undefined): RecorderError {
  switch (name) {
    case 'NotAllowedError':
    case 'SecurityError':
    case 'PermissionDeniedError':
      return recorderError('denied')
    case 'NotFoundError':
    case 'DevicesNotFoundError':
    case 'OverconstrainedError':
      return recorderError('no_device')
    case 'NotReadableError':
    case 'TrackStartError':
    case 'AbortError':
      return recorderError('in_use')
    default:
      return recorderError('failed')
  }
}

export interface Capability {
  ok: boolean
  error: RecorderError | null
}

/** What this browser supports, from values the caller reads from `window`. */
export function checkCapability(env: {
  secureContext: boolean
  hasGetUserMedia: boolean
  hasMediaRecorder: boolean
  mimeType: string | null
}): Capability {
  if (!env.secureContext) return { ok: false, error: recorderError('insecure') }
  if (!env.hasGetUserMedia || !env.hasMediaRecorder || env.mimeType === null) {
    return { ok: false, error: recorderError('unsupported') }
  }
  return { ok: true, error: null }
}
