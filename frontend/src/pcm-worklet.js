class PcmCapture extends AudioWorkletProcessor {
  process(inputs) {
    const channel = inputs[0]?.[0]
    if (channel?.length) this.port.postMessage(channel)
    return true
  }
}
registerProcessor('indus-pcm-capture', PcmCapture)
