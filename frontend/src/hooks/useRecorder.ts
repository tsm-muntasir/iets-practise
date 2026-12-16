import { useCallback, useEffect, useRef, useState } from 'react'

import { checkCapability, classifyMediaError, pickMimeType, recorderError, type Capability, type RecorderError } from '../utils/recorder'

export type RecorderStatus = 'idle' | 'requesting' | 'ready' | 'recording' | 'error'

export interface RecordedAudio {
  blob: Blob
  durationMs: number
}

/** What this browser can do, read once from `window`. */
export function browserCapability(): Capability {
  const hasRecorder = typeof MediaRecorder !== 'undefined'
  return checkCapability({
    secureContext: typeof window !== 'undefined' && window.isSecureContext,
    hasGetUserMedia: typeof navigator !== 'undefined' && typeof navigator.mediaDevices?.getUserMedia === 'function',
    hasMediaRecorder: hasRecorder,
    mimeType: hasRecorder ? pickMimeType((t) => MediaRecorder.isTypeSupported(t)) : null,
  })
}

/**
 * Microphone access and recording with MediaRecorder. The microphone stream is kept between questions
 * (so the permission prompt appears once and starting is quick) and released when the page closes.
 */
export function useRecorder() {
  const [status, setStatus] = useState<RecorderStatus>('idle')
  const [error, setError] = useState<RecorderError | null>(null)
  const [stream, setStream] = useState<MediaStream | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const recorderRef = useRef<MediaRecorder | null>(null)
  const chunksRef = useRef<Blob[]>([])
  const startedAtRef = useRef(0)

  const release = useCallback(() => {
    streamRef.current?.getTracks().forEach((t) => t.stop())
    streamRef.current = null
    setStream(null)
  }, [])

  const fail = useCallback((e: RecorderError) => {
    setError(e)
    setStatus('error')
  }, [])

  const prepare = useCallback(async (): Promise<boolean> => {
    const capability = browserCapability()
    if (!capability.ok && capability.error) {
      fail(capability.error)
      return false
    }
    if (streamRef.current?.active) {
      setError(null)
      setStatus((s) => (s === 'recording' ? s : 'ready'))
      return true
    }
    setStatus('requesting')
    try {
      const media = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } })
      streamRef.current = media
      setStream(media)
      media.getAudioTracks().forEach((track) =>
        track.addEventListener('ended', () => {
          // A headset was unplugged or the system took the microphone away.
          streamRef.current = null
          setStream(null)
          if (recorderRef.current && recorderRef.current.state !== 'inactive') recorderRef.current.stop()
          fail(recorderError('interrupted'))
        }),
      )
      setError(null)
      setStatus('ready')
      return true
    } catch (e) {
      fail(classifyMediaError((e as { name?: string }).name))
      return false
    }
  }, [fail])

  const start = useCallback(async (): Promise<boolean> => {
    if (!(await prepare())) return false
    const media = streamRef.current
    if (!media) return false
    try {
      const mimeType = pickMimeType((t) => MediaRecorder.isTypeSupported(t))
      const recorder = new MediaRecorder(media, mimeType ? { mimeType } : undefined)
      chunksRef.current = []
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunksRef.current.push(event.data)
      }
      recorder.onerror = () => fail(recorderError('interrupted'))
      recorder.start(1000) // a chunk every second, so a crash loses at most the last second
      recorderRef.current = recorder
      startedAtRef.current = performance.now()
      setStatus('recording')
      return true
    } catch {
      fail(recorderError('failed'))
      return false
    }
  }, [prepare, fail])

  /** Stops and returns what was recorded, or null if nothing was recording. */
  const stop = useCallback((): Promise<RecordedAudio | null> => {
    return new Promise((resolve) => {
      const recorder = recorderRef.current
      if (!recorder || recorder.state === 'inactive') {
        resolve(null)
        return
      }
      recorder.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || 'audio/webm' })
        recorderRef.current = null
        setStatus(streamRef.current ? 'ready' : 'idle')
        resolve({ blob, durationMs: Math.round(performance.now() - startedAtRef.current) })
      }
      recorder.stop()
    })
  }, [])

  useEffect(
    () => () => {
      if (recorderRef.current && recorderRef.current.state !== 'inactive') recorderRef.current.stop()
      streamRef.current?.getTracks().forEach((t) => t.stop())
    },
    [],
  )

  return { status, error, stream, prepare, start, stop, release }
}

/** A level between 0 and 1 that follows how loud the microphone is, so a muted microphone is obvious. */
export function useMicLevel(stream: MediaStream | null): number {
  const [level, setLevel] = useState(0)
  useEffect(() => {
    if (!stream) {
      setLevel(0)
      return
    }
    const Ctx = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
    if (!Ctx) return
    const context = new Ctx()
    const analyser = context.createAnalyser()
    analyser.fftSize = 512
    context.createMediaStreamSource(stream).connect(analyser)
    const samples = new Uint8Array(analyser.fftSize)
    let frame = 0
    const tick = () => {
      analyser.getByteTimeDomainData(samples)
      let peak = 0
      for (const v of samples) peak = Math.max(peak, Math.abs(v - 128))
      setLevel(Math.min(1, peak / 64))
      frame = requestAnimationFrame(tick)
    }
    tick()
    return () => {
      cancelAnimationFrame(frame)
      void context.close()
    }
  }, [stream])
  return level
}
