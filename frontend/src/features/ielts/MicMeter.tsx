import { useMicLevel } from '../../hooks/useRecorder'

/** Shows that sound is reaching the microphone. A muted microphone is the commonest way to waste a test. */
export function MicMeter({ stream }: { stream: MediaStream | null }) {
  const level = useMicLevel(stream)
  const heard = level > 0.05
  return (
    <div className="mic-meter-wrap">
      <div
        className="mic-meter"
        role="meter"
        aria-label="Microphone volume"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(level * 100)}
        aria-valuetext={heard ? 'Sound detected' : 'No sound detected'}
      >
        <div className="mic-meter-fill" style={{ width: `${Math.round(level * 100)}%` }} />
      </div>
      <span className="small text-muted-sm">{heard ? 'Sound detected' : 'No sound detected yet. Say something.'}</span>
    </div>
  )
}
