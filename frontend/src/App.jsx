import React, { useEffect, useState } from 'react';
import { Printer, Box, Headphones, Sparkles, Loader2 } from 'lucide-react';
import { api } from './api';
import Navbar from './components/Navbar';
import Hero from './components/Hero';
import Carousel from './components/Carousel';
import BookCard from './components/BookCard';
import BookModal from './components/BookModal';
import BrandSheet from './components/BrandSheet';
import Logo from './components/Logo';

export default function App() {
  const [config, setConfig] = useState(null);
  const [hero, setHero] = useState(null);
  const [shelves, setShelves] = useState([]);
  const [totalBooks, setTotalBooks] = useState(0);
  const [filteredBooks, setFilteredBooks] = useState(null);
  const [loading, setLoading] = useState(true);
  const [searching, setSearching] = useState(false);

  const [activeTab, setActiveTab] = useState('home');
  const [searchQuery, setSearchQuery] = useState('');
  const [liveSearch, setLiveSearch] = useState(false);

  const [selectedBook, setSelectedBook] = useState(null);
  const [modalTab, setModalTab] = useState('overview');
  const [showBrand, setShowBrand] = useState(false);

  useEffect(() => {
    Promise.all([api.getConfig(), api.getShelves()])
      .then(([cfg, sh]) => {
        setConfig(cfg);
        setHero(sh.hero);
        setShelves(sh.shelves || []);
        setTotalBooks(sh.total_books || 0);
      })
      .finally(() => setLoading(false));
  }, []);

  const runFilter = async (tabVal, qVal, useLive = false) => {
    if (tabVal === 'home' && !qVal.trim()) {
      setFilteredBooks(null);
      return;
    }
    setSearching(true);
    try {
      const audience =
        tabVal === 'picture'
          ? 'picture'
          : tabVal === 'adult'
          ? 'adult'
          : tabVal === 'children'
          ? 'children'
          : 'all';
      let list = await api.searchBooks({ q: qVal.trim(), audience, live: useLive });
      if (tabVal === 'audiobooks') {
        list = list.filter((b) => b.has_audiobook);
      }
      setFilteredBooks(list);
    } finally {
      setSearching(false);
    }
  };

  useEffect(() => {
    const timer = setTimeout(() => {
      runFilter(activeTab, searchQuery, false);
    }, 180);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeTab, searchQuery]);

  const handleOpenBook = (book, initialTab = 'overview') => {
    setSelectedBook(book);
    setModalTab(initialTab);
  };

  const handleCoverGenerated = (bookId, newCoverUrl) => {
    if (!newCoverUrl) return;
    const patch = (b) => (b && b.id === bookId ? { ...b, cover_url: newCoverUrl } : b);
    setHero((h) => patch(h));
    setShelves((prev) => prev.map((s) => ({ ...s, books: (s.books || []).map(patch) })));
    setFilteredBooks((prev) => (prev ? prev.map(patch) : prev));
    setSelectedBook((prev) => patch(prev));
  };

  return (
    <div className="min-h-screen bg-[#0B0C10] text-[#F5F1E8] flex flex-col">
      <Navbar
        activeTab={activeTab}
        onTabChange={(t) => {
          setActiveTab(t);
          window.scrollTo({ top: 0, behavior: 'smooth' });
        }}
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        onSearchSubmit={() => runFilter(activeTab, searchQuery, liveSearch)}
        liveSearch={liveSearch}
        onToggleLiveSearch={() => setLiveSearch((v) => !v)}
        onOpenBrand={() => setShowBrand(true)}
      />

      <main className="flex-1">
        {loading ? (
          <div className="h-[80vh] flex flex-col items-center justify-center gap-3 text-[#9AA0AC]">
            <Loader2 className="w-8 h-8 animate-spin text-[#E5A93C]" />
            <div className="text-sm font-medium">Loading OpenBookBinder Library...</div>
          </div>
        ) : filteredBooks !== null ? (
          <div className="max-w-[1440px] mx-auto px-4 sm:px-8 pt-24 pb-16 space-y-6">
            <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[#272B38] pb-4">
              <div>
                <h1 className="font-serif text-3xl font-bold">
                  {searchQuery
                    ? `Results for “${searchQuery}”`
                    : activeTab === 'picture'
                    ? 'Picture Books & Bedtime Stories'
                    : activeTab === 'children'
                    ? "Children's & Family Classics"
                    : activeTab === 'adult'
                    ? 'Adult Classics & Non-Fiction'
                    : 'Free Audiobooks (LibriVox)'}
                </h1>
                <p className="text-sm text-[#9AA0AC] mt-1">
                  {searching
                    ? 'Searching catalog...'
                    : `${filteredBooks.length} shown (from ${totalBooks.toLocaleString()} public-domain titles ranked by OBB popularity)`}
                </p>
              </div>
              {liveSearch && searchQuery && (
                <button
                  onClick={() => runFilter(activeTab, searchQuery, true)}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full bg-[#38B884]/20 border border-[#38B884]/50 text-xs font-bold text-[#66E0AE]"
                >
                  <Sparkles className="w-3.5 h-3.5" /> Search 70,000+ Gutenberg Books
                </button>
              )}
            </div>

            {filteredBooks.length === 0 ? (
              <div className="py-16 text-center text-[#9AA0AC] space-y-2">
                <p className="text-lg text-[#F5F1E8]">No local matches found.</p>
                <p className="text-sm">Toggle “Live Catalog” in the top bar and press Enter to query Project Gutenberg live.</p>
              </div>
            ) : (
              <div className="flex flex-wrap gap-5">
                {filteredBooks.map((book) => (
                  <BookCard key={book.id} book={book} onSelect={(b) => handleOpenBook(b, 'overview')} />
                ))}
              </div>
            )}
          </div>
        ) : (
          <>
            <Hero book={hero} onOpenBook={handleOpenBook} />

            {/* How It Works Strip */}
            <section className="max-w-[1440px] mx-auto px-4 sm:px-8 -mt-4 mb-6 relative z-20">
              <div className="grid sm:grid-cols-3 gap-3 p-4 rounded-2xl bg-[#14161D]/90 backdrop-blur border border-[#272B38] shadow-2xl">
                <div className="flex items-start gap-3">
                  <div className="p-2 rounded-xl bg-[#38B884]/15 text-[#66E0AE]">
                    <Headphones className="w-5 h-5" />
                  </div>
                  <div>
                    <div className="text-sm font-bold text-[#F5F1E8]">1. Browse, Download &amp; Listen</div>
                    <div className="text-xs text-[#9AA0AC]">EPUB, text, HTML &amp; live LibriVox audiobooks ranked by our transparent OBB score.</div>
                  </div>
                </div>
                <div className="flex items-start gap-3">
                  <div className="p-2 rounded-xl bg-[#F5F1E8]/10 text-[#F5F1E8]">
                    <Printer className="w-5 h-5" />
                  </div>
                  <div>
                    <div className="text-sm font-bold text-[#F5F1E8]">2. Print on Any Printer</div>
                    <div className="text-xs text-[#9AA0AC]">Auto-imposed signatures + manual 2-step duplex PDFs + exact spine calculator.</div>
                  </div>
                </div>
                <div className="flex items-start gap-3">
                  <div className="p-2 rounded-xl bg-[#E5A93C]/15 text-[#E5A93C]">
                    <Box className="w-5 h-5" />
                  </div>
                  <div>
                    <div className="text-sm font-bold text-[#F5F1E8]">3. 3D Print Multi-Color Cover</div>
                    <div className="text-xs text-[#9AA0AC]">Bambu AMS / MMU ready .3mf with flush PEI artwork &amp; 1.75 mm filament pin hinges.</div>
                  </div>
                </div>
              </div>
            </section>

            {/* Streaming Carousels */}
            <div className="pb-14 space-y-2">
              {shelves.map((shelf, idx) => (
                <Carousel
                  key={shelf.id}
                  shelf={shelf}
                  showRank={idx === 0}
                  onSelectBook={(b) => handleOpenBook(b, 'overview')}
                />
              ))}
            </div>
          </>
        )}
      </main>

      <footer className="border-t border-[#272B38] bg-[#08090D] py-8 px-4 sm:px-8">
        <div className="max-w-[1440px] mx-auto flex flex-col sm:flex-row items-center justify-between gap-4">
          <Logo compact />
          <div className="text-xs text-[#7B818E] text-center sm:text-right">
            <span className="text-[#C6CBD4] font-semibold">openbookbinder.com</span> — Stream it. Listen. Print it. Bind it in 3D.
            <br />
            Powered by Project Gutenberg, LibriVox &amp; Open Library public-domain catalogs.
          </div>
        </div>
      </footer>

      {selectedBook && (
        <BookModal
          key={selectedBook.id}
          book={selectedBook}
          initialTab={modalTab}
          config={config}
          onCoverGenerated={handleCoverGenerated}
          onClose={() => setSelectedBook(null)}
        />
      )}

      {showBrand && <BrandSheet onClose={() => setShowBrand(false)} />}
    </div>
  );
}
