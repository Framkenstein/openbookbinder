import React, { useRef } from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import BookCard from './BookCard';

export default function Carousel({ shelf, onSelectBook, showRank = false }) {
  const scrollerRef = useRef(null);

  const scrollBy = (dir) => {
    if (!scrollerRef.current) return;
    scrollerRef.current.scrollBy({ left: dir * 640, behavior: 'smooth' });
  };

  if (!shelf?.books?.length) return null;

  return (
    <section className="relative py-5">
      <div className="max-w-[1440px] mx-auto px-4 sm:px-8">
        <div className="flex items-end justify-between gap-4 mb-3.5">
          <div>
            <h2 className="font-serif text-xl sm:text-2xl font-bold text-[#F5F1E8] tracking-tight">
              {shelf.title}
            </h2>
            {shelf.subtitle && (
              <p className="text-xs sm:text-sm text-[#9AA0AC] mt-0.5">{shelf.subtitle}</p>
            )}
          </div>
          <div className="hidden sm:flex items-center gap-1.5">
            <button
              onClick={() => scrollBy(-1)}
              className="p-2 rounded-full bg-[#14161D] border border-[#272B38] text-[#C6CBD4] hover:border-[#E5A93C] hover:text-[#E5A93C] transition"
              aria-label="Scroll left"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            <button
              onClick={() => scrollBy(1)}
              className="p-2 rounded-full bg-[#14161D] border border-[#272B38] text-[#C6CBD4] hover:border-[#E5A93C] hover:text-[#E5A93C] transition"
              aria-label="Scroll right"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        </div>

        <div
          ref={scrollerRef}
          className="flex gap-4 overflow-x-auto no-scrollbar pb-3 pt-1"
        >
          {shelf.books.map((book, idx) => (
            <BookCard
              key={`${shelf.id}-${book.id}`}
              book={book}
              rank={showRank ? idx + 1 : undefined}
              onSelect={onSelectBook}
            />
          ))}
        </div>
      </div>
    </section>
  );
}
