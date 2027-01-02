// Batch mono frames off the main thread. Output is silent to avoid feedback.
class VoiceCapture extends AudioWorkletProcessor {
  constructor() {
    super()
    this.frame = new Float32Array(1024)
    this.used = 0
  }

  process(inputs) {
    const samples = inputs[0]?.[0]
    if (!samples) return true
    for (const sample of samples) {
      this.frame[this.used++] = sample
      if (this.used === this.frame.length) {
        this.port.postMessage(this.frame)
        this.used = 0
      }
    }
    return true
  }
}
registerProcessor('voice-capture', VoiceCapture)
