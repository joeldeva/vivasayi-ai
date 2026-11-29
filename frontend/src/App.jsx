import React, { useState, useCallback } from 'react';
import VoiceOrb from './components/VoiceOrb';
import Transcript from './components/Transcript';
import StatusIndicator from './components/StatusIndicator';
import LanguageBadge from './components/LanguageBadge';
import { useVoiceLoop } from './hooks/useVoiceLoop';

const LANGUAGES = [
  { code: 'auto', label: 'Auto (Tamil + English)' },
  { code: 'ta', label: 'தமிழ்' },
  { code: 'en', label: 'English' },
];

export default function App() {
  const [isActivated, setIsActivated] = useState(false);

  const {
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
  } = useVoiceLoop();

  const handleActivate = useCallback(() => {
    setIsActivated(true);
    start();
  }, [start]);

  const handleOrbClick = useCallback(() => {
    if (!isActivated) {
      handleActivate();
    } else if (state === 'idle' || state === 'error') {
      start();
    } else {
      stop();
    }
  }, [isActivated, state, start, stop, handleActivate]);

  return (
    <div className="min-h-screen bg-gradient-to-b from-agri-green-800 via-agri-green-700 to-agri-green-900 flex flex-col items-center justify-between px-4 py-8 select-none">
      {/* Header */}
      <header className="text-center w-full max-w-sm">
        <h1 className="text-2xl font-bold text-agri-cream-100 tracking-wide">
          🌾 Vivasayi AI
        </h1>
        <p className="text-sm text-agri-green-200 mt-1">
          Your Agricultural Voice Assistant
        </p>
        {isActivated && (
          <div className="flex flex-col items-center gap-1.5 mt-2">
            <LanguageBadge
              languages={LANGUAGES}
              currentLanguage={currentLanguage}
              onChangeLanguage={changeLanguage}
            />
            <div className="mt-1">
              <span
                className={`inline-flex items-center gap-1.5 text-[10px] uppercase tracking-wider font-semibold px-2.5 py-0.5 rounded-full border ${
                  wisprConfigured
                    ? 'bg-emerald-900/60 text-emerald-200 border-emerald-500/40'
                    : 'bg-amber-900/50 text-amber-200 border-amber-500/40'
                }`}
              >
                <span className={`w-1.5 h-1.5 rounded-full ${wisprConfigured ? 'bg-emerald-400' : 'bg-amber-400'}`} />
                {wisprConfigured ? 'Wispr Flow Active' : 'Key not set • Web Speech Fallback'}
              </span>
            </div>
          </div>
        )}
      </header>

      {/* Center: Orb + Status */}
      <main className="flex-1 flex flex-col items-center justify-center w-full max-w-sm gap-6">
        <VoiceOrb state={isActivated ? state : 'idle'} onClick={handleOrbClick} />
        <StatusIndicator state={isActivated ? state : 'idle'} isActivated={isActivated} />

        {!isActivated && (
          <p className="text-agri-cream-200 text-center text-sm animate-pulse-slow">
            Tap the orb to begin
          </p>
        )}
      </main>

      {/* Bottom: Transcript area */}
      <footer className="w-full max-w-sm space-y-3 min-h-[120px]">
        {isActivated && (
          <Transcript
            partial={partialTranscript}
            final_text={finalTranscript}
            assistantText={assistantText}
            state={state}
          />
        )}

        {error && (
          <div className="bg-red-900/50 text-red-200 text-xs rounded-lg p-3 text-center">
            {error}
          </div>
        )}

        {/* Demo banner */}
        <div className="text-center">
          <span className="text-[10px] text-agri-green-400/60 uppercase tracking-widest">
            Phase 1 — Voice Loop Demo
          </span>
        </div>
      </footer>
    </div>
  );
}
