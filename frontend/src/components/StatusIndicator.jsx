import React from 'react';

const STATUS_META = {
  idle: {
    labelTa: 'தயார்',
    labelEn: 'Ready (Paused)',
    labelHi: 'तैयार',
    pillClass: 'bg-agri-green-950/60 text-agri-cream-200 border-agri-green-600/50',
    dotClass: 'bg-agri-cream-300',
  },
  paused: {
    labelTa: 'சிறிது காத்திருக்கவும்',
    labelEn: 'Mic paused — preventing echo',
    labelHi: 'माइक रुका है — गूंज रोक रहे हैं',
    pillClass: 'bg-slate-500/25 text-slate-100 border-slate-300',
    dotClass: 'bg-slate-300 animate-pulse',
  },
  listening: {
    labelTa: 'கேட்கிறேன்...',
    labelEn: 'Listening — Speak now',
    labelHi: 'सुन रहा हूँ — अब बोलें',
    pillClass: 'bg-emerald-500/25 text-emerald-100 border-emerald-400',
    dotClass: 'bg-emerald-400 animate-ping',
  },
  thinking: {
    labelTa: 'சிந்திக்கிறேன்...',
    labelEn: 'Processing Tools...',
    labelHi: 'जानकारी तैयार हो रही है...',
    pillClass: 'bg-amber-500/25 text-amber-100 border-amber-400',
    dotClass: 'bg-amber-300 animate-pulse',
  },
  speaking: {
    labelTa: 'பேசுகிறேன்...',
    labelEn: 'Speaking Response',
    labelHi: 'उत्तर बोल रहा हूँ',
    pillClass: 'bg-agri-cream-200/25 text-agri-cream-50 border-agri-cream-200',
    dotClass: 'bg-agri-cream-100 animate-pulse',
  },
  error: {
    labelTa: 'பிழை',
    labelEn: 'Mic Interrupted',
    labelHi: 'माइक में समस्या',
    pillClass: 'bg-red-600/30 text-red-100 border-red-400',
    dotClass: 'bg-red-400',
  },
};

export default function StatusIndicator({ state = 'idle', isActivated = false, language = 'en' }) {
  if (!isActivated) {
    return (
      <div className="inline-flex flex-wrap items-center justify-center sm:justify-start gap-2 px-3.5 py-2 rounded-2xl sm:rounded-full border border-agri-cream-200/40 bg-agri-green-950/60 text-agri-cream-100 text-sm sm:text-base font-semibold max-w-full">
        <span className="w-2.5 h-2.5 rounded-full bg-agri-cream-300 shrink-0" />
        <span className="break-words">
          {language === 'ta'
            ? 'தொடங்க வட்டத்தை ஒருமுறை தொடவும்'
            : language === 'hi'
              ? 'शुरू करने के लिए आवाज़ वाले बटन को एक बार दबाएँ'
              : 'Tap the voice orb once to activate'}
        </span>
      </div>
    );
  }

  const meta = STATUS_META[state] || STATUS_META.idle;

  return (
    <div
      role="status"
      aria-live="polite"
      className={`inline-flex flex-wrap items-center justify-center sm:justify-start gap-2.5 px-3.5 py-2 rounded-2xl sm:rounded-full border-2 font-bold text-sm sm:text-lg max-w-full transition-all duration-300 ${meta.pillClass}`}
    >
      <span className={`w-3 h-3 rounded-full shrink-0 ${meta.dotClass}`} />
      <span>{language === 'ta' ? meta.labelTa : language === 'hi' ? meta.labelHi : meta.labelEn}</span>

      {state === 'listening' && (
        <span className="inline-flex items-end gap-1 h-5 ml-1" aria-hidden="true">
          {[0, 1, 2, 3].map((i) => (
            <span
              key={i}
              className="w-1.5 bg-emerald-300 rounded-full animate-bounce"
              style={{
                height: `${10 + ((i % 2) * 8)}px`,
                animationDelay: `${i * 0.12}s`,
              }}
            />
          ))}
        </span>
      )}

      {state === 'speaking' && (
        <span className="inline-flex items-end gap-1 h-5 ml-1" aria-hidden="true">
          {[0, 1, 2, 3].map((i) => (
            <span
              key={i}
              className="w-1.5 bg-agri-cream-200 rounded-full animate-pulse"
              style={{
                height: `${12 + ((i % 3) * 4)}px`,
                animationDelay: `${i * 0.15}s`,
              }}
            />
          ))}
        </span>
      )}
    </div>
  );
}
