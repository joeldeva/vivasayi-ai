import React, { useState } from 'react';

export default function LanguageBadge({ languages = [], currentLanguage = 'auto', onChangeLanguage }) {
  const [isOpen, setIsOpen] = useState(false);

  const current = languages.find((l) => l.code === currentLanguage) || languages[0];

  const handleSelect = (code) => {
    onChangeLanguage(code);
    setIsOpen(false);
  };

  return (
    <div className="relative mt-3 inline-block">
      <button
        onClick={() => setIsOpen(!isOpen)}
        className="text-xs bg-agri-green-600/40 text-agri-cream-200 px-3 py-1.5 rounded-full border border-agri-green-500/30 hover:bg-agri-green-600/60 transition-colors"
      >
        🌐 {current.label}
      </button>

      {isOpen && (
        <div className="absolute top-full mt-1 left-1/2 -translate-x-1/2 bg-agri-green-800 border border-agri-green-600/40 rounded-lg shadow-xl z-10 min-w-[180px] overflow-hidden">
          {languages.map((lang) => (
            <button
              key={lang.code}
              onClick={() => handleSelect(lang.code)}
              className={`w-full text-left px-4 py-2.5 text-sm transition-colors ${
                lang.code === currentLanguage
                  ? 'bg-agri-green-600/40 text-agri-cream-100'
                  : 'text-agri-cream-200 hover:bg-agri-green-700/40'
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
