import React from 'react';
import { Printer, Box, Headphones, Flame, BookOpen } from 'lucide-react';

export default function Hero({ book, onOpenBook }) {
  if (!book) return null;
  const pop = book.popularity;

  return (
    <section className="relative w-full min-h-[74vh] lg:min-h-[82vh] flex items-end overflow-hidden pt-20">
      {/* Ambient blurred cover backdrop */}
      <div
        className="absolute inset-0 bg-cover bg-center scale-110 opacity-45 blur-xl"
        style={{
          backgroundImage: `url(${book.cover_url})`,
          backgroundColor: book.cover_palette?.[0] || '#14161D',
        }}
      />
      <div className="hero-vignette absolute inset-0" />

      <div className="relative z-10 max-w-[1440px] w-full mx-auto px-4 sm:px-8 pb-12 lg:pb-16 grid lg:grid-cols-12 gap-8 items-end">
        <div className="lg:col-span-7 space-y-5">
          {/* Badges */}
          <div className="flex flex-wrap items-center gap-2 text-xs font-semibold">
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#E5A93C] text-[#0B0C10]">
              <Flame className="w-3.5 h-3.5" />
              #1 Trending • OBB {pop.total_score}
            </span>
            <span className="px-3 py-1 rounded-full bg-white/10 backdrop-blur border border-white/15 text-[#F5F1E8] uppercase tracking-wider">
              {book.audience === 'children' ? "Children's Illustrated" : book.audience === 'all_ages' ? 'All Ages' : 'Classic Fiction'}
            </span>
            {book.has_audiobook && (
              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-[#38B884]/20 border border-[#38B884]/40 text-[#66E0AE]">
                <Headphones className="w-3.5 h-3.5" />
                {book.audiobook_duration || 'Audiobook'}
              </span>
            )}
            <span className="px-2.5 py-1 rounded-full bg-white/5 border border-white/10 text-[#C6CBD4]">
              {book.estimated_pages} pp • {book.year}
            </span>
          </div>

          <h1 className="font-serif text-4xl sm:text-5xl lg:text-6xl font-bold tracking-tight text-[#F5F1E8] leading-[1.06] drop-shadow">
            {book.title}
          </h1>

          <p className="text-base sm:text-lg text-[#E5A93C] font-medium">
            by {book.author}
            <span className="text-[#9AA0AC] font-normal">  •  Public Domain  •  Ready to Print &amp; Bind</span>
          </p>

          <p className="max-w-2xl text-sm sm:text-base text-[#D3D7DF] leading-relaxed">
            {book.description}
          </p>

          <div className="flex flex-wrap items-center gap-3 pt-2">
            <button
              onClick={() => onOpenBook(book, 'cover3d')}
              className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-[#E5A93C] hover:bg-[#F0B952] text-[#0B0C10] font-bold text-sm shadow-lg shadow-[#E5A93C]/20 transition transform hover:-translate-y-0.5"
            >
              <Box className="w-4 h-4" />
              3D Cover &amp; Spine (.3mf)
            </button>
            <button
              onClick={() => onOpenBook(book, 'print')}
              className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-[#F5F1E8] hover:bg-white text-[#0B0C10] font-bold text-sm transition"
            >
              <Printer className="w-4 h-4" />
              Print Pages (PDF)
            </button>
            <button
              onClick={() => onOpenBook(book, 'overview')}
              className="inline-flex items-center gap-2 px-5 py-3 rounded-xl bg-white/10 hover:bg-white/15 border border-white/20 text-[#F5F1E8] font-semibold text-sm backdrop-blur transition"
            >
              <BookOpen className="w-4 h-4" />
              Listen &amp; Score Breakdown
            </button>
          </div>
        </div>

        {/* Hero floating book showcase */}
        <div className="hidden lg:flex lg:col-span-5 justify-end">
          <button
            onClick={() => onOpenBook(book, 'cover3d')}
            className="group relative w-[290px] xl:w-[320px] aspect-[7/10.2] rounded-2xl overflow-hidden shadow-2xl border border-white/15 transform rotate-2 hover:rotate-0 hover:scale-[1.03] transition duration-500 focus:outline-none"
          >
            <img
              src={book.cover_url}
              alt={book.title}
              className="w-full h-full object-cover"
            />
            <div className="absolute inset-x-0 bottom-0 p-4 bg-gradient-to-t from-black/90 via-black/40 to-transparent text-left">
              <div className="text-[10px] uppercase tracking-widest text-[#E5A93C] font-bold">
                Click to inspect 3D cover
              </div>
              <div className="flex items-center gap-1.5 mt-1.5">
                {(book.cover_palette || []).map((hex, i) => (
                  <span
                    key={i}
                    className="w-4 h-4 rounded-full border border-white/30"
                    style={{ backgroundColor: hex }}
                    title={`Filament Slot ${i + 1}: ${hex}`}
                  />
                ))}
                <span className="text-[11px] text-[#D3D7DF] ml-1">4-color AMS ready</span>
              </div>
            </div>
          </button>
        </div>
      </div>
    </section>
  );
}
