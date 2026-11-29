/**
 * AudioWorklet processor for capturing microphone audio at 16kHz mono.
 * Reusable component based on Wispr Flow & Web Audio API patterns.
 */
class AudioProcessorWorklet extends AudioWorkletProcessor {
  constructor() {
    super();
  }

  process(inputs, outputs, parameters) {
    const input = inputs[0];
    if (input && input.length > 0) {
      // Send channel 0 Float32Array to the main thread
      this.port.postMessage(input[0]);
    }
    return true;
  }
}

registerProcessor('audio-processor-worklet', AudioProcessorWorklet);
