import { useState, useCallback, useRef, useEffect } from 'react';

/**
 * Text-to-Speech hook using Web Speech API SpeechSynthesis.
 * Adapted from Rasa Voice Interface's voice output approach:
 * - SpeechSynthesisUtterance with Tamil and English voice selection
 * - Reliable onstart/onend event handling
 * - State tracking for echo cancellation (mic must stay disabled during speech)
 */

export function useSpeechSynthesis() {
  const [isSpeaking, setIsSpeaking] = useState(false);
  const utteranceRef = useRef(null);
  const voicesRef = useRef([]);

  useEffect(() => {
    const updateVoices = () => {
      if (typeof window !== 'undefined' && window.speechSynthesis) {
        voicesRef.current = window.speechSynthesis.getVoices();
      }
    };

    updateVoices();
    if (typeof window !== 'undefined' && window.speechSynthesis) {
      window.speechSynthesis.onvoiceschanged = updateVoices;
    }
  }, []);

  const speak = useCallback((text, langCode = 'en-US', onEnd) => {
    if (typeof window === 'undefined' || !window.speechSynthesis) {
      console.warn('SpeechSynthesis not supported');
      onEnd?.();
      return;
    }

    // Cancel any current speech
    window.speechSynthesis.cancel();

    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = langCode;
    utterance.rate = 0.95;
    utterance.pitch = 1.0;

    // Pick best matching voice
    const voices = voicesRef.current.length > 0 
      ? voicesRef.current 
      : window.speechSynthesis.getVoices();

    const baseLang = langCode.split('-')[0].toLowerCase();
    const matchingVoice = voices.find((v) => v.lang.toLowerCase().startsWith(baseLang));
    if (matchingVoice) {
      utterance.voice = matchingVoice;
    }

    let ended = false;
    const finish = () => {
      if (!ended) {
        ended = true;
        setIsSpeaking(false);
        utteranceRef.current = null;
        onEnd?.();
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

    // Fallback timer in case onend never fires (known Chrome bug with long text)
    const estimatedTimeMs = Math.max(2000, (text.split(' ').length / 2.5) * 1000 + 1500);
    setTimeout(() => {
      if (!ended && window.speechSynthesis.speaking) {
        // Still speaking, let it be, but guard against stuck state
      } else if (!ended && !window.speechSynthesis.speaking) {
        finish();
      }
    }, estimatedTimeMs);
  }, []);

  const cancelSpeech = useCallback(() => {
    if (typeof window !== 'undefined' && window.speechSynthesis) {
      window.speechSynthesis.cancel();
    }
    setIsSpeaking(false);
    utteranceRef.current = null;
  }, []);

  return {
    speak,
    cancelSpeech,
    isSpeaking,
  };
}
