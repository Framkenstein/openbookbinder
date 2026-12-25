import React, { useEffect, useState } from 'react';
import { Search, Sparkles, X, Palette } from 'lucide-react';
import Logo from './Logo';

const NAV_ITEMS = [
  { id: 'home', label: 'Home' },
  { id: 'picture', label: 'Picture Books' },
  { id: 'children', label: "Children's" },
  { id: 'adult', label: 'Adult Classics' },
  { id: 'audiobooks', label: 'Audiobooks' },
];

export default function Navbar({
  activeTab,
  onTabChange,
  searchQuery,
  onSearchChange,
  onSearchSubmit,
  liveSearch,
  onToggleLiveSearch,
  onOpenBrand,
}) {
  const [scrolled, setScrolled] = useState(false);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 24);
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  return (
    <header
      className={`fixed top-0 inset-x-0 z-40 transition-all duration-300 ${
        scrolled
          ? 'bg-[#0B0C10]/95 backdrop-blur-md border-b border-[#272B38]/80 shadow-xl'
          : 'bg-gradient-to-b from-[#0B0C10]/95 via-[#0B0C10]/60 to-transparent'
      }`}
    >
      <div className="max-w-[1440px] mx-auto px-4 sm:px-8 h-16 flex items-center justify-between gap-4">
        <div className="flex items-center gap-6 lg:gap-8">
          <button
            onClick={() => onTabChange('home')}
            className="focus:outline-none hover:opacity-90 transition"
            aria-label="OpenBookBinder Home"
          >
            <Logo />
          </button>

          <nav className="hidden xl:flex items-center gap-1">
            {NAV_ITEMS.map((item) => {
              const active = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => onTabChange(item.id)}
                  className={`px-3 py-1.5 rounded-full text-sm font-medium transition whitespace-nowrap ${
                    active
                      ? 'text-[#0B0C10] bg-[#E5A93C]'
                      : 'text-[#C6CBD4] hover:text-[#F5F1E8] hover:bg-white/5'
                  }`}
                >
                  {item.label}
                </button>
              );
            })}
          </nav>
        </div>

        <div className="flex items-center gap-2 sm:gap-2.5 shrink-0">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              onSearchSubmit();
            }}
            className="relative flex items-center"
          >
            <Search className="w-4 h-4 text-[#9AA0AC] absolute left-3 pointer-events-none" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder="Search books, authors..."
              className="w-36 sm:w-48 lg:w-56 pl-9 pr-8 py-1.5 rounded-full bg-[#14161D]/90 border border-[#272B38] text-sm text-[#F5F1E8] placeholder-[#7B818E] focus:outline-none focus:border-[#E5A93C] transition"
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => onSearchChange('')}
                className="absolute right-2.5 text-[#9AA0AC] hover:text-white"
                aria-label="Clear search"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </form>

          <button
            type="button"
            onClick={onToggleLiveSearch}
            title="Search Project Gutenberg's live 70,000+ book catalog (Gutendex)"
            className={`hidden sm:inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold border transition ${
              liveSearch
                ? 'border-[#38B884] bg-[#38B884]/15 text-[#66E0AE]'
                : 'border-[#272B38] bg-[#14161D] text-[#9AA0AC] hover:text-[#F5F1E8]'
            }`}
          >
            <Sparkles className="w-3.5 h-3.5" />
            Live Catalog
          </button>

          <button
            type="button"
            onClick={onOpenBrand}
            title="OpenBookBinder Brand Kit"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold border border-[#272B38] bg-[#14161D] text-[#C6CBD4] hover:border-[#E5A93C] hover:text-[#E5A93C] transition"
          >
            <Palette className="w-3.5 h-3.5" />
            <span className="hidden lg:inline">Brand</span>
          </button>
        </div>
      </div>
    </header>
  );
}
