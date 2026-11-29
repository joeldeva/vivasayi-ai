import { useState, useCallback, useRef, useEffect } from 'react';
import { useAudioRecorder } from './useAudioRecorder';
import { useSpeechSynthesis } from './useSpeechSynthesis';

/**
 * Voice loop state machine:
 * IDLE -> LISTENING -> THINKING -> SPEAKING -> LISTENING (continuous hands-free loop)
 *
 * Implements:
 * - Hands-free continuous loop after initial activation
 * - Wispr Flow WebSocket streaming with Web Speech API fallback
 * - End-of-speech VAD detection
 * - Voice commands: stop, repeat, continue, change language (Tamil, English, code-mixed)
 * - Anti-self-hearing: Mic muted during TTS + echo cancellation + cooldown
 */

// Spoken command patterns in English and Tamil
const COMMAND_PATTERNS = {
  stop: /\b(stop|halt|quit|exit|நிறுத்து|நில்|முடியும்|stop speaking)\b/i,
  repeat: /\b(repeat|again|say again|once more|மீண்டும் சொல்லு|மீண்டும்|மறுபடியும்)\b/i,
  continue: /\b(continue|proceed|keep going|தொடர்|தொடருங்கள்|பேசு)\b/i,
  changeLang: /\b(change language|switch language|மொழி மாற்று|மொழி|speak in tamil|speak in english|தமிழில் பேசு|ஆங்கிலத்தில் பேசு)\b/i,
};

function detectCommand(text) {
  if (!text) return null;
  const lower = text.toLowerCase().trim();
  for (const [cmd, pattern] of Object.entries(COMMAND_PATTERNS)) {
    if (pattern.test(lower)) return cmd;
  }
  return null;
}

function detectTargetLanguage(text) {
  const lower = text.toLowerCase();
  if (/\b(tamil|தமிழ்|தமிழில்)\b/i.test(lower)) return 'ta';
  if (/\b(english|ஆங்கிலம்|ஆங்கிலத்தில்)\b/i.test(lower)) return 'en';
  return 'auto';
}

function getSpeechSynthesisLang(lang) {
  switch (lang) {
    case 'ta':
      return 'ta-IN';
    case 'en':
      return 'en-US';
    default:
      return 'en-US';
  }
}

export function useVoiceLoop() {
  const [state, setState] = useState('idle'); // idle | listening | thinking | speaking | error
  const [partialTranscript, setPartialTranscript] = useState('');
  const [finalTranscript, setFinalTranscript] = useState('');
  const [assistantText, setAssistantText] = useState('');
  const [currentLanguage, setCurrentLanguage] = useState('auto'); // 'auto' | 'ta' | 'en'
  const [error, setError] = useState(null);
  const [wisprConfigured, setWisprConfigured] = useState(false);
  const [keyStatus, setKeyStatus] = useState('Key not set');

  const wsRef = useRef(null);
  const stateRef = useRef(state);
  const langRef = useRef(currentLanguage);
  const lastResponseRef = useRef('');
  const modeRef = useRef('wispr'); // 'wispr' or 'webspeech'
  const webSpeechRecognitionRef = useRef(null);
  const resumeTimerRef = useRef(null);
  const announcedKeyNotSetRef = useRef(false);

  useEffect(() => {
    stateRef.current = state;
  }, [state]);

  useEffect(() => {
    langRef.current = currentLanguage;
  }, [currentLanguage]);

  const { speak, cancelSpeech } = useSpeechSynthesis();

  // Forward audio chunks to backend WebSocket
  const handleAudioChunk = useCallback((base64Audio, position) => {
    if (
      wsRef.current?.readyState === WebSocket.OPEN &&
      stateRef.current === 'listening' &&
      modeRef.current === 'wispr'
    ) {
      wsRef.current.send(
        JSON.stringify({
          type: 'audio',
          audio: base64Audio,
          position: position,
        })
      );
    }
  }, []);

  // End of speech detected by local VAD
  const handleSilenceDetected = useCallback((totalPackets) => {
    if (stateRef.current !== 'listening') return;

    if (wsRef.current?.readyState === WebSocket.OPEN && modeRef.current === 'wispr') {
      wsRef.current.send(
        JSON.stringify({
          type: 'commit',
          total_packets: totalPackets,
        })
      );
    }

    setState('thinking');
    recorderStop();
  }, []);

  const {
    startRecording: recorderStart,
    stopRecording: recorderStop,
  } = useAudioRecorder({
    onAudioChunk: handleAudioChunk,
    onSilenceDetected: handleSilenceDetected,
    sampleRate: 16000,
  });

  // Resume listening helper with echo cooldown
  const resumeListening = useCallback(() => {
    if (resumeTimerRef.current) clearTimeout(resumeTimerRef.current);

    setPartialTranscript('');
    setState('listening');

    // 350ms delay to prevent mic picking up TTS trailing echo or room reverb
    resumeTimerRef.current = setTimeout(async () => {
      if (stateRef.current === 'listening') {
        if (modeRef.current === 'webspeech') {
          startWebSpeech();
        } else {
          try {
            await recorderStart();
          } catch (err) {
            console.error('Failed to restart mic recording:', err);
            setError('Microphone access interrupted. Tap orb to retry.');
            setState('error');
          }
        }
      }
    }, 350);
  }, [recorderStart]);

  // Voice output playback and automatic cycle back to listening
  const speakAndResume = useCallback(
    (text, lang) => {
      setState('speaking');

      // State-gating: Stop mic immediately during speaking to avoid self-transcription
      recorderStop();
      stopWebSpeech();

      // Clean [DEMO] tag for audio utterance if present
      const cleanVoiceText = text.replace(/^\[DEMO\]\s*/i, '');
      const ttsLang = getSpeechSynthesisLang(lang || langRef.current);

      speak(cleanVoiceText, ttsLang, () => {
        // Automatically resume listening!
        resumeListening();
      });
    },
    [speak, recorderStop, resumeListening]
  );

  // Command & Intent Processor
  const processCommandOrText = useCallback(
    (text, language) => {
      const recognized = text.trim();
      if (!recognized) {
        resumeListening();
        return;
      }

      setState('thinking');
      recorderStop();
      stopWebSpeech();

      const cmd = detectCommand(recognized);

      if (cmd === 'stop') {
        const farewell =
          langRef.current === 'ta'
            ? 'வணக்கம், பின்னர் சந்திப்போம்!'
            : 'Assistant paused. Tap the orb whenever you need me again.';
        setAssistantText(farewell);
        speak(farewell, getSpeechSynthesisLang(langRef.current), () => {
          setState('idle');
          disconnectWS();
        });
        return;
      }

      if (cmd === 'repeat') {
        const textToRepeat =
          lastResponseRef.current ||
          (langRef.current === 'ta'
            ? 'மீண்டும் சொல்ல எதுவும் இல்லை.'
            : 'There is nothing to repeat yet.');
        speakAndResume(textToRepeat, langRef.current);
        return;
      }

      if (cmd === 'continue') {
        const prompt =
          langRef.current === 'ta'
            ? 'நான் தயாராக உள்ளேன். உங்கள் கேள்வியைக் கேளுங்கள்.'
            : 'Listening. How can I help with your crops or farm today?';
        setAssistantText(prompt);
        speakAndResume(prompt, langRef.current);
        return;
      }

      if (cmd === 'changeLang') {
        const target = detectTargetLanguage(recognized);
        const newLang =
          target !== 'auto'
            ? target
            : langRef.current === 'ta'
            ? 'en'
            : 'ta';

        setCurrentLanguage(newLang);
        langRef.current = newLang;

        if (wsRef.current?.readyState === WebSocket.OPEN) {
          wsRef.current.send(
            JSON.stringify({
              type: 'language.change',
              language: newLang,
            })
          );
        }

        const notify =
          newLang === 'ta'
            ? 'மொழி தமிழுக்கு மாற்றப்பட்டது. என்ன உதவி வேண்டும்?'
            : 'Language switched to English. How can I assist you?';

        setAssistantText(notify);
        lastResponseRef.current = notify;
        speakAndResume(notify, newLang);
        return;
      }

      // If regular query, send to backend for demo agricultural response
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(
          JSON.stringify({
            type: 'process_command',
            text: recognized,
            language: language || langRef.current,
          })
        );
      } else {
        // Local fallback response if offline or disconnected
        const fallbackText =
          language === 'ta'
            ? '[DEMO] வணக்கம்! இது விவசாயி AI-ன் டெமோ பதில். பயிர் மற்றும் உரம் பற்றிய கேள்விகளுக்கு தயாராக உள்ளேன்.'
            : '[DEMO] Hello! This is a demo response from Vivasayi AI. I am ready to advise on your farming and crops.';
        setAssistantText(fallbackText);
        lastResponseRef.current = fallbackText;
        speakAndResume(fallbackText, language);
      }
    },
    [speak, speakAndResume, resumeListening, recorderStop]
  );

  // Web Speech API fallback engine
  const startWebSpeech = useCallback(() => {
    const SpeechRecognition =
      window.SpeechRecognition || window.webkitSpeechRecognition;

    if (!SpeechRecognition) {
      console.warn('Web Speech API not available');
      return;
    }

    try {
      stopWebSpeech();

      const recognition = new SpeechRecognition();
      recognition.continuous = false;
      recognition.interimResults = true;
      recognition.maxAlternatives = 1;
      recognition.lang = getSpeechSynthesisLang(langRef.current);

      recognition.onresult = (event) => {
        let interim = '';
        let final = '';

        for (let i = event.resultIndex; i < event.results.length; i++) {
          const item = event.results[i];
          if (item.isFinal) {
            final += item[0].transcript;
          } else {
            interim += item[0].transcript;
          }
        }

        if (interim) {
          setPartialTranscript(interim);
        }

        if (final) {
          setFinalTranscript(final);
          setPartialTranscript('');
          processCommandOrText(final, langRef.current);
        }
      };

      recognition.onerror = (e) => {
        if (e.error !== 'no-speech') {
          console.warn('WebSpeech error:', e.error);
        }
        if (stateRef.current === 'listening') {
          // If no speech, cycle quietly
          resumeListening();
        }
      };

      recognition.onend = () => {
        // If still listening and no final arrived
        if (stateRef.current === 'listening' && modeRef.current === 'webspeech') {
          resumeListening();
        }
      };

      webSpeechRecognitionRef.current = recognition;
      recognition.start();
    } catch (err) {
      console.error('Failed to start Web Speech recognition:', err);
    }
  }, [processCommandOrText, resumeListening]);

  function stopWebSpeech() {
    if (webSpeechRecognitionRef.current) {
      try {
        webSpeechRecognitionRef.current.abort();
      } catch (e) {}
      webSpeechRecognitionRef.current = null;
    }
  }

  function disconnectWS() {
    if (wsRef.current) {
      try {
        wsRef.current.send(JSON.stringify({ type: 'session.end' }));
      } catch (e) {}
      try {
        wsRef.current.close();
      } catch (e) {}
      wsRef.current = null;
    }
  }

  // Connect WebSocket to backend proxy
  const connectWebSocket = useCallback(() => {
    return new Promise((resolve) => {
      const isHttps = window.location.protocol === 'https:';
      const wsProtocol = isHttps ? 'wss:' : 'ws:';
      const wsUrl = `${wsProtocol}//${window.location.host}/ws/speech`;

      const ws = new WebSocket(wsUrl);
      wsRef.current = ws;

      ws.onopen = () => {
        ws.send(
          JSON.stringify({
            type: 'session.config',
            language: langRef.current,
          })
        );
      };

      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);

          switch (data.type) {
            case 'session.ready':
              modeRef.current = data.mode || 'wispr';
              const isConfigured = Boolean(data.wispr_configured);
              setWisprConfigured(isConfigured);
              setKeyStatus(data.key_status || (isConfigured ? 'configured' : 'Key not set'));
              resolve({ mode: modeRef.current, wisprConfigured: isConfigured });
              break;

            case 'transcription.partial':
              setPartialTranscript(data.text || '');
              break;

            case 'transcription.final': {
              const text = data.text || '';
              if (text) {
                setFinalTranscript(text);
                setPartialTranscript('');
                processCommandOrText(text, data.language || langRef.current);
              }
              break;
            }

            case 'speech.end':
              if (stateRef.current === 'listening') {
                setState('thinking');
                recorderStop();
              }
              break;

            case 'assistant.response':
              setAssistantText(data.text || '');
              lastResponseRef.current = data.text || '';
              speakAndResume(data.text || '', data.language || langRef.current);
              break;

            case 'language.changed':
              setCurrentLanguage(data.language);
              langRef.current = data.language;
              break;

            case 'error':
              console.warn('Backend speech error:', data.message);
              // Fallback to Web Speech if Wispr errored
              if (modeRef.current === 'wispr') {
                console.info('Switching to Web Speech API fallback.');
                modeRef.current = 'webspeech';
                startWebSpeech();
              } else {
                setError(data.message || 'Speech error');
              }
              break;
          }
        } catch (err) {
          console.error('Error parsing WS message:', err);
        }
      };

      ws.onerror = (e) => {
        console.warn('WebSocket connection error, activating Web Speech fallback:', e);
        modeRef.current = 'webspeech';
        resolve('webspeech');
      };

      ws.onclose = () => {
        if (stateRef.current === 'listening' && modeRef.current === 'wispr') {
          console.info('WS closed, falling back to Web Speech');
          modeRef.current = 'webspeech';
          startWebSpeech();
        }
      };
    });
  }, [processCommandOrText, speakAndResume, recorderStop, startWebSpeech]);

  // Main start handler triggered by user tapping the orb
  const start = useCallback(async () => {
    setError(null);
    setPartialTranscript('');
    setFinalTranscript('');
    setAssistantText('');

    try {
      const sessionInfo = await connectWebSocket();
      const mode = typeof sessionInfo === 'object' ? sessionInfo.mode : sessionInfo;
      const isConfigured = typeof sessionInfo === 'object' ? sessionInfo.wisprConfigured : false;

      // If Wispr API key is not configured, announce "Key not set" gracefully on first activation
      if (!isConfigured && !announcedKeyNotSetRef.current) {
        announcedKeyNotSetRef.current = true;
        const announcement =
          langRef.current === 'ta'
            ? 'விஸ்பர் சாவி அமைக்கப்படவில்லை. இணைய பேச்சு முறை இயங்குகிறது.'
            : 'Wispr API key not set. Using Web Speech API fallback.';
        setAssistantText(`[Notice] ${announcement}`);
        speakAndResume(announcement, langRef.current);
        return;
      }

      setState('listening');

      if (mode === 'webspeech') {
        startWebSpeech();
      } else {
        await recorderStart();
      }
    } catch (err) {
      console.error('Failed to start voice loop:', err);
      // Fallback
      modeRef.current = 'webspeech';
      setState('listening');
      startWebSpeech();
    }
  }, [connectWebSocket, recorderStart, startWebSpeech, speakAndResume]);

  const stop = useCallback(() => {
    if (resumeTimerRef.current) clearTimeout(resumeTimerRef.current);
    cancelSpeech();
    recorderStop();
    stopWebSpeech();
    disconnectWS();
    setState('idle');
    setPartialTranscript('');
  }, [cancelSpeech, recorderStop]);

  const changeLanguage = useCallback((lang) => {
    setCurrentLanguage(lang);
    langRef.current = lang;

    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(
        JSON.stringify({
          type: 'language.change',
          language: lang,
        })
      );
    }
  }, []);

  useEffect(() => {
    return () => {
      if (resumeTimerRef.current) clearTimeout(resumeTimerRef.current);
      stop();
    };
  }, [stop]);

  return {
    state,
    partialTranscript,
    finalTranscript,
    assistantText,
    currentLanguage,
    error,
    wisprConfigured,
    keyStatus,
    start,
    stop,
    changeLanguage,
  };
}
