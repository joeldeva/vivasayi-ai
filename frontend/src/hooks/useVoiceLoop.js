import { useState, useCallback, useRef, useEffect } from 'react';
import { useAudioRecorder } from './useAudioRecorder';
import { useSpeechSynthesis } from './useSpeechSynthesis';

/**
 * Voice loop state machine:
 * IDLE -> LISTENING -> THINKING -> SPEAKING -> LISTENING (continuous hands-free loop)
 *
 * Implements:
 * - Hands-free continuous loop after initial activation
 * - Faster-Whisper local speech recognition with discovered model reuse
 * - Optional Wispr Flow WebSocket streaming
 * - Configurable Web Speech API fallback
 * - Accurate provider reporting (never misrepresents fallback)
 * - Native Tamil TTS voice detection
 * - Anti-self-hearing: Mic muted during TTS + echo cancellation + cooldown
 * - Spoken commands: stop, repeat, continue, change language (Tamil, English, Tanglish)
 */

// Spoken command patterns in English and Tamil
const COMMAND_PATTERNS = {
  stop: /(?:\b(?:stop|halt|quit|exit|stop speaking)\b|நிறுத்து|நில்|முடியும்|रुको|रुकिए|बंद करो)/i,
  repeat: /(?:\b(?:repeat|again|say again|once more)\b|மீண்டும் சொல்லு|மீண்டும்|மறுபடியும்|दोहराओ|फिर से बोलो)/i,
  continue: /(?:\b(?:continue|proceed|keep going)\b|தொடர்|தொடருங்கள்|பேசு|जारी रखो|आगे बोलो)/i,
  changeLang: /(?:\b(?:change language|switch language|speak in tamil|speak in english|speak in hindi)\b|மொழி மாற்று|தமிழில் பேசு|ஆங்கிலத்தில் பேசு|मुझे हिंदी में बोलो|हिंदी में बोलो|भाषा बदलो)/i,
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
  if (/\btamil\b|தமிழ்|தமிழில்/i.test(lower)) return 'ta';
  if (/\bhindi\b|हिंदी|हिन्दी/i.test(lower)) return 'hi';
  if (/\benglish\b|ஆங்கிலம்|ஆங்கிலத்தில்/i.test(lower)) return 'en';
  return 'auto';
}

function getSpeechSynthesisLang(lang) {
  switch (lang) {
    case 'ta':
      return 'ta-IN';
    case 'en':
      return 'en-US';
    case 'hi':
      return 'hi-IN';
    default:
      return 'en-US';
  }
}

const FARMER_SESSION_KEY = 'vivasayi_farmer_session_v1';

function getOrCreateFarmerSessionId() {
  let stored = null;
  try {
    stored = window.localStorage.getItem(FARMER_SESSION_KEY);
  } catch (_) {
    // Storage can be disabled by browser privacy settings; keep an in-memory ID.
  }
  if (/^[A-Za-z0-9_-]{16,64}$/.test(stored || '')) return stored;
  const cryptoApi = window.crypto;
  if (!cryptoApi?.getRandomValues) throw new Error('Secure browser session generation is unavailable.');
  const id = cryptoApi.randomUUID
    ? cryptoApi.randomUUID()
    : Array.from(cryptoApi.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, '0')).join('');
  try {
    window.localStorage.setItem(FARMER_SESSION_KEY, id);
  } catch (_) {
    // The ref retains the ID for the current page when persistence is blocked.
  }
  return id;
}

export function useVoiceLoop() {
  const [state, setState] = useState('idle'); // idle | paused | listening | thinking | speaking | error
  const [partialTranscript, setPartialTranscript] = useState('');
  const [finalTranscript, setFinalTranscript] = useState('');
  const [assistantText, setAssistantText] = useState('');
  const [currentLanguage, setCurrentLanguage] = useState('auto'); // 'auto' | 'ta' | 'en' | 'hi'
  const [error, setError] = useState(null);

  // Provider tracking & reporting
  const [activeStt, setActiveStt] = useState('faster-whisper');
  const [sttLabel, setSttLabel] = useState('Faster-Whisper (Local CPU)');
  const [whisperModel, setWhisperModel] = useState(null);
  const [isLocalDiscovered, setIsLocalDiscovered] = useState(false);
  const [wisprConfigured, setWisprConfigured] = useState(false);
  const [keyStatus, setKeyStatus] = useState('Key not set');
  const [currentCard, setCurrentCard] = useState(null);
  const [pendingConfirmation, setPendingConfirmation] = useState(false);
  const [providerInfo, setProviderInfo] = useState(null);
  const [activeView, setActiveView] = useState('overview');
  const [viewFilters, setViewFilters] = useState({
    date_range: '30d',
    days: 30,
    crop: null,
    district: null,
    category: null,
    payment_status: null,
  });
  const [dashboardSnapshot, setDashboardSnapshot] = useState(null);
  const [loadingSnapshot, setLoadingSnapshot] = useState(true);
  const [dataGovKeyStatus, setDataGovKeyStatus] = useState('Key not set');
  const [geminiConfigured, setGeminiConfigured] = useState(false);
  const [geminiKeyStatus, setGeminiKeyStatus] = useState('Key not set');
  const [geminiModel, setGeminiModel] = useState('gemini-3-flash-preview');

  const wsRef = useRef(null);
  const sessionIdRef = useRef(getOrCreateFarmerSessionId());
  const stateRef = useRef(state);
  const langRef = useRef(currentLanguage);
  const filtersRef = useRef(viewFilters);
  const lastResponseRef = useRef('');
  const modeRef = useRef('faster-whisper'); // 'faster-whisper' | 'gemini' | 'wispr' | 'webspeech'
  const webSpeechRecognitionRef = useRef(null);
  const resumeTimerRef = useRef(null);
  const announcedKeyNotSetRef = useRef(false);

  useEffect(() => {
    stateRef.current = state;
  }, [state]);

  useEffect(() => {
    langRef.current = currentLanguage;
  }, [currentLanguage]);

  useEffect(() => {
    filtersRef.current = viewFilters;
  }, [viewFilters]);

  const refreshDashboardSnapshot = useCallback(async (overrideFilters = null) => {
    const f = overrideFilters || filtersRef.current;
    const params = new URLSearchParams();
    if (f?.date_range) params.set('date_range', f.date_range);
    if (f?.days != null) params.set('days', String(f.days));
    if (f?.crop) params.set('crop', f.crop);
    if (f?.district) params.set('district', f.district);
    if (f?.category) params.set('category', f.category);
    if (f?.payment_status) params.set('payment_status', f.payment_status);

    try {
      const resp = await fetch(`/api/dashboard?${params.toString()}`, {
        headers: { 'X-Vivasayi-Session': sessionIdRef.current },
      });
      if (resp.ok) {
        const payload = await resp.json();
        setDashboardSnapshot(payload);
      }
    } catch (err) {
      console.warn('Could not refresh dashboard snapshot:', err);
    } finally {
      setLoadingSnapshot(false);
    }
  }, []);

  useEffect(() => {
    refreshDashboardSnapshot();
    fetch('/api/health')
      .then((r) => (r.ok ? r.json() : null))
      .then((h) => {
        if (!h) return;
        if (h.active_stt) setActiveStt(h.active_stt);
        if (h.active_stt_label) setSttLabel(h.active_stt_label);
        setWisprConfigured(Boolean(h.wispr_configured));
        if (h.key_status) setKeyStatus(h.key_status);
        setGeminiConfigured(Boolean(h.gemini_configured));
        if (h.gemini_key_status) setGeminiKeyStatus(h.gemini_key_status);
        if (h.gemini_model) setGeminiModel(h.gemini_model);
        if (h.data_gov_key_status) setDataGovKeyStatus(h.data_gov_key_status);
        if (h.whisper_details?.is_local_discovered) setIsLocalDiscovered(true);
        if (h.active_llm_model) {
          setProviderInfo((prev) => ({ ...(prev || {}), nlu: h.active_llm_model }));
        }
      })
      .catch(() => {});
  }, [refreshDashboardSnapshot]);

  const {
    speak,
    cancelSpeech,
    detectedTamilVoice,
    ttsEngineLabel,
  } = useSpeechSynthesis();

  // Forward audio chunks to backend WebSocket (faster-whisper, gemini, or wispr)
  const handleAudioChunk = useCallback((base64Audio, position) => {
    if (
      wsRef.current?.readyState === WebSocket.OPEN &&
      stateRef.current === 'listening' &&
      (modeRef.current === 'wispr' || modeRef.current === 'faster-whisper' || modeRef.current === 'gemini')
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

  // End of speech detected by local energy VAD
  const handleSilenceDetected = useCallback((totalPackets) => {
    if (stateRef.current !== 'listening') return;

    if (
      wsRef.current?.readyState === WebSocket.OPEN &&
      (modeRef.current === 'wispr' || modeRef.current === 'faster-whisper' || modeRef.current === 'gemini')
    ) {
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
  const resumeListening = useCallback((delayMs = 350) => {
    if (resumeTimerRef.current) clearTimeout(resumeTimerRef.current);

    setPartialTranscript('');
    setState('paused');
    stateRef.current = 'paused';

    // Cooldown delay prevents mic from transcribing assistant's own voice
    resumeTimerRef.current = setTimeout(async () => {
      if (stateRef.current === 'paused') {
        if (modeRef.current === 'webspeech') {
          setState('listening');
          stateRef.current = 'listening';
          startWebSpeech();
        } else {
          try {
            await recorderStart();
            setState('listening');
            stateRef.current = 'listening';
          } catch (err) {
            console.error('Failed to restart mic recording:', err);
            const msg =
              err?.code === 'MIC_PERMISSION_DENIED'
                ? 'Microphone permission denied. Please allow browser mic access.'
                : 'Microphone access interrupted. Tap orb to retry.';
            setError(msg);
            setState('error');
          }
        }
      }
    }, delayMs);
  }, [recorderStart]);

  // Voice output playback and automatic cycle back to listening
  const speakAndResume = useCallback(
    (text, lang) => {
      setState('speaking');

      // State-gating: Stop mic immediately during speaking to avoid self-transcription
      recorderStop();
      stopWebSpeech();

      // Strip internal [Notice] tag for clean TTS playback
      const cleanVoiceText = text.replace(/^\[Notice\]\s*/i, '');

      const ttsLang = getSpeechSynthesisLang(lang || langRef.current);

      speak(cleanVoiceText, ttsLang, () => {
        // Only resume if still in speaking state (do not restart after explicit 'stop')
        if (stateRef.current === 'speaking') {
          resumeListening();
        }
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
            : langRef.current === 'hi'
              ? 'सहायक रोक दिया गया है। दोबारा शुरू करने के लिए आवाज़ वाला बटन दबाएँ।'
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
            : langRef.current === 'hi'
              ? 'अभी दोहराने के लिए कुछ नहीं है।'
              : 'There is nothing to repeat yet.');
        speakAndResume(textToRepeat, langRef.current);
        return;
      }

      if (cmd === 'continue') {
        const prompt =
          langRef.current === 'ta'
            ? 'நான் தயாராக உள்ளேன். உங்கள் விவசாயக் கேள்வியைக் கேளுங்கள்.'
            : langRef.current === 'hi'
              ? 'मैं सुन रहा हूँ। आज आपकी फसल या खेत में कैसे मदद करूँ?'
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
            : newLang === 'hi'
              ? 'भाषा हिन्दी में बदल गई है। मैं आपकी कैसे मदद करूँ?'
              : 'Language switched to English. How can I assist you?';

        setAssistantText(notify);
        lastResponseRef.current = notify;
        speakAndResume(notify, newLang);
        return;
      }

      // Forward recognized utterance to backend modular tool-calling pipeline
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(
          JSON.stringify({
            type: 'process_command',
            text: recognized,
            language: language || langRef.current,
          })
        );
      } else {
        // Honest offline warning (never fabricate agricultural or financial tool data or loop infinitely)
        const offlineMsg =
          (language || langRef.current) === 'ta'
            ? 'பின்புல சேவையகத்துடன் இணைப்பு துண்டிக்கப்பட்டுள்ளது. இணையம் அல்லது சேவையகத்தைச் சரிபார்க்கவும்.'
            : (language || langRef.current) === 'hi'
              ? 'बैकएंड आवाज़ सेवा ऑफ़लाइन है। खेत के टूल अभी नहीं चल सकते।'
              : 'Backend speech server is offline. Unable to run farm tools or fabricate responses.';
        setError(offlineMsg);
        setAssistantText(offlineMsg);
        setState('speaking');
        speak(offlineMsg, getSpeechSynthesisLang(language || langRef.current), () => {
          setState('error');
        });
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
        if (e.error === 'not-allowed' || e.error === 'service-not-allowed') {
          setError('Microphone permission denied for browser speech recognition.');
          setState('error');
          return;
        }
        if (e.error !== 'no-speech') {
          console.warn('WebSpeech error:', e.error);
        }
        if (stateRef.current === 'listening') {
          resumeListening(1200);
        }
      };

      recognition.onend = () => {
        if (stateRef.current === 'listening' && modeRef.current === 'webspeech') {
          resumeListening(800);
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
      } catch (e) { }
      webSpeechRecognitionRef.current = null;
    }
  }

  function disconnectWS() {
    if (wsRef.current) {
      try {
        wsRef.current.send(JSON.stringify({ type: 'session.end' }));
      } catch (e) { }
      try {
        wsRef.current.close();
      } catch (e) { }
      wsRef.current = null;
    }
  }

  // Connect WebSocket to backend speech endpoint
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
            session_id: sessionIdRef.current,
          })
        );
      };

      ws.onmessage = (event) => {
        try {
          const data = jsonParse(event.data);
          if (!data) return;

          switch (data.type) {
            case 'session.ready': {
              if (data.session_id && data.session_id !== sessionIdRef.current) {
                sessionIdRef.current = data.session_id;
                try {
                  window.localStorage.setItem(FARMER_SESSION_KEY, data.session_id);
                } catch (_) {
                  // Continue with the in-memory session if storage is blocked.
                }
              }
              const activeMode = data.mode || data.active_stt || 'faster-whisper';
              modeRef.current = activeMode;
              setActiveStt(activeMode);
              setSttLabel(data.stt_label || activeMode);
              setWisprConfigured(Boolean(data.wispr_configured));
              setKeyStatus(data.key_status || 'Key not set');
              if (data.gemini_configured !== undefined) setGeminiConfigured(Boolean(data.gemini_configured));
              if (data.gemini_key_status) setGeminiKeyStatus(data.gemini_key_status);
              if (data.gemini_model) setGeminiModel(data.gemini_model);
              if (data.whisper_model) setWhisperModel(data.whisper_model);
              if (data.is_local !== undefined) setIsLocalDiscovered(data.is_local);

              resolve(data);
              break;
            }

            case 'transcription.partial':
              setPartialTranscript(data.text || '');
              break;

            case 'transcription.final': {
              const text = data.text || '';
              if (text) {
                setFinalTranscript(text);
                setPartialTranscript('');
                processCommandOrText(text, data.language || langRef.current);
              } else {
                // Empty transcript (silence/noise only), seamlessly continue listening
                resumeListening();
              }
              break;
            }

            case 'speech.end':
              if (stateRef.current === 'listening') {
                setState('thinking');
                recorderStop();
              }
              break;

            case 'assistant.response': {
              setAssistantText(data.text || '');
              lastResponseRef.current = data.text || '';
              if (data.ui_card) {
                setCurrentCard(data.ui_card);
              }
              if (data.ui_view) {
                setActiveView(data.ui_view);
              }
              const nextFilters = data.view_filters || filtersRef.current;
              if (data.view_filters) {
                setViewFilters(data.view_filters);
                filtersRef.current = data.view_filters;
              }
              setPendingConfirmation(Boolean(data.pending_confirmation));
              if (data.provider_info) {
                setProviderInfo(data.provider_info);
              }
              refreshDashboardSnapshot(nextFilters);
              speakAndResume(data.text || '', data.language || langRef.current);
              break;
            }

            case 'language.changed':
              setCurrentLanguage(data.language);
              langRef.current = data.language;
              break;

            case 'error':
              console.warn('Backend speech engine notice:', data.message);
              // Gracefully fall back to Web Speech if local engine or Wispr encounters an error
              if (modeRef.current !== 'webspeech') {
                console.info('Switching to Web Speech API fallback.');
                modeRef.current = 'webspeech';
                setActiveStt('webspeech');
                setSttLabel('Web Speech API (Fallback)');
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
        setActiveStt('webspeech');
        setSttLabel('Web Speech API (Offline Fallback)');
        resolve({ mode: 'webspeech', active_stt: 'webspeech', stt_label: 'Web Speech API (Fallback)' });
      };

      ws.onclose = () => {
        if (stateRef.current === 'listening' && modeRef.current !== 'webspeech') {
          console.info('WS closed, falling back to Web Speech');
          modeRef.current = 'webspeech';
          setActiveStt('webspeech');
          setSttLabel('Web Speech API (Fallback)');
          startWebSpeech();
        }
      };
    });
  }, [processCommandOrText, speakAndResume, recorderStop, startWebSpeech, resumeListening]);

  function jsonParse(str) {
    try {
      return JSON.parse(str);
    } catch {
      return null;
    }
  }

  // Main start handler triggered by user tapping the orb
  const start = useCallback(async () => {
    setError(null);
    setPartialTranscript('');
    setFinalTranscript('');
    setAssistantText('');

    try {
      const sessionData = await connectWebSocket();
      const mode = sessionData?.mode || modeRef.current;
      const isWisprConfigured = Boolean(sessionData?.wispr_configured);

      // If Wispr Flow was specifically requested but key not set, announce once
      if (sessionData?.active_stt === 'webspeech' && !isWisprConfigured && !announcedKeyNotSetRef.current) {
        announcedKeyNotSetRef.current = true;
        const announcement =
          langRef.current === 'ta'
            ? 'விஸ்பர் சாவி அமைக்கப்படவில்லை. இணைய பேச்சு முறை இயங்குகிறது.'
            : 'Wispr API key not set. Web Speech fallback active.';
        setAssistantText(`[Notice] ${announcement}`);
        speakAndResume(announcement, langRef.current);
        return;
      }

      setState('paused');
      stateRef.current = 'paused';

      if (mode === 'webspeech') {
        setState('listening');
        stateRef.current = 'listening';
        startWebSpeech();
      } else {
        await recorderStart();
        setState('listening');
        stateRef.current = 'listening';
      }
    } catch (err) {
      console.error('Failed to start voice loop:', err);
      const isPermDenied =
        err?.code === 'MIC_PERMISSION_DENIED' ||
        err?.name === 'NotAllowedError' ||
        err?.name === 'PermissionDeniedError';
      const isMicMissing =
        err?.code === 'MIC_NOT_FOUND' ||
        err?.code === 'MIC_UNAVAILABLE' ||
        err?.name === 'NotFoundError';

      if (isPermDenied) {
        const msg =
          langRef.current === 'ta'
            ? 'மைக்ரோஃபோன் அனுமதி மறுக்கப்பட்டது. உலாவி அமைப்பில் மைக்ரோஃபோனை அனுமதித்து மீண்டும் தொடவும்.'
            : 'Microphone permission denied. Please allow microphone access in your browser and tap the orb.';
        setError(msg);
        setState('error');
        return;
      }

      if (isMicMissing) {
        const msg =
          langRef.current === 'ta'
            ? 'மைக்ரோஃபோன் கருவி கிடைக்கவில்லை அல்லது உலாவி ஆதரிக்கவில்லை (localhost / HTTPS தேவை).'
            : 'No microphone detected or browser audio capture unavailable (requires localhost or HTTPS).';
        setError(msg);
        setState('error');
        return;
      }

      modeRef.current = 'webspeech';
      setActiveStt('webspeech');
      setSttLabel('Web Speech API (Fallback)');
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

  const selectView = useCallback((view) => {
    setActiveView(view);
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'view.sync', view }));
    }
  }, []);

  const updateFilters = useCallback(
    (patch) => {
      const next = { ...filtersRef.current, ...patch };
      setViewFilters(next);
      filtersRef.current = next;
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(JSON.stringify({ type: 'view.sync', filters: next }));
      }
      refreshDashboardSnapshot(next);
    },
    [refreshDashboardSnapshot]
  );

  const clearFilters = useCallback(() => {
    const clean = {
      date_range: '30d',
      days: 30,
      crop: null,
      district: null,
      category: null,
      payment_status: null,
    };
    setViewFilters(clean);
    filtersRef.current = clean;
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'view.sync', filters: clean }));
    }
    refreshDashboardSnapshot(clean);
  }, [refreshDashboardSnapshot]);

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
    activeStt,
    sttLabel,
    whisperModel,
    isLocalDiscovered,
    wisprConfigured,
    keyStatus,
    ttsEngineLabel,
    detectedTamilVoice,
    currentCard,
    pendingConfirmation,
    providerInfo,
    activeView,
    viewFilters,
    dashboardSnapshot,
    loadingSnapshot,
    dataGovKeyStatus,
    geminiConfigured,
    geminiKeyStatus,
    geminiModel,
    start,
    stop,
    changeLanguage,
    selectView,
    updateFilters,
    clearFilters,
  };
}
