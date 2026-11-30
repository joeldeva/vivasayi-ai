import React from 'react';

const STATE_STYLES = {
  idle: {
    bg: 'bg-agri-green-700/80 border-agri-cream-200/30',
    glow: 'shadow-lg shadow-agri-green-900/30',
    animation: 'animate-orb-idle',
    icon: '🎙️',
    rings: false,
  },
  paused: {
    bg: 'bg-slate-600 border-slate-300/70',
    glow: 'shadow-lg shadow-slate-500/30',
    animation: '',
    icon: '⏸️',
    rings: false,
  },
  listening: {
    bg: 'bg-emerald-500 border-agri-cream-100/70',
    glow: 'shadow-2xl shadow-emerald-400/50',
    animation: 'animate-orb-listening',
    icon: '🌾',
    rings: true,
  },
  thinking: {
    bg: 'bg-amber-600 border-amber-200/70',
    glow: 'shadow-xl shadow-amber-400/40',
    animation: 'animate-orb-thinking',
    icon: '🤔',
    rings: false,
  },
  speaking: {
    bg: 'bg-agri-green-500 border-agri-cream-100/80',
    glow: 'shadow-2xl shadow-agri-green-300/60',
    animation: 'animate-orb-speaking',
    icon: '🗣️',
    rings: true,
  },
  error: {
    bg: 'bg-red-700 border-red-300/70',
    glow: 'shadow-lg shadow-red-600/40',
    animation: '',
    icon: '⚠️',
    rings: false,
  },
};

export default function VoiceOrb({ state = 'idle', onClick, size = 'md' }) {
  const style = STATE_STYLES[state] || STATE_STYLES.idle;
  const dims =
    size === 'lg'
      ? { orb: 'w-32 h-32 sm:w-36 sm:h-36', ring: 'w-32 h-32 sm:w-36 sm:h-36', think: 'w-36 h-36 sm:w-40 sm:h-40', icon: 'text-5xl' }
      : { orb: 'w-20 h-20 sm:w-24 sm:h-24', ring: 'w-20 h-20 sm:w-24 sm:h-24', think: 'w-24 h-24 sm:w-28 sm:h-28', icon: 'text-3xl sm:text-4xl' };

  return (
    <button
      onClick={onClick}
      className="relative flex items-center justify-center focus:outline-none focus-visible:ring-4 focus-visible:ring-agri-cream-300 rounded-full shrink-0"
      aria-label={state === 'idle' ? 'Start listening' : `Voice assistant is ${state}`}
    >
      {/* Expanding rings during listening/speaking */}
      {style.rings && (
        <>
          <div className={`orb-ring ${dims.ring} -translate-x-1/2 -translate-y-1/2 top-1/2 left-1/2`} />
          <div className={`orb-ring orb-ring-delay-1 ${dims.ring} -translate-x-1/2 -translate-y-1/2 top-1/2 left-1/2`} />
          <div className={`orb-ring orb-ring-delay-2 ${dims.ring} -translate-x-1/2 -translate-y-1/2 top-1/2 left-1/2`} />
        </>
      )}

      {/* Thinking ring */}
      {state === 'thinking' && (
        <div className={`absolute ${dims.think} rounded-full border-4 border-transparent border-t-agri-cream-200 border-r-agri-cream-200 animate-orb-thinking`} />
      )}

      {/* Main orb */}
      <div
        className={`
          ${dims.orb} rounded-full flex items-center justify-center
          ${style.bg} ${style.glow}
          ${state !== 'thinking' ? style.animation : ''}
          transition-all duration-300 ease-in-out
          border-2 cursor-pointer active:scale-95
        `}
      >
        <span className={`${dims.icon} select-none`} role="img" aria-hidden="true">
          {style.icon}
        </span>
      </div>
    </button>
  );
}
