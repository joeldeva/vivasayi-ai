import { useRef, useCallback, useState } from 'react';

/**
 * Audio recording hook - captures microphone audio as 16kHz mono PCM,
 * converts to base64, and streams chunks via callback.
 * 
 * Adapted from Rasa Voice Interface & Wispr Quickstart:
 * - Float32 to Int16 PCM conversion
 * - Energy-based voice activity & silence detection
 * - Base64 transport encoding
 */

// Convert Float32 audio samples to 16-bit PCM (Int16)
export function floatTo16BitPCM(float32Array) {
  const buffer = new ArrayBuffer(float32Array.length * 2);
  const view = new DataView(buffer);
  for (let i = 0; i < float32Array.length; i++) {
    const s = Math.max(-1, Math.min(1, float32Array[i]));
    view.setInt16(i * 2, s < 0 ? s * 0x8000 : s * 0x7FFF, true); // Little endian
  }
  return buffer;
}

// Convert ArrayBuffer to base64 string
export function arrayBufferToBase64(buffer) {
  const bytes = new Uint8Array(buffer);
  let binary = '';
  const len = bytes.byteLength;
  for (let i = 0; i < len; i++) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary);
}

// Root-mean-square calculation for energy-based VAD
export function calculateRMS(float32Array) {
  let sum = 0;
  for (let i = 0; i < float32Array.length; i++) {
    sum += float32Array[i] * float32Array[i];
  }
  return Math.sqrt(sum / float32Array.length);
}

const SILENCE_THRESHOLD = 0.015; // Threshold for background vs speech
const SILENCE_DURATION_MS = 1400; // 1.4 seconds of silence triggers speech.end
const SPEECH_MIN_DURATION_MS = 350; // Minimum speech time before silence detection arms

export function useAudioRecorder({
  onAudioChunk,
  onSilenceDetected,
  sampleRate = 16000,
} = {}) {
  const [isRecording, setIsRecording] = useState(false);

  const audioContextRef = useRef(null);
  const streamRef = useRef(null);
  const processorRef = useRef(null);
  const sourceRef = useRef(null);

  const positionRef = useRef(0);
  const silenceStartRef = useRef(null);
  const speechDetectedRef = useRef(false);
  const speechStartTimeRef = useRef(null);
  const isRecordingRef = useRef(false);

  // Buffer samples to form regular ~500ms - 1000ms chunks for Wispr
  const audioBufferRef = useRef([]);
  const samplesAccumulatedRef = useRef(0);
  const SAMPLES_PER_CHUNK = Math.floor(sampleRate * 0.5); // 0.5s chunks (8000 samples)

  const flushAudioBuffer = useCallback(() => {
    if (audioBufferRef.current.length === 0) return;

    const totalLength = audioBufferRef.current.reduce((acc, arr) => acc + arr.length, 0);
    const merged = new Float32Array(totalLength);
    let offset = 0;
    for (const chunk of audioBufferRef.current) {
      merged.set(chunk, offset);
      offset += chunk.length;
    }

    const pcm = floatTo16BitPCM(merged);
    const base64 = arrayBufferToBase64(pcm);

    const pos = positionRef.current;
    positionRef.current += 1;
    onAudioChunk?.(base64, pos);

    audioBufferRef.current = [];
    samplesAccumulatedRef.current = 0;
  }, [onAudioChunk]);

  const startRecording = useCallback(async () => {
    try {
      if (!navigator?.mediaDevices?.getUserMedia) {
        const unavailErr = new Error('Browser microphone API is unavailable (requires HTTPS or localhost).');
        unavailErr.code = 'MIC_UNAVAILABLE';
        throw unavailErr;
      }

      // 1. Get user media with acoustic echo cancellation and noise suppression
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          sampleRate: sampleRate,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });

      streamRef.current = stream;

      // 2. Audio Context at target sample rate
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      const audioContext = new AudioCtx({ sampleRate: sampleRate });
      audioContextRef.current = audioContext;

      if (audioContext.state === 'suspended') {
        await audioContext.resume();
      }

      const source = audioContext.createMediaStreamSource(stream);
      sourceRef.current = source;

      positionRef.current = 0;
      silenceStartRef.current = null;
      speechDetectedRef.current = false;
      speechStartTimeRef.current = null;
      audioBufferRef.current = [];
      samplesAccumulatedRef.current = 0;
      isRecordingRef.current = true;

      // 3. Audio processor node
      const bufferSize = 4096;
      const processor = audioContext.createScriptProcessor(bufferSize, 1, 1);
      processorRef.current = processor;

      processor.onaudioprocess = (event) => {
        if (!isRecordingRef.current) return;

        const inputData = event.inputBuffer.getChannelData(0);
        const float32 = new Float32Array(inputData);

        // VAD / Silence analysis
        const rms = calculateRMS(float32);
        const now = Date.now();

        if (rms > SILENCE_THRESHOLD) {
          silenceStartRef.current = null;
          if (!speechDetectedRef.current) {
            speechDetectedRef.current = true;
            speechStartTimeRef.current = now;
          }
        } else {
          if (silenceStartRef.current === null) {
            silenceStartRef.current = now;
          } else if (speechDetectedRef.current) {
            const speechDuration = now - (speechStartTimeRef.current || now);
            const silenceDuration = now - silenceStartRef.current;

            if (silenceDuration >= SILENCE_DURATION_MS && speechDuration >= SPEECH_MIN_DURATION_MS) {
              // End of speech triggered!
              flushAudioBuffer();
              isRecordingRef.current = false;
              onSilenceDetected?.(positionRef.current);
              return;
            }
          }
        }

        // Collect audio into uniform chunks
        audioBufferRef.current.push(new Float32Array(float32));
        samplesAccumulatedRef.current += float32.length;

        if (samplesAccumulatedRef.current >= SAMPLES_PER_CHUNK) {
          flushAudioBuffer();
        }
      };

      source.connect(processor);
      // Connect to a mute destination to ensure ScriptProcessor fires in all browsers
      const gainNode = audioContext.createGain();
      gainNode.gain.value = 0;
      processor.connect(gainNode);
      gainNode.connect(audioContext.destination);

      setIsRecording(true);
    } catch (err) {
      console.error('Failed to start recording:', err);
      setIsRecording(false);
      if (err?.name === 'NotAllowedError' || err?.name === 'PermissionDeniedError') {
        err.code = 'MIC_PERMISSION_DENIED';
      } else if (err?.name === 'NotFoundError' || err?.name === 'DevicesNotFoundError') {
        err.code = 'MIC_NOT_FOUND';
      }
      throw err;
    }
  }, [sampleRate, flushAudioBuffer, onSilenceDetected]);

  const stopRecording = useCallback(() => {
    isRecordingRef.current = false;

    if (processorRef.current) {
      try {
        processorRef.current.disconnect();
      } catch (e) {}
      processorRef.current = null;
    }
    if (sourceRef.current) {
      try {
        sourceRef.current.disconnect();
      } catch (e) {}
      sourceRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    if (audioContextRef.current) {
      audioContextRef.current.close().catch(() => {});
      audioContextRef.current = null;
    }

    setIsRecording(false);
  }, []);

  return {
    startRecording,
    stopRecording,
    isRecording,
    flushAudioBuffer,
  };
}
