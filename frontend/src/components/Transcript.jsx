import React, { useRef, useEffect } from 'react';

export default function Transcript({ partial = '', final_text = '', assistantText = '', state = 'idle' }) {
  const containerRef = useRef(null);

  useEffect(() => {
    if (containerRef.current) {
      containerRef.current.scrollTop = containerRef.current.scrollHeight;
    }
  }, [partial, final_text, assistantText]);

  const hasContent = partial || final_text || assistantText;

  if (!hasContent && state === 'idle') return null;

  return (
    <div
      ref={containerRef}
      className="bg-agri-green-900/40 backdrop-blur-sm rounded-2xl p-4 max-h-40 overflow-y-auto border border-agri-green-600/20"
    >
      {/* User's final transcript */}
      {final_text && (
        <div className="mb-2">
          <span className="text-[10px] uppercase tracking-wider text-agri-green-400/60 font-medium">
            You said:
          </span>
          <p className="text-agri-cream-100 text-sm mt-0.5 leading-relaxed">
            {final_text}
          </p>
        </div>
      )}

      {/* Partial (live) transcript */}
      {partial && !final_text && (
        <div>
          <span className="text-[10px] uppercase tracking-wider text-agri-green-400/60 font-medium">
            Hearing:
          </span>
          <p className="text-agri-cream-200/80 text-sm mt-0.5 italic leading-relaxed">
            {partial}
            <span className="inline-block w-0.5 h-4 bg-agri-green-400 ml-1 animate-pulse align-middle" />
          </p>
        </div>
      )}

      {/* Assistant response */}
      {assistantText && (
        <div className="mt-2 pt-2 border-t border-agri-green-600/20">
          <span className="text-[10px] uppercase tracking-wider text-agri-green-400/60 font-medium">
            Vivasayi:
          </span>
          <p className="text-agri-cream-100 text-sm mt-0.5 leading-relaxed">
            {assistantText}
          </p>
        </div>
      )}

      {/* Empty listening state */}
      {!hasContent && state === 'listening' && (
        <p className="text-agri-cream-200/40 text-sm text-center italic">
          Listening for your voice...
        </p>
      )}
    </div>
  );
}
