import React, { useState, useCallback } from 'react';
import VoiceOrb from './components/VoiceOrb';
import Transcript from './components/Transcript';
import StatusIndicator from './components/StatusIndicator';
import LanguageBadge from './components/LanguageBadge';
import DashboardNav from './components/DashboardNav';
import DashboardViews from './components/DashboardViews';
import { useVoiceLoop } from './hooks/useVoiceLoop';

const LANGUAGES = [
  { code: 'auto', label: 'All Indian Languages' },
  { code: 'ta', label: 'தமிழ்' },
  { code: 'en', label: 'English' },
  { code: 'hi', label: 'हिन्दी' },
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
    currentCard,
    pendingConfirmation,
    activeView,
    viewFilters,
    dashboardSnapshot,
    loadingSnapshot,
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
  const uiLanguage = ['ta', 'hi'].includes(currentLanguage) ? currentLanguage : 'en';
  const tr = (ta, en, hi = en) => (uiLanguage === 'ta' ? ta : uiLanguage === 'hi' ? hi : en);

  return (
    <div className="min-h-screen w-full max-w-full bg-agri-cream-50 text-agri-green-950 flex flex-col overflow-x-hidden">
      {/* Forest-Green Header + Always-Visible Voice Control Dock */}
      <header className="w-full max-w-full overflow-x-hidden bg-gradient-to-br from-agri-green-950 via-agri-green-900 to-agri-green-800 text-agri-cream-50 border-b-4 border-agri-green-700 shadow-lg">
        <div className="w-full max-w-7xl mx-auto px-3 sm:px-6 py-4 space-y-4">
          {/* Top branding and farmer language selection */}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3 min-w-0">
              <span className="text-3xl sm:text-4xl shrink-0" aria-hidden="true">🌾</span>
              <div className="min-w-0">
                <h1 className="text-xl sm:text-3xl font-extrabold tracking-tight text-agri-cream-50 break-words">
                  {tr('விவசாயி AI', 'Vivasayi AI', 'किसान AI')}
                </h1>
                <p className="text-xs sm:text-sm text-agri-green-200 font-medium break-words">
                  {tr('குரல் வழி பண்ணை உதவியாளர்', 'Voice-first farm assistant', 'आवाज़ से चलने वाला कृषि सहायक')}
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
                    {tr(
                      'மைக்ரோஃபோன் அனுமதிக்கு ஒருமுறை தொடவும். அதன் பிறகு குரலால் இயக்கலாம்.',
                      'Tap once to allow the microphone. After that, use your voice.',
                      'माइक्रोफ़ोन की अनुमति देने के लिए एक बार टैप करें। फिर आवाज़ से चलाएँ।'
                    )}
                  </p>
                ) : (
                  <p className="text-xs sm:text-sm text-agri-green-200 font-medium">
                    {tr(
                      'தொடர்ந்து கேட்கிறது. “மீண்டும்”, “நிறுத்து” அல்லது பக்கத்தின் பெயரைச் சொல்லுங்கள்.',
                      'Hands-free listening is active. Say “Repeat”, “Stop”, or a view name.',
                      'हैंड्स-फ़्री सुनना चालू है। “दोहराओ”, “रुको” या पेज का नाम बोलें।'
                    )}
                  </p>
                )}
              </div>
            </div>

            <div className="lg:col-span-7 space-y-2 min-w-0 w-full">
              {isActivated && pendingConfirmation && (
                <div className="bg-amber-400 text-agri-green-950 rounded-xl px-4 py-2.5 text-sm sm:text-base font-extrabold shadow-md animate-pulse">
                  🗣️ {tr(
                    '“ஆம் / சரி” அல்லது “வேண்டாம்” என்று சொல்லுங்கள்',
                    'Say “Yes / Confirm” or “No / Cancel”',
                    '“हाँ / पुष्टि करो” या “नहीं / रद्द करो” बोलें'
                  )}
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
        {tr('விவசாயி AI • குரல் வழி விவசாய உதவி', 'Vivasayi AI • Voice-first agricultural assistance', 'किसान AI • आवाज़ आधारित कृषि सहायता')}
      </footer>
    </div>
  );
}
