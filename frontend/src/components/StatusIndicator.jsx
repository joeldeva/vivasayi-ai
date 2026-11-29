import React from 'react';

const STATUS_TEXT = {
  idle: { text: 'Ready', color: 'text-agri-green-300/70' },
  listening: { text: 'Listening...', color: 'text-agri-green-200' },
  thinking: { text: 'Thinking...', color: 'text-yellow-300' },
  speaking: { text: 'Speaking...', color: 'text-agri-cream-200' },
  error: { text: 'Error occurred', color: 'text-red-300' },
};

export default function StatusIndicator({ state = 'idle', isActivated = false }) {
  if (!isActivated) {
    return (
      <div className="text-center">
        <p className="text-agri-green-300/50 text-sm font-medium">
          Tap to activate
        </p>
      </div>
    );
  }

  const { text, color } = STATUS_TEXT[state] || STATUS_TEXT.idle;

  return (
    <div className="text-center">
      <p className={`text-sm font-medium ${color} transition-colors duration-300`}>
        {text}
      </p>
      {state === 'listening' && (
        <div className="flex justify-center gap-1 mt-2">
          {[0, 1, 2].map((i) => (
            <div
              key={i}
              className="w-1.5 h-1.5 rounded-full bg-agri-green-400 animate-bounce"
              style={{ animationDelay: `${i * 0.15}s` }}
            />
          ))}
        </div>
      )}
      {state === 'thinking' && (
        <div className="flex justify-center gap-1.5 mt-2">
          {[0, 1, 2].map((i) => (
            <div
              key={i}
              className="w-2 h-2 rounded-full bg-yellow-400 animate-pulse"
              style={{ animationDelay: `${i * 0.3}s` }}
            />
          ))}
        </div>
      )}
    </div>
  );
}
