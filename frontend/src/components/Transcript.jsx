import React, { useRef, useEffect } from 'react';

export default function Transcript({ partial = '', final_text = '', assistantText = '', state = 'idle', isActivated = false }) {
  const containerRef = useRef(null);

  useEffect(() => {
    if (containerRef.current) {
      containerRef.current.scrollTop = containerRef.current.scrollHeight;
    }
  }, [partial, final_text, assistantText]);

  const hasContent = partial || final_text || assistantText;

  return (
    <div
      ref={containerRef}
      className="bg-agri-cream-50 text-agri-green-950 rounded-2xl p-4 max-h-56 overflow-y-auto border-2 border-agri-green-700/20 shadow-inner space-y-3"
    >
      {final_text && (
        <div>
          <span className="text-xs uppercase tracking-wider text-agri-green-700 font-bold">
            நீங்கள் சொன்னது (You said):
          </span>
          <p className="text-agri-green-950 text-base font-medium mt-1 leading-relaxed">
            {final_text}
          </p>
        </div>
      )}

      {partial && !final_text && (
        <div>
          <span className="text-xs uppercase tracking-wider text-agri-green-700 font-bold">
            கேட்கிறது (Hearing):
          </span>
          <p className="text-agri-green-800 text-base mt-1 italic leading-relaxed">
            {partial}
            <span className="inline-block w-1 h-5 bg-agri-green-600 ml-1 animate-pulse align-middle" />
          </p>
        </div>
      )}

      {assistantText && (
        <div className={final_text || partial ? 'pt-3 border-t border-agri-green-800/15' : ''}>
          <span className="text-xs uppercase tracking-wider text-agri-green-800 font-bold">
            விவசாயி AI (Response):
          </span>
          <p className="text-agri-green-950 text-base font-semibold mt-1 leading-relaxed">
            {assistantText}
          </p>
        </div>
      )}

      {!hasContent && (
        <p className="text-agri-green-800/80 text-sm sm:text-base text-center py-2 font-medium break-words">
          {!isActivated
            ? 'தொடங்க மேலே உள்ள மைக்ரோஃபோன் வட்டத்தை ஒருமுறை தொடவும் • Tap the Voice Orb once to activate.'
            : state === 'listening'
              ? 'உங்கள் குரலுக்காக காத்திருக்கிறேன்... Listening for your voice...'
              : 'செயலில் உள்ளது. தமிழ், ஆங்கிலம் அல்லது தங்கிலீஷில் பேசுங்கள்.'}
        </p>
      )}
    </div>
  );
}
