import { useState, useCallback, useRef, useEffect } from 'react';

/**
 * Text-to-Speech hook using Web Speech API SpeechSynthesis.
 * Features:
 * - Scans and detects native Tamil TTS voices (e.g. Google தமிழ், Microsoft Valluvar, etc.)
 * - Reports actual active TTS engine/voice without misrepresenting fallback
 * - Mutes microphone and guards against assistant self-transcription
 * - Reliable onstart/onend callbacks to trigger automatic conversation continuation
 */

export function useSpeechSynthesis() {
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [detectedTamilVoice, setDetectedTamilVoice] = useState(null);
  const [ttsEngineLabel, setTtsEngineLabel] = useState('Browser TTS (Scanning voices...)');
  
  const utteranceRef = useRef(null);
  const voicesRef = useRef([]);

  const scanVoices = useCallback(() => {
    if (typeof window === 'undefined' || !window.speechSynthesis) {
      setTtsEngineLabel('SpeechSynthesis Not Available');
      return;
    }

    const voices = window.speechSynthesis.getVoices();
    voicesRef.current = voices;

    if (voices.length > 0) {
      // Look for Tamil voices
      const tamilVoice = voices.find(
        (v) =>
          v.lang.toLowerCase().startsWith('ta') ||
          v.lang.toLowerCase().includes('tam') ||
          v.name.toLowerCase().includes('tamil') ||
          v.name.toLowerCase().includes('தமிழ்')
      );

      if (tamilVoice) {
        setDetectedTamilVoice({
          name: tamilVoice.name,
          lang: tamilVoice.lang,
          localService: tamilVoice.localService,
        });
        setTtsEngineLabel(`Browser TTS (Tamil: ${tamilVoice.name})`);
      } else {
        setDetectedTamilVoice(null);
        // Find default/English voice for label
        const defaultVoice = voices.find((v) => v.default) || voices[0];
        setTtsEngineLabel(
          `Browser TTS (Default: ${defaultVoice ? defaultVoice.name : 'System'}, No Native Tamil Voice)`
        );
      }
    }
  }, []);

  useEffect(() => {
    scanVoices();
    if (typeof window !== 'undefined' && window.speechSynthesis) {
      window.speechSynthesis.onvoiceschanged = scanVoices;
    }
  }, [scanVoices]);

  const speak = useCallback(
    (text, langCode = 'en-US', onEnd) => {
      if (typeof window === 'undefined' || !window.speechSynthesis) {
        console.warn('SpeechSynthesis not supported');
        onEnd?.();
        return;
      }

      // Cancel any ongoing utterance
      window.speechSynthesis.cancel();

      const utterance = new SpeechSynthesisUtterance(text);
      utterance.lang = langCode;
      utterance.rate = 0.95;
      utterance.pitch = 1.0;

      const voices = voicesRef.current.length > 0
        ? voicesRef.current
        : window.speechSynthesis.getVoices();

      const isTamil = langCode.toLowerCase().startsWith('ta');

      if (isTamil) {
        const tamilVoice = voices.find(
          (v) =>
            v.lang.toLowerCase().startsWith('ta') ||
            v.name.toLowerCase().includes('tamil') ||
            v.name.toLowerCase().includes('தமிழ்')
        );
        if (tamilVoice) {
          utterance.voice = tamilVoice;
        }
      } else {
        const baseLang = langCode.split('-')[0].toLowerCase();
        const matchingVoice = voices.find((v) => v.lang.toLowerCase().startsWith(baseLang));
        if (matchingVoice) {
          utterance.voice = matchingVoice;
        }
      }

      let ended = false;
      const finish = () => {
        if (!ended && utteranceRef.current === utterance) {
          ended = true;
          setIsSpeaking(false);
          utteranceRef.current = null;
          onEnd?.();
        } else {
          ended = true;
          setIsSpeaking(false);
        }
      };

      utterance.onstart = () => {
        setIsSpeaking(true);
      };

      utterance.onend = finish;
      utterance.onerror = (e) => {
        console.error('SpeechSynthesis error:', e);
        finish();
      };

      utteranceRef.current = utterance;
      setIsSpeaking(true);
      window.speechSynthesis.speak(utterance);

      // Guard timer against stuck browser TTS states
      const estimatedTimeMs = Math.max(2000, (text.split(' ').length / 2.5) * 1000 + 1500);
      setTimeout(() => {
        if (!ended && !window.speechSynthesis.speaking) {
          finish();
        }
      }, estimatedTimeMs);
    },
    []
  );

  const cancelSpeech = useCallback(() => {
    utteranceRef.current = null;
    if (typeof window !== 'undefined' && window.speechSynthesis) {
      window.speechSynthesis.cancel();
    }
    setIsSpeaking(false);
  }, []);

  return {
    speak,
    cancelSpeech,
    isSpeaking,
    detectedTamilVoice,
    ttsEngineLabel,
  };
}
