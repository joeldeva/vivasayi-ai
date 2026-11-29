import React from 'react';

const STATE_STYLES = {
  idle: {
    bg: 'bg-agri-green-600/40',
    glow: 'shadow-lg shadow-agri-green-500/20',
    animation: 'animate-orb-idle',
    icon: '🎙️',
    rings: false,
  },
  listening: {
    bg: 'bg-agri-green-500',
    glow: 'shadow-xl shadow-agri-green-400/50',
    animation: 'animate-orb-listening',
    icon: '🌾',
    rings: true,
  },
  thinking: {
    bg: 'bg-agri-green-600',
    glow: 'shadow-lg shadow-yellow-400/30',
    animation: 'animate-orb-thinking',
    icon: '🤔',
    rings: false,
  },
  speaking: {
    bg: 'bg-agri-green-400',
    glow: 'shadow-xl shadow-agri-green-300/60',
    animation: 'animate-orb-speaking',
    icon: '🗣️',
    rings: true,
  },
  error: {
    bg: 'bg-red-600/60',
    glow: 'shadow-lg shadow-red-500/30',
    animation: '',
    icon: '⚠️',
    rings: false,
  },
};

export default function VoiceOrb({ state = 'idle', onClick }) {
  const style = STATE_STYLES[state] || STATE_STYLES.idle;

  return (
    <button
      onClick={onClick}
      className="relative flex items-center justify-center focus:outline-none"
      aria-label={state === 'idle' ? 'Start listening' : `Voice assistant is ${state}`}
    >
      {/* Expanding rings during listening/speaking */}
      {style.rings && (
        <>
          <div className="orb-ring w-36 h-36 -translate-x-1/2 -translate-y-1/2 top-1/2 left-1/2" />
          <div className="orb-ring orb-ring-delay-1 w-36 h-36 -translate-x-1/2 -translate-y-1/2 top-1/2 left-1/2" />
          <div className="orb-ring orb-ring-delay-2 w-36 h-36 -translate-x-1/2 -translate-y-1/2 top-1/2 left-1/2" />
        </>
      )}

      {/* Thinking ring */}
      {state === 'thinking' && (
        <div className="absolute w-40 h-40 rounded-full border-4 border-transparent border-t-agri-green-300 border-r-agri-green-300 animate-orb-thinking" />
      )}

      {/* Main orb */}
      <div
        className={`
          w-36 h-36 rounded-full flex items-center justify-center
          ${style.bg} ${style.glow}
          ${state !== 'thinking' ? style.animation : ''}
          transition-all duration-500 ease-in-out
          backdrop-blur-sm border border-white/10
          cursor-pointer active:scale-95
        `}
      >
        <span className="text-5xl select-none" role="img" aria-hidden="true">
          {style.icon}
        </span>
      </div>
    </button>
  );
}
