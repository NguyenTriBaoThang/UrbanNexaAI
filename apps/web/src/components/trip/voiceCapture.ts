/** One bounded mono recording. Detect pauses from the ambient level rather than a fixed mic volume. */
export class Utterance {
  private samples: Float32Array
  private size = 0
  private voiced = 0
  private last = 0
  private floor = 0.00035
  private peak = 0
  level = 0

  constructor(private rate: number) {
    this.samples = new Float32Array(rate * 18)
  }

  append(frame: Float32Array): 'continue' | 'done' | 'silent' {
    if (this.size + frame.length > this.samples.length) return this.last ? 'done' : 'silent'
    this.samples.set(frame, this.size)
    this.size += frame.length
    const rms = Math.sqrt(frame.reduce((sum, x) => sum + x * x, 0) / frame.length)
    this.level = Math.min(1, Math.sqrt(rms * 12))
    this.peak = Math.max(this.peak, rms)
    const seconds = frame.length / this.rate
    // Follow decreases quickly and increases slowly, so a sustained vowel stays above the floor.
    this.floor += (rms - this.floor) * Math.min(1, seconds * (rms < this.floor ? 12 : .35))
    if (rms > Math.max(.00065, Math.min(.014, this.floor * 2.4))) {
      this.voiced += frame.length
      this.last = this.size
    }
    if (this.voiced >= this.rate * .1 && this.size - this.last > this.rate * 1.2) return 'done'
    if (this.voiced < this.rate * .1 && this.size > this.rate * 12) return 'silent'
    return 'continue'
  }

  pcm(): ArrayBuffer | null {
    if (this.size < this.rate * .2 || this.peak < .00015) return null
    const ratio = this.rate / 16000
    const buffer = new ArrayBuffer(2 * Math.floor(this.size / ratio))
    const pcm = new DataView(buffer)
    // Lift a quiet mic before Whisper's own speech filter, with headroom for peaks.
    const gain = Math.min(32, Math.max(1, .08 / this.peak))
    for (let i = 0; i < buffer.byteLength / 2; i++) {
      const first = Math.floor(i * ratio)
      const end = Math.max(first + 1, Math.floor((i + 1) * ratio))
      let sum = 0
      for (let j = first; j < end; j++) sum += this.samples[j]
      pcm.setInt16(i * 2, Math.max(-1, Math.min(1, gain * sum / (end - first))) * 32767, true)
    }
    return buffer
  }
}
