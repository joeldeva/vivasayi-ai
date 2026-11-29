import React, { useState, useCallback } from 'react';
import VoiceOrb from './components/VoiceOrb';
import Transcript from './components/Transcript';
import StatusIndicator from './components/StatusIndicator';
import LanguageBadge from './components/LanguageBadge';
import AgriculturalCard from './components/AgriculturalCard';
import { useVoiceLoop } from './hooks/useVoiceLoop';

const LANGUAGES = [
  { code: 'auto', label: 'Auto (Tamil + English / Tanglish)' },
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
    <div className="min-h-screen bg-gradient-to-b from-agri-green-800 via-agri-green-700 to-agri-green-900 flex flex-col items-center justify-between px-4 py-6 select-none">
      {/* Header */}
      <header className="text-center w-full max-w-sm">
        <h1 className="text-2xl font-bold text-agri-cream-100 tracking-wide">
          🌾 Vivasayi AI
        </h1>
        <p className="text-xs text-agri-green-200 mt-0.5">
          Voice Agricultural Assistant
        </p>

        {isActivated && (
          <div className="flex flex-col items-center gap-1.5 mt-2">
            <LanguageBadge
              languages={LANGUAGES}
              currentLanguage={currentLanguage}
              onChangeLanguage={changeLanguage}
            />

            {/* Provider Badges - Honest & Accurate */}
            <div className="flex flex-col items-center gap-1 mt-1 w-full">
              {/* STT Provider Badge */}
              <div className="inline-flex items-center gap-1.5 text-[10px] font-medium px-2.5 py-0.5 rounded-full border bg-agri-green-950/60 text-agri-green-200 border-agri-green-600/40 max-w-full truncate">
                <span
                  className={`w-1.5 h-1.5 rounded-full shrink-0 ${
                    activeStt === 'faster-whisper'
                      ? 'bg-emerald-400'
                      : activeStt === 'wispr'
                      ? 'bg-blue-400'
                      : 'bg-amber-400'
                  }`}
                />
                <span className="truncate">
                  STT: {sttLabel}
                  {isLocalDiscovered ? ' • Cached' : ''}
                </span>
              </div>

              {/* TTS Voice Badge */}
              <div className="inline-flex items-center gap-1.5 text-[9px] font-medium px-2 py-0.5 rounded-full border bg-agri-green-950/40 text-agri-cream-200/90 border-agri-green-700/30 max-w-full truncate">
                <span className={`w-1 h-1 rounded-full shrink-0 ${detectedTamilVoice ? 'bg-emerald-400' : 'bg-yellow-400'}`} />
                <span className="truncate">
                  TTS: {detectedTamilVoice ? `Tamil (${detectedTamilVoice.name})` : ttsEngineLabel}
                </span>
              </div>

              {/* NLU & Backend Tool Engine Badge */}
              {providerInfo?.nlu && (
                <div className="inline-flex items-center gap-1.5 text-[9px] font-medium px-2 py-0.5 rounded-full border bg-agri-green-950/40 text-emerald-300 border-agri-green-700/30 max-w-full truncate">
                  <span className="w-1 h-1 rounded-full bg-emerald-400 shrink-0" />
                  <span className="truncate">NLU: {providerInfo.nlu}</span>
                </div>
              )}

              {/* Optional Wispr Key status if not configured */}
              {!wisprConfigured && (
                <div className="text-[9px] text-amber-300/80">
                  Wispr Flow: Key not set (retaining Faster-Whisper / Web Speech)
                </div>
              )}
            </div>
          </div>
        )}
      </header>

      {/* Center: Orb + Status */}
      <main className="flex-1 flex flex-col items-center justify-center w-full max-w-sm gap-5 my-2">
        <VoiceOrb state={isActivated ? state : 'idle'} onClick={handleOrbClick} />
        <StatusIndicator state={isActivated ? state : 'idle'} isActivated={isActivated} />

        {!isActivated && (
          <p className="text-agri-cream-200 text-center text-xs animate-pulse-slow">
            Tap the orb to begin speaking
          </p>
        )}
      </main>

      {/* Bottom: Agricultural Cards & Transcript */}
      <footer className="w-full max-w-sm space-y-2.5 min-h-[110px]">
        {/* Pending Financial Confirmation Voice Banner */}
        {isActivated && pendingConfirmation && (
          <div className="bg-amber-500/20 border border-amber-400/60 rounded-xl p-2.5 text-center text-xs text-amber-200 animate-pulse font-medium shadow-lg">
            🗣️ வாய்மொழி உறுதிப்படுத்தல்: <span className="font-bold underline">"ஆம் / சரி"</span> அல்லது <span className="font-bold underline">"வேண்டாம்"</span> என்று சொல்லுங்கள்
          </div>
        )}

        {/* Structured UI Response Card */}
        {isActivated && currentCard && (
          <AgriculturalCard card={currentCard} pendingConfirmation={pendingConfirmation} />
        )}

        {/* Spoken Transcript */}
        {isActivated && (
          <Transcript
            partial={partialTranscript}
            final_text={finalTranscript}
            assistantText={assistantText}
            state={state}
          />
        )}

        {error && (
          <div className="bg-red-900/50 text-red-200 text-xs rounded-lg p-2.5 text-center">
            {error}
          </div>
        )}

        {/* Demo banner */}
        <div className="text-center">
          <span className="text-[10px] text-agri-green-400/60 uppercase tracking-widest">
            Hands-Free Continuous Voice Loop
          </span>
        </div>
      </footer>
    </div>
  );
}
