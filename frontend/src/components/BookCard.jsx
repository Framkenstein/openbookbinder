import React, { useState } from 'react';
import { Headphones, Sparkles, Printer } from 'lucide-react';

export default function BookCard({ book, onSelect, rank }) {
  const score = book.popularity?.total_score ?? 0;
  const baseThumbUrl = book.cover_url
    ? `${book.cover_url}${book.cover_url.includes('?') ? '&' : '?'}thumb=1`
    : '';
  const [imgSrc, setImgSrc] = useState(baseThumbUrl);
  const [imgFailed, setImgFailed] = useState(false);
  const [retried, setRetried] = useState(false);

  const handleImgError = () => {
    if (!retried && baseThumbUrl) {
      setRetried(true);
      setTimeout(() => {
        setImgSrc(`${baseThumbUrl}&r=1`);
      }, 900);
    } else {
      setImgFailed(true);
    }
  };

  return (
    <button
      onClick={() => onSelect(book)}
      className="group relative shrink-0 w-[168px] sm:w-[196px] lg:w-[214px] text-left focus:outline-none transition-transform duration-300 hover:-translate-y-1.5 hover:z-20"
    >
      <div
        className="relative aspect-[7/10.2] rounded-xl overflow-hidden bg-[#14161D] border border-[#272B38] group-hover:border-[#E5A93C] shadow-lg group-hover:shadow-[#E5A93C]/20 transition-all"
        style={{ backgroundColor: book.cover_palette?.[0] || '#14161D' }}
      >
        {!imgFailed && imgSrc ? (
          <img
            src={imgSrc}
            alt={book.title}
            loading="lazy"
            decoding="async"
            onError={handleImgError}
            className="w-full h-full object-cover transition-transform duration-500 group-hover:scale-105"
          />
        ) : (
          <div className="w-full h-full flex flex-col items-center justify-center p-4 text-center">
            <div className="font-serif text-base font-bold text-[#F5F1E8] line-clamp-3">{book.title}</div>
            <div className="text-[10px] uppercase tracking-wider text-[#E5A93C] mt-2">{book.author}</div>
          </div>
        )}

        {/* Rank numeral badge for top picks */}
        {typeof rank === 'number' && (
          <div className="absolute top-2 left-2 px-2 py-0.5 rounded-md bg-black/80 backdrop-blur border border-[#E5A93C]/50 text-[#E5A93C] text-[11px] font-extrabold">
            #{rank}
          </div>
        )}

        {/* OBB Popularity Score pill */}
        <div className="absolute top-2 right-2 px-2 py-0.5 rounded-md bg-black/80 backdrop-blur border border-white/15 text-[#F5F1E8] text-[10px] font-bold">
          OBB {score}
        </div>

        {/* Hover overlay with quick format chips */}
        <div className="absolute inset-x-0 bottom-0 p-3 bg-gradient-to-t from-[#0B0C10] via-[#0B0C10]/85 to-transparent opacity-0 group-hover:opacity-100 transition-opacity duration-300">
          <div className="flex flex-wrap gap-1 mb-1.5">
            <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-[#E5A93C] text-[#0B0C10] text-[9px] font-bold">
              <Printer className="w-2.5 h-2.5" /> PDF + 3MF
            </span>
            {book.has_audiobook && (
              <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-[#38B884]/25 text-[#66E0AE] text-[9px] font-bold">
                <Headphones className="w-2.5 h-2.5" /> Audio
              </span>
            )}
            {book.has_illustrations && (
              <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-white/15 text-white text-[9px] font-bold">
                <Sparkles className="w-2.5 h-2.5" /> Illus.
              </span>
            )}
          </div>
          <div className="text-[11px] text-[#C6CBD4] line-clamp-2">{book.description}</div>
        </div>
      </div>

      <div className="mt-2.5 px-0.5">
        <div className="text-sm font-semibold text-[#F5F1E8] truncate group-hover:text-[#E5A93C] transition">
          {book.title}
        </div>
        <div className="text-xs text-[#9AA0AC] truncate flex items-center justify-between gap-2">
          <span className="truncate">{book.author}</span>
          <span className="shrink-0 text-[10px] text-[#787F8C]">{book.estimated_pages}p</span>
        </div>
      </div>
    </button>
  );
}
