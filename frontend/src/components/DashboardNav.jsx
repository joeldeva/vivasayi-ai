import React from 'react';

export const DASHBOARD_TABS = [
  { id: 'overview', icon: '🏡', labelEn: 'Overview', labelTa: 'முகப்பு', labelHi: 'मुखपृष्ठ', voiceHint: '"Open overview"' },
  { id: 'advisory', icon: '🔬', labelEn: 'Crop Advisory', labelTa: 'ஆலோசனை', labelHi: 'फसल सलाह', voiceHint: '"Open advisory"' },
  { id: 'weather', icon: '🌤️', labelEn: 'Weather', labelTa: 'வானிலை', labelHi: 'मौसम', voiceHint: '"Open weather"' },
  { id: 'market', icon: '📈', labelEn: 'Market', labelTa: 'சந்தை', labelHi: 'मंडी', voiceHint: '"Open market"' },
  { id: 'expenses', icon: '🧾', labelEn: 'Expenses', labelTa: 'செலவுகள்', labelHi: 'खर्च', voiceHint: '"Open expenses"' },
  { id: 'revenue', icon: '💵', labelEn: 'Revenue', labelTa: 'வருவாய்', labelHi: 'आमदनी', voiceHint: '"Open revenue"' },
  { id: 'profit', icon: '📊', labelEn: 'Profit & Loss', labelTa: 'லாபம்', labelHi: 'लाभ और हानि', voiceHint: '"Open profit"' },
];

const DATE_RANGES = [
  { key: 'today', labelEn: 'Today', labelTa: 'இன்று', labelHi: 'आज' },
  { key: '7d', labelEn: 'Last 7 Days', labelTa: '7 நாட்கள்', labelHi: 'पिछले 7 दिन' },
  { key: '30d', labelEn: 'Last 30 Days', labelTa: '30 நாட்கள்', labelHi: 'पिछले 30 दिन' },
  { key: '90d', labelEn: 'Last 90 Days', labelTa: '90 நாட்கள்', labelHi: 'पिछले 90 दिन' },
  { key: 'all', labelEn: 'All Time', labelTa: 'முழுவதும்', labelHi: 'सभी समय' },
];

export default function DashboardNav({
  activeView = 'overview',
  filters = {},
  onSelectView,
  onChangeFilter,
  onClearFilters,
  language = 'en',
}) {
  const activeDateRange = filters.date_range || '30d';
  const hasExtraFilters = Boolean(filters.crop || filters.district || filters.category || filters.payment_status);
  const label = (item) => (language === 'ta' ? item.labelTa : language === 'hi' ? item.labelHi : item.labelEn);

  return (
    <section aria-label="Dashboard Navigation and Voice Filters" className="w-full space-y-3">
      {/* 7-View Navigation Grid (All 7 visible at once on desktop, zero page overflow on mobile) */}
      <nav className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2.5 w-full">
        {DASHBOARD_TABS.map((tab) => {
          const isActive = activeView === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => onSelectView?.(tab.id)}
              className={`group flex items-center gap-2 px-3 py-2.5 rounded-2xl border-2 text-left transition-all min-w-0 focus:outline-none focus-visible:ring-4 focus-visible:ring-agri-green-400 ${
                isActive
                  ? 'bg-agri-green-900 text-agri-cream-50 border-agri-green-800 shadow-lg'
                  : 'bg-agri-cream-100 text-agri-green-950 border-agri-green-700/20 hover:bg-agri-green-50 hover:border-agri-green-600/40'
              }`}
              aria-current={isActive ? 'page' : undefined}
            >
              <span className="text-xl sm:text-2xl leading-none shrink-0" aria-hidden="true">{tab.icon}</span>
              <div className="min-w-0">
                <div className="text-xs sm:text-sm font-bold leading-tight truncate">
                  {label(tab)}
                </div>
                <div
                  className={`text-[11px] mt-0.5 truncate ${
                    isActive ? 'text-agri-green-200' : 'text-agri-green-700/80'
                  }`}
                >
                  {language === 'ta' ? 'குரலில் திறக்கலாம்' : language === 'hi' ? 'आवाज़ से खोलें' : tab.voiceHint}
                </div>
              </div>
            </button>
          );
        })}
      </nav>

      {/* Voice-Controlled Date Range & Active Filter Bar */}
      <div className="bg-agri-cream-100 border-2 border-agri-green-800/15 rounded-2xl px-4 py-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs sm:text-sm font-bold uppercase tracking-wider text-agri-green-900 mr-1">
            📅 {language === 'ta' ? 'காலம்' : language === 'hi' ? 'समय' : 'Range'}:
          </span>
          {DATE_RANGES.map((dr) => {
            const selected = activeDateRange === dr.key;
            return (
              <button
                key={dr.key}
                type="button"
                onClick={() => onChangeFilter?.({ date_range: dr.key })}
                className={`min-h-11 px-3 py-1.5 rounded-xl text-xs sm:text-sm font-bold border transition-colors ${
                  selected
                    ? 'bg-agri-green-800 text-agri-cream-50 border-agri-green-900'
                    : 'bg-white text-agri-green-900 border-agri-green-700/25 hover:bg-agri-green-50'
                }`}
              >
                {label(dr)}
              </button>
            );
          })}
        </div>

        {/* Active Spoken Filter Pills & Hints */}
        <div className="flex flex-wrap items-center gap-2 text-xs sm:text-sm">
          {filters.crop && (
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-agri-green-800 text-agri-cream-50 font-bold">
              🌾 {language === 'ta' ? 'பயிர்' : language === 'hi' ? 'फसल' : 'Crop'}: {filters.crop}
            </span>
          )}
          {filters.district && (
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-agri-green-700 text-agri-cream-50 font-bold">
              📍 {filters.district}
            </span>
          )}
          {filters.category && (
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-amber-800 text-agri-cream-50 font-bold">
              🏷️ {filters.category}
            </span>
          )}
          {filters.payment_status === 'unpaid_or_partial' && (
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-amber-700 text-agri-cream-50 font-bold">
              ⏳ {language === 'ta' ? 'பாக்கி மட்டும்' : language === 'hi' ? 'केवल बकाया' : 'Unpaid only'}
            </span>
          )}
          {hasExtraFilters && (
            <button
              type="button"
              onClick={() => onClearFilters?.()}
              className="px-3 py-1 rounded-full bg-red-100 text-red-900 border border-red-300 font-bold hover:bg-red-200"
            >
              ✕ {language === 'ta' ? 'நீக்கு' : language === 'hi' ? 'हटाएँ' : 'Clear'}
            </button>
          )}
          <span className="text-xs text-agri-green-800/80 font-medium">
            🗣️ {language === 'ta'
              ? '“கடந்த 7 நாட்கள்” / “நெல் மட்டும்” / “வடிகட்டி நீக்கு”'
              : language === 'hi'
                ? '“पिछले 7 दिन” / “धान दिखाओ” / “फ़िल्टर हटाओ”'
                : '“Last 7 days” / “Filter by paddy” / “Clear filters”'}
          </span>
        </div>
      </div>
    </section>
  );
}
