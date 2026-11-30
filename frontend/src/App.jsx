import React, { useState, useCallback } from 'react';
import VoiceOrb from './components/VoiceOrb';
import Transcript from './components/Transcript';
import StatusIndicator from './components/StatusIndicator';
import LanguageBadge from './components/LanguageBadge';
import DashboardNav from './components/DashboardNav';
import DashboardViews from './components/DashboardViews';
import { useVoiceLoop } from './hooks/useVoiceLoop';

const LANGUAGES = [
  { code: 'auto', label: 'Auto (தமிழ் + English / Tanglish)' },
  { code: 'ta', label: 'தமிழ் (Tamil)' },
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
    isLocalDiscovered,
    wisprConfigured,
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

  const savedProfile = dashboardSnapshot?.memory?.profile;
  const savedLocation = savedProfile?.location_name || savedProfile?.district;
  const uiLanguage = currentLanguage === 'ta' ? 'ta' : 'en';
  const tr = (ta, en) => (uiLanguage === 'ta' ? ta : en);
  const voiceAvailable = ['faster-whisper', 'gemini', 'wispr', 'webspeech'].includes(activeStt);

  return (
    <div className="min-h-screen w-full max-w-full bg-agri-cream-50 text-agri-green-950 flex flex-col overflow-x-hidden">
      {/* Forest-Green Header + Always-Visible Voice Control Dock */}
      <header className="w-full max-w-full overflow-x-hidden bg-gradient-to-br from-agri-green-950 via-agri-green-900 to-agri-green-800 text-agri-cream-50 border-b-4 border-agri-green-700 shadow-lg">
        <div className="w-full max-w-7xl mx-auto px-3 sm:px-6 py-4 space-y-4">
          {/* Top Branding & Honest Provider Status Row */}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3 min-w-0">
              <span className="text-3xl sm:text-4xl shrink-0" aria-hidden="true">🌾</span>
              <div className="min-w-0">
                <h1 className="text-xl sm:text-3xl font-extrabold tracking-tight text-agri-cream-50 break-words">
                  {tr('விவசாயி AI', 'Vivasayi AI')}
                </h1>
                <p className="text-xs sm:text-sm text-agri-green-200 font-medium break-words">
                  {tr('குரல் வழி பண்ணை உதவியாளர்', 'Voice-first farm assistant')}
                  {savedLocation ? ` • 📍 ${savedLocation}` : ''}
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <LanguageBadge
                languages={LANGUAGES}
                currentLanguage={currentLanguage}
                onChangeLanguage={changeLanguage}
              />
            </div>
          </div>

          {/* Farmer-facing availability stays simple; implementation details are opt-in. */}
          <div className="flex flex-wrap items-center gap-2 text-xs sm:text-sm" aria-label="Service availability">
            <span className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-emerald-500/20 border border-emerald-400/50 text-emerald-100 font-bold">
              <span className={`w-2 h-2 rounded-full ${voiceAvailable ? 'bg-emerald-400' : 'bg-red-400'}`} />
              {tr('குரல் சேவை தயார்', 'Voice service ready')}
            </span>
            <span className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-emerald-500/20 border border-emerald-400/50 text-emerald-100 font-bold">
              <span className="w-2 h-2 rounded-full bg-emerald-400" />
              {tr('பண்ணை கணக்குகள் தயார்', 'Farm tools ready')}
            </span>
            <span className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-full border font-bold ${
              dataGovKeyStatus === 'Key not set'
                ? 'bg-amber-500/20 border-amber-400/50 text-amber-100'
                : 'bg-emerald-500/20 border-emerald-400/50 text-emerald-100'
            }`}>
              <span className={`w-2 h-2 rounded-full ${dataGovKeyStatus === 'Key not set' ? 'bg-amber-300' : 'bg-emerald-400'}`} />
              {dataGovKeyStatus === 'Key not set'
                ? tr('சந்தை: தேதியிட்ட தரவு', 'Market: dated data')
                : tr('நேரடி சந்தை தயார்', 'Live market ready')}
            </span>
          </div>

          <details className="rounded-xl bg-agri-green-950/35 border border-agri-green-700/50 px-3 py-2 text-xs sm:text-sm">
            <summary className="cursor-pointer font-semibold text-agri-green-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-agri-cream-200 rounded">
              {tr('டெவலப்பர் தகவல்கள்', 'Developer diagnostics')}
            </summary>
            <div className="flex flex-wrap items-center gap-2 text-xs sm:text-sm max-w-full pt-3">
            <span className="inline-flex flex-wrap items-center gap-2 px-3 py-1 rounded-2xl sm:rounded-full bg-agri-green-950/70 border border-agri-green-600/50 text-agri-cream-100 font-semibold max-w-full break-words">
              <span
                className={`w-2 h-2 rounded-full shrink-0 ${
                  activeStt === 'faster-whisper' || activeStt === 'gemini'
                    ? 'bg-emerald-400'
                    : activeStt === 'wispr'
                      ? 'bg-blue-400'
                      : 'bg-amber-400'
                }`}
              />
              <span className="break-words min-w-0">
                STT: {sttLabel}
                {isLocalDiscovered ? ' (Cached)' : ''}
              </span>
            </span>

            <span className="inline-flex flex-wrap items-center gap-2 px-3 py-1 rounded-2xl sm:rounded-full bg-agri-green-950/70 border border-agri-green-600/50 text-agri-cream-100 font-semibold max-w-full break-words">
              <span className={`w-2 h-2 rounded-full shrink-0 ${detectedTamilVoice ? 'bg-emerald-400' : 'bg-amber-300'}`} />
              <span className="break-words min-w-0">TTS: {detectedTamilVoice ? `Tamil (${detectedTamilVoice.name})` : ttsEngineLabel}</span>
            </span>

            {providerInfo?.nlu && (
              <span className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-agri-green-950/70 border border-emerald-500/40 text-emerald-200 font-semibold max-w-full">
                <span className="w-2 h-2 rounded-full bg-emerald-400 shrink-0" />
                <span className="truncate">NLU: {providerInfo.nlu}</span>
              </span>
            )}

            <span
              className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full font-semibold max-w-full ${
                geminiConfigured
                  ? 'bg-emerald-500/20 border border-emerald-400/50 text-emerald-200'
                  : 'bg-amber-500/20 border border-amber-400/50 text-amber-200'
              }`}
            >
              Gemini: {geminiConfigured ? geminiModel : geminiKeyStatus || 'Key not set'}
            </span>

            {!wisprConfigured && (
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-amber-500/20 border border-amber-400/50 text-amber-200 font-semibold max-w-full">
                Wispr Flow: Key not set
              </span>
            )}

            {dataGovKeyStatus === 'Key not set' && (
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-amber-500/20 border border-amber-400/50 text-amber-200 font-semibold max-w-full">
                AGMARKNET API: Key not set
              </span>
            )}
            </div>
          </details>

          {/* Voice Control Dock: Orb + Listening/Speaking Indicator + Live Transcript */}
          <div className="bg-agri-green-950/50 border border-agri-green-700/60 rounded-2xl p-3 sm:p-4 grid grid-cols-1 lg:grid-cols-12 gap-4 items-center">
            <div className="lg:col-span-5 flex flex-col sm:flex-row items-center text-center sm:text-left gap-4 min-w-0">
              <VoiceOrb
                state={isActivated ? state : 'idle'}
                onClick={handleOrbClick}
                size={isActivated ? 'md' : 'lg'}
              />
              <div className="space-y-2 min-w-0 w-full">
                <StatusIndicator state={isActivated ? state : 'idle'} isActivated={isActivated} language={uiLanguage} />
                {!isActivated ? (
                  <p className="text-sm sm:text-base text-agri-cream-200 font-medium leading-snug">
                    மைக்ரோஃபோன் அனுமதிக்கு ஒருமுறை தொடவும். அதன் பிறகு முழுமையாகக் குரலால் மட்டுமே இயக்கலாம்.
                  </p>
                ) : (
                  <p className="text-xs sm:text-sm text-agri-green-200 font-medium">
                    Hands-free continuous listening active — no clicking required. Say &quot;Repeat&quot;, &quot;Stop&quot;, or any view name.
                  </p>
                )}
              </div>
            </div>

            <div className="lg:col-span-7 space-y-2 min-w-0 w-full">
              {isActivated && pendingConfirmation && (
                <div className="bg-amber-400 text-agri-green-950 rounded-xl px-4 py-2.5 text-sm sm:text-base font-extrabold shadow-md animate-pulse">
                  🗣️ வாய்மொழி உறுதிப்படுத்தல் தேவை: &quot;ஆம் / சரி&quot; அல்லது &quot;வேண்டாம்&quot; என்று சொல்லுங்கள்
                </div>
              )}

              <Transcript
                partial={partialTranscript}
                final_text={finalTranscript}
                assistantText={assistantText}
                state={isActivated ? state : 'idle'}
                isActivated={isActivated}
              />

              {error && (
                <div className="bg-red-900/80 border border-red-400 text-red-100 text-sm font-semibold rounded-xl px-4 py-2">
                  {error}
                </div>
              )}
            </div>
          </div>
        </div>
      </header>

      {/* Main Warm-Cream Accessible Dashboard Body */}
      <main className="flex-1 w-full max-w-7xl mx-auto px-3 sm:px-6 py-5 sm:py-6 space-y-5 min-w-0">
        <DashboardNav
          activeView={activeView}
          filters={viewFilters}
          onSelectView={selectView}
          onChangeFilter={updateFilters}
          onClearFilters={clearFilters}
          language={uiLanguage}
        />

        <DashboardViews
          activeView={activeView}
          snapshot={dashboardSnapshot}
          currentCard={currentCard}
          pendingConfirmation={pendingConfirmation}
          loadingSnapshot={loadingSnapshot}
          language={uiLanguage}
        />
      </main>

      <footer className="border-t border-agri-green-800/15 bg-agri-cream-100 py-4 px-6 text-center text-xs sm:text-sm text-agri-green-900/80 font-medium">
        Vivasayi AI • Accessible Cream &amp; Forest-Green Voice Dashboard • SQLite Volume Persistence (`vivasayi_data`)
      </footer>
    </div>
  );
}
