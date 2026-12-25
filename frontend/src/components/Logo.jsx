import React from 'react';

export function ObbMark({ size = 34 }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 48 48"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
      className="shrink-0"
    >
      <rect x="2" y="2" width="44" height="44" rx="11" fill="#14161D" stroke="#E5A93C" strokeWidth="2" />
      {/* Open hardcover leaves */}
      <path
        d="M9 14.5C15.5 13 20.5 14.6 24 18C27.5 14.6 32.5 13 39 14.5V33.5C32.5 32 27.5 33.6 24 37C20.5 33.6 15.5 32 9 33.5V14.5Z"
        fill="#E5A93C"
      />
      {/* Left/Right inner page cutouts */}
      <path
        d="M12.5 17.5C16.8 16.9 20 18.1 22.3 20.4V31.5C20 29.8 16.8 29 12.5 29.5V17.5Z"
        fill="#F5F1E8"
      />
      <path
        d="M35.5 17.5C31.2 16.9 28 18.1 25.7 20.4V31.5C28 29.8 31.2 29 35.5 29.5V17.5Z"
        fill="#F5F1E8"
      />
      {/* Center 1.75 mm filament hinge pin */}
      <line x1="24" y1="11" x2="24" y2="39" stroke="#E06A5E" strokeWidth="2.4" strokeLinecap="round" />
      <circle cx="24" cy="11" r="2" fill="#E06A5E" />
      <circle cx="24" cy="39" r="2" fill="#E06A5E" />
    </svg>
  );
}

export default function Logo({ compact = false }) {
  return (
    <div className="flex items-center gap-2.5 select-none">
      <ObbMark size={compact ? 30 : 34} />
      <div className="leading-tight">
        <div className="font-serif font-bold tracking-tight text-[#F5F1E8] text-lg flex items-center gap-1.5">
          OpenBook<span className="text-[#E5A93C]">Binder</span>
        </div>
        {!compact && (
          <div className="text-[10px] tracking-[0.18em] uppercase text-[#9AA0AC] font-semibold">
            OBB • openbookbinder.com
          </div>
        )}
      </div>
    </div>
  );
}
