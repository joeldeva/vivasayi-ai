import React, { useState } from 'react';

export default function LanguageBadge({ languages = [], currentLanguage = 'auto', onChangeLanguage }) {
  const [isOpen, setIsOpen] = useState(false);

  const current = languages.find((l) => l.code === currentLanguage) || languages[0];

  const handleSelect = (code) => {
    onChangeLanguage(code);
    setIsOpen(false);
  };

  return (
    <div className="relative inline-block">
      <button
        onClick={() => setIsOpen(!isOpen)}
        className="min-h-11 text-sm font-semibold bg-agri-green-950/60 text-agri-cream-100 px-4 py-2 rounded-full border border-agri-cream-200/30 hover:bg-agri-green-950/80 transition-colors"
      >
        🌐 {current.label}
      </button>

      {isOpen && (
        <div className="absolute top-full mt-2 left-0 sm:left-auto sm:right-0 bg-agri-green-950 border border-agri-green-600/60 rounded-xl shadow-2xl z-30 min-w-[220px] max-w-[calc(100vw-2rem)] overflow-hidden">
          {languages.map((lang) => (
            <button
              key={lang.code}
              onClick={() => handleSelect(lang.code)}
              className={`w-full text-left px-4 py-3 text-base font-medium transition-colors ${
                lang.code === currentLanguage
                  ? 'bg-agri-green-700 text-agri-cream-50 font-bold'
                  : 'text-agri-cream-100 hover:bg-agri-green-800'
              }`}
            >
              {lang.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
