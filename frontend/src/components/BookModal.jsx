import React, { useEffect, useState } from 'react';
import {
  X,
  BookOpen,
  Printer,
  Box,
  Headphones,
  Download,
  ExternalLink,
  CheckCircle2,
  AlertTriangle,
  Upload,
  Loader2,
  Play,
  FileText,
  Sparkles,
} from 'lucide-react';
import { api } from '../api';
import CoverPreview3D from './CoverPreview3D';

function ScoreBar({ label, value, max, color = '#E5A93C' }) {
  const pct = Math.min(100, Math.round((value / max) * 100));
  return (
    <div>
      <div className="flex justify-between text-[11px] mb-1">
        <span className="text-[#C6CBD4]">{label}</span>
        <span className="font-mono text-[#F5F1E8]">
          {value.toFixed(1)} <span className="text-[#787F8C]">/ {max}</span>
        </span>
      </div>
      <div className="h-2 rounded-full bg-[#272B38] overflow-hidden">
        <div className="h-full rounded-full transition-all duration-500" style={{ width: `${pct}%`, backgroundColor: color }} />
      </div>
    </div>
  );
}

export default function BookModal({ book, initialTab = 'overview', config, onCoverGenerated, onClose }) {
  const [tab, setTab] = useState(initialTab);

  // Shared print <-> 3D synced book specs
  const [trimId, setTrimId] = useState(
    book.audience === 'children' && book.estimated_pages <= 140 ? 'childrens_square' : 'pocket_a1mini'
  );
  const [paperId, setPaperId] = useState(
    book.has_illustrations ? '32lb_illustrated' : '24lb_premium'
  );
  const [impositionMode, setImpositionMode] = useState('signatures');
  const [duplexMode, setDuplexMode] = useState('manual');
  const [signaturePages, setSignaturePages] = useState(16);
  const [fullBook, setFullBook] = useState(true);
  const [maxPages, setMaxPages] = useState(Math.max(48, Math.round(book.estimated_pages / 4) * 4));
  const [pageCountFor3D, setPageCountFor3D] = useState(Math.max(24, Math.round(book.estimated_pages / 4) * 4));
  const [autoSpineFromBook, setAutoSpineFromBook] = useState(true);
  const [spineSyncInfo, setSpineSyncInfo] = useState(null);
  const [spineInfo, setSpineInfo] = useState(null);

  // Audiobook state
  const [audioData, setAudioData] = useState(null);
  const [audioLoading, setAudioLoading] = useState(false);
  const [activeTrack, setActiveTrack] = useState(null);

  // Print PDF job state
  const [printLoading, setPrintLoading] = useState(false);
  const [printResult, setPrintResult] = useState(null);
  const [printError, setPrintError] = useState('');

  // 3D Cover studio state
  const [printerId, setPrinterId] = useState('bambu_a1_mini');
  const [autoSplitForBed, setAutoSplitForBed] = useState(true);
  const [numColors, setNumColors] = useState(3);
  const [coverMode, setCoverMode] = useState('artwork_framed');
  const [paletteId, setPaletteId] = useState('');
  const [artStyle, setArtStyle] = useState('flush_inlay');
  const [hingeType, setHingeType] = useState('filament_pin');
  const [cornerRadiusMm, setCornerRadiusMm] = useState(5.5);
  const [includeBindingHardware, setIncludeBindingHardware] = useState(true);
  const [includeSpineText, setIncludeSpineText] = useState(true);
  const [spineTitleOverride, setSpineTitleOverride] = useState(book.title);
  const [customFrontUrl, setCustomFrontUrl] = useState(null);
  const [customBackUrl, setCustomBackUrl] = useState(null);
  const [coverLoading, setCoverLoading] = useState(false);
  const [coverResult, setCoverResult] = useState(null);
  const [coverError, setCoverError] = useState('');
  const [dynamicCoverUrl, setDynamicCoverUrl] = useState(book.cover_url);
  const [genCoverState, setGenCoverState] = useState(''); // '' | 'loading' | 'saved' | 'temp'

  const printers = config?.printers || [];
  const papers = config?.papers || [];
  const trims = config?.trims || [];
  const palettes = config?.filament_palettes || {};
  const selectedPrinter = printers.find((p) => p.id === printerId) || {
    bed_x_mm: 180,
    bed_y_mm: 180,
    name: 'Bambu Lab A1 mini',
  };

  // Close on Escape
  useEffect(() => {
    const onKey = (e) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  // Auto-sync real book page count whenever book or trim size changes!
  useEffect(() => {
    if (!autoSpineFromBook) return;
    let active = true;
    api
      .getPageEstimate(book.id, trimId)
      .then((est) => {
        if (!active) return;
        setPageCountFor3D(est.page_count);
        setSpineSyncInfo(est);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [book.id, trimId, autoSpineFromBook]);

  // Live spine calculation synced across Print + 3D tabs!
  useEffect(() => {
    let active = true;
    api
      .calcSpine({
        page_count: pageCountFor3D,
        paper_id: paperId,
        trim_id: trimId,
        binding_mode: impositionMode === 'saddle_stitch' ? 'saddle_stitch' : 'signatures',
        signature_pages: signaturePages,
      })
      .then((res) => {
        if (active) setSpineInfo(res);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [pageCountFor3D, paperId, trimId, impositionMode, signaturePages]);

  // Auto-generate unique bespoke 3-color cover on click when GEMINI_API_KEY is configured!
  useEffect(() => {
    if (!config?.auto_cover_gen) return;
    let active = true;
    setGenCoverState('loading');
    api
      .generateBookCover(book.id)
      .then((res) => {
        if (!active) return;
        if ((res.status === 'generated' || res.status === 'cached') && res.cover_url) {
          setDynamicCoverUrl(res.cover_url);
          if (onCoverGenerated) onCoverGenerated(book.id, res.cover_url);
          setGenCoverState(res.status === 'generated' ? (res.persisted ? 'saved' : 'temp') : '');
        } else {
          setGenCoverState('');
        }
      })
      .catch(() => {
        if (active) setGenCoverState('');
      });
    return () => {
      active = false;
    };
  }, [book.id, config?.auto_cover_gen]);

  // Fetch LibriVox audiobook info lazily on Overview tab
  useEffect(() => {
    if (tab !== 'overview' || audioData !== null || !book.has_audiobook) return;
    setAudioLoading(true);
    api
      .getAudiobook(book.id)
      .then((d) => {
        setAudioData(d);
        if (d.chapters?.length) setActiveTrack(d.chapters[0]);
      })
      .catch(() => setAudioData({ found: false, chapters: [] }))
      .finally(() => setAudioLoading(false));
  }, [tab, book.id, book.has_audiobook, audioData]);

  const handleFileUpload = (file, setter) => {
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => setter(String(reader.result));
    reader.readAsDataURL(file);
  };

  const handleGeneratePrint = async () => {
    setPrintLoading(true);
    setPrintError('');
    try {
      const res = await api.generatePrintBundle({
        book_id: book.id,
        trim_id: trimId,
        paper_id: paperId,
        imposition_mode: impositionMode,
        duplex_mode: duplexMode,
        signature_pages: signaturePages,
        full_book: fullBook,
        max_pages: fullBook ? 1600 : maxPages,
        include_assembly_guide: true,
        include_bleed_marks: true,
      });
      setPrintResult(res);
      // Automatically sync exact printed page count into the 3D cover spine!
      setPageCountFor3D(res.pages_typeset);
    } catch (err) {
      setPrintError(err.message || 'Could not generate PDFs');
    } finally {
      setPrintLoading(false);
    }
  };

  const handleGenerateCover3D = async () => {
    setCoverLoading(true);
    setCoverError('');
    try {
      const res = await api.generateCover3D({
        book_id: book.id,
        trim_id: trimId,
        paper_id: paperId,
        page_count: pageCountFor3D,
        printer_id: printerId,
        num_colors: numColors,
        cover_mode: coverMode,
        palette_id: paletteId || null,
        art_style: artStyle,
        hinge_type: hingeType,
        corner_radius_mm: cornerRadiusMm,
        include_spine_text: includeSpineText,
        include_text_block_lip: true,
        include_binding_hardware: includeBindingHardware,
        auto_spine_from_book: autoSpineFromBook,
        auto_split_for_bed: autoSplitForBed,
        front_cover_data_url: customFrontUrl,
        back_cover_data_url: customBackUrl,
        spine_title_override: spineTitleOverride,
      });
      setCoverResult(res);
    } catch (err) {
      setCoverError(err.message || 'Could not build 3D cover');
    } finally {
      setCoverLoading(false);
    }
  };

  const pop = book.popularity;
  const previewFront =
    coverResult?.preview_front_url ||
    customFrontUrl ||
    `/api/books/${book.id}/cover/front.png?mode=${encodeURIComponent(coverMode)}&colors=${numColors}`;
  const previewBack = coverResult?.preview_back_url || customBackUrl || `/api/books/${book.id}/cover/back.png`;
  const previewSpine = coverResult?.preview_spine_url || `/api/books/${book.id}/cover/spine.png?v=2`;
  const activePrimaryHex = coverResult?.palette_hex?.[0] || (paletteId && palettes[paletteId]?.[0]?.hex) || book.cover_palette?.[0] || '#182438';
  const willAutoSplit = Boolean(
    autoSplitForBed && spineInfo && spineInfo.cover_height_mm > selectedPrinter.bed_y_mm - 6
  );
  const isSmallBed = selectedPrinter.bed_x_mm <= 185;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-2 sm:p-5 bg-black/82 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="w-full max-w-5xl max-h-[94vh] flex flex-col rounded-2xl bg-[#14161D] border border-[#272B38] shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header Banner */}
        <div className="relative px-5 sm:px-7 py-5 bg-[#0B0C10] border-b border-[#272B38] flex items-start justify-between gap-4 shrink-0">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2 text-[11px] font-semibold mb-1.5">
              <span className="px-2.5 py-0.5 rounded-full bg-[#E5A93C] text-[#0B0C10]">
                OBB Score {pop.total_score} • {pop.rank_tier}
              </span>
              <span className="px-2 py-0.5 rounded-full bg-white/10 text-[#F5F1E8] uppercase">
                {book.audience.replace('_', ' ')}
              </span>
              {spineInfo && (
                <span className="px-2 py-0.5 rounded-full bg-[#38B884]/15 border border-[#38B884]/35 text-[#66E0AE]">
                  Spine {spineInfo.outer_spine_width_mm.toFixed(1)} mm • {spineInfo.cover_width_mm.toFixed(0)}×{spineInfo.cover_height_mm.toFixed(0)} mm
                </span>
              )}
            </div>
            <h2 className="font-serif text-2xl sm:text-3xl font-bold text-[#F5F1E8] truncate">
              {book.title}
            </h2>
            <p className="text-sm text-[#9AA0AC]">
              by <span className="text-[#E5A93C]">{book.author}</span>
              {book.year ? ` • ${book.year < 0 ? `${Math.abs(book.year)} BCE` : book.year}` : ''} • {book.genres.join(' / ')}
            </p>
          </div>
          <button
            onClick={onClose}
            className="p-2 rounded-full bg-[#1C1F29] text-[#C6CBD4] hover:text-white shrink-0"
            aria-label="Close book details"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Mode Tabs */}
        <div className="px-5 sm:px-7 bg-[#101218] border-b border-[#272B38] flex gap-1.5 overflow-x-auto no-scrollbar shrink-0">
          {[
            { id: 'overview', label: 'Overview & Audiobook', icon: BookOpen },
            { id: 'print', label: 'Print Book (Any Printer PDF)', icon: Printer },
            { id: 'cover3d', label: '3D Cover & Spine (.3mf)', icon: Box },
          ].map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              onClick={() => setTab(id)}
              className={`inline-flex items-center gap-2 px-4 py-3.5 text-sm font-semibold border-b-2 transition whitespace-nowrap ${
                tab === id
                  ? 'border-[#E5A93C] text-[#E5A93C]'
                  : 'border-transparent text-[#9AA0AC] hover:text-[#F5F1E8]'
              }`}
            >
              <Icon className="w-4 h-4" />
              {label}
            </button>
          ))}
        </div>

        {/* Scrollable Content */}
        <div className="flex-1 overflow-y-auto p-5 sm:p-7 space-y-6">
          {/* TAB 1: OVERVIEW & AUDIO */}
          {tab === 'overview' && (
            <div className="grid md:grid-cols-12 gap-6">
              <div className="md:col-span-4 space-y-3">
                <div className="relative rounded-xl overflow-hidden border border-[#272B38] shadow-xl">
                  <img src={dynamicCoverUrl || book.cover_url} alt={book.title} className="w-full object-cover transition-opacity duration-500" />
                  {genCoverState === 'loading' && (
                    <div className="absolute bottom-2 inset-x-2 px-2.5 py-1.5 rounded-lg bg-black/80 backdrop-blur border border-[#E5A93C]/50 text-[10px] font-semibold text-[#E5A93C] flex items-center justify-center gap-1.5">
                      <Loader2 className="w-3 h-3 animate-spin" /> Generating unique 3-color cover...
                    </div>
                  )}
                  {genCoverState === 'saved' && (
                    <div className="absolute bottom-2 inset-x-2 px-2.5 py-1 rounded-lg bg-[#38B884]/90 text-[10px] font-bold text-[#0B0C10] text-center">
                      Custom cover saved permanently!
                    </div>
                  )}
                  {genCoverState === 'temp' && (
                    <div className="absolute bottom-2 inset-x-2 px-2.5 py-1 rounded-lg bg-[#E5A93C]/90 text-[10px] font-bold text-[#0B0C10] text-center">
                      Generated (add GITHUB_COVERS_TOKEN to persist)
                    </div>
                  )}
                </div>
                {book.back_blurb && (
                  <div className="p-3 rounded-xl bg-[#0B0C10] border border-[#272B38] text-xs italic font-serif text-[#E5DEC9] leading-relaxed">
                    <div className="text-[9px] not-italic font-sans font-bold uppercase tracking-widest text-[#E5A93C] mb-1">
                      Back Cover Quote
                    </div>
                    “{book.back_blurb}”
                  </div>
                )}
                <div className="grid grid-cols-2 gap-2">
                  <button
                    onClick={() => setTab('print')}
                    className="inline-flex items-center justify-center gap-1.5 py-2.5 rounded-xl bg-[#F5F1E8] text-[#0B0C10] text-xs font-bold hover:bg-white transition"
                  >
                    <Printer className="w-3.5 h-3.5" /> Print PDF
                  </button>
                  <button
                    onClick={() => setTab('cover3d')}
                    className="inline-flex items-center justify-center gap-1.5 py-2.5 rounded-xl bg-[#E5A93C] text-[#0B0C10] text-xs font-bold hover:bg-[#F0B952] transition"
                  >
                    <Box className="w-3.5 h-3.5" /> 3D Cover
                  </button>
                </div>
              </div>

              <div className="md:col-span-8 space-y-5">
                <p className="text-sm sm:text-base text-[#D7DBE3] leading-relaxed">{book.description}</p>

                {/* Digital Downloads */}
                <div className="p-4 rounded-xl bg-[#0B0C10] border border-[#272B38] space-y-3">
                  <h3 className="text-xs uppercase tracking-widest text-[#9AA0AC] font-bold">
                    Direct Digital Downloads (Free Public Domain)
                  </h3>
                  <div className="flex flex-wrap gap-2">
                    {book.formats?.epub && (
                      <a
                        href={book.formats.epub}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#1C1F29] hover:bg-[#272B38] border border-[#2E3342] text-xs font-semibold text-[#F5F1E8]"
                      >
                        <Download className="w-3.5 h-3.5 text-[#E5A93C]" /> EPUB eBook
                      </a>
                    )}
                    {book.formats?.txt && (
                      <a
                        href={book.formats.txt}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#1C1F29] hover:bg-[#272B38] border border-[#2E3342] text-xs font-semibold text-[#F5F1E8]"
                      >
                        <FileText className="w-3.5 h-3.5 text-[#66E0AE]" /> Plain Text
                      </a>
                    )}
                    {book.formats?.html && (
                      <a
                        href={book.formats.html}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#1C1F29] hover:bg-[#272B38] border border-[#2E3342] text-xs font-semibold text-[#F5F1E8]"
                      >
                        <ExternalLink className="w-3.5 h-3.5 text-[#9AA0AC]" /> Read Online (HTML)
                      </a>
                    )}
                    <button
                      onClick={() => setTab('print')}
                      className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#E5A93C]/15 border border-[#E5A93C]/50 text-xs font-semibold text-[#E5A93C]"
                    >
                      <Printer className="w-3.5 h-3.5" /> Printable Book PDF
                    </button>
                  </div>
                </div>

                {/* Audiobook Player (LibriVox) */}
                <div className="p-4 rounded-xl bg-[#0B0C10] border border-[#272B38] space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-xs uppercase tracking-widest text-[#66E0AE] font-bold flex items-center gap-1.5">
                      <Headphones className="w-4 h-4" /> Free Audiobook Stream (LibriVox)
                    </h3>
                    {audioData?.zip_url && (
                      <a
                        href={audioData.zip_url}
                        target="_blank"
                        rel="noreferrer"
                        className="text-[11px] font-semibold text-[#E5A93C] hover:underline flex items-center gap-1"
                      >
                        <Download className="w-3 h-3" /> Download MP3 ZIP
                      </a>
                    )}
                  </div>

                  {audioLoading ? (
                    <div className="flex items-center gap-2 text-xs text-[#9AA0AC] py-2">
                      <Loader2 className="w-4 h-4 animate-spin text-[#E5A93C]" /> Looking up live LibriVox chapter streams...
                    </div>
                  ) : audioData?.found && activeTrack ? (
                    <div className="space-y-3">
                      <div className="text-xs text-[#F5F1E8] font-medium">
                        Now playing: <span className="text-[#E5A93C]">{activeTrack.title}</span>
                        {audioData.duration && <span className="text-[#787F8C]"> • Full length {audioData.duration}</span>}
                      </div>
                      <audio controls src={activeTrack.mp3_url} className="w-full h-10" />
                      <div className="max-h-36 overflow-y-auto grid sm:grid-cols-2 gap-1.5 pr-1">
                        {audioData.chapters.map((ch) => (
                          <button
                            key={ch.index}
                            onClick={() => setActiveTrack(ch)}
                            className={`flex items-center gap-2 px-2.5 py-1.5 rounded-lg text-left text-[11px] transition ${
                              activeTrack?.index === ch.index
                                ? 'bg-[#E5A93C]/20 border border-[#E5A93C]/60 text-[#F5F1E8]'
                                : 'bg-[#14161D] border border-transparent text-[#9AA0AC] hover:text-white'
                            }`}
                          >
                            <Play className="w-3 h-3 shrink-0" />
                            <span className="truncate flex-1">{ch.title}</span>
                            <span className="text-[10px] text-[#787F8C] shrink-0">{ch.duration}</span>
                          </button>
                        ))}
                      </div>
                    </div>
                  ) : (
                    <p className="text-xs text-[#9AA0AC]">
                      {book.has_audiobook
                        ? `LibriVox audiobook listing unavailable right now (offline or rate-limited). Est. duration: ${book.audiobook_duration || 'Available online'}.`
                        : 'No public-domain LibriVox audio matched yet.'}
                    </p>
                  )}
                </div>

                {/* Transparent OBB Popularity Algorithm Breakdown */}
                <div className="p-4 rounded-xl bg-[#0B0C10] border border-[#272B38] space-y-3">
                  <div className="flex items-center justify-between">
                    <h3 className="text-xs uppercase tracking-widest text-[#E5A93C] font-bold flex items-center gap-1.5">
                      <Sparkles className="w-3.5 h-3.5" /> OBB Popularity Algorithm Breakdown
                    </h3>
                    <span className="text-sm font-bold text-[#F5F1E8]">{pop.total_score} / 100</span>
                  </div>
                  <div className="grid sm:grid-cols-2 gap-3.5">
                    <ScoreBar label={`Gutenberg Downloads (~${(pop.estimated_downloads / 1000).toFixed(0)}k)`} value={pop.downloads_score} max={45} color="#E5A93C" />
                    <ScoreBar label={`Open Library Demand (~${(pop.openlibrary_want_to_read / 1000).toFixed(0)}k)`} value={pop.rating_signal_score} max={30} color="#6CA0B8" />
                    <ScoreBar label="LibriVox Audiobook Bonus" value={pop.audiobook_bonus} max={10} color="#38B884" />
                    <ScoreBar label="Illustrated Edition Bonus" value={pop.illustrated_bonus} max={7} color="#E06A5E" />
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* TAB 2: UNIVERSAL BOOK-TO-PRINT PDF ENGINE */}
          {tab === 'print' && (
            <div className="grid lg:grid-cols-12 gap-6">
              <div className="lg:col-span-7 space-y-4">
                <div className="p-4 rounded-xl bg-[#0B0C10] border border-[#272B38] space-y-4">
                  <h3 className="font-serif text-lg font-bold text-[#F5F1E8]">
                    Universal Home-Printer Setup
                  </h3>

                  <div className="grid sm:grid-cols-2 gap-3">
                    <label className="block space-y-1">
                      <span className="text-xs font-semibold text-[#9AA0AC]">Book Trim Size</span>
                      <select
                        value={trimId}
                        onChange={(e) => setTrimId(e.target.value)}
                        className="w-full px-3 py-2 rounded-lg bg-[#14161D] border border-[#272B38] text-sm text-[#F5F1E8]"
                      >
                        {trims.map((t) => (
                          <option key={t.id} value={t.id}>
                            {t.label}
                          </option>
                        ))}
                      </select>
                    </label>

                    <label className="block space-y-1">
                      <span className="text-xs font-semibold text-[#9AA0AC]">Paper Stock</span>
                      <select
                        value={paperId}
                        onChange={(e) => setPaperId(e.target.value)}
                        className="w-full px-3 py-2 rounded-lg bg-[#14161D] border border-[#272B38] text-sm text-[#F5F1E8]"
                      >
                        {papers.map((p) => (
                          <option key={p.id} value={p.id}>
                            {p.label} — {p.recommended_for}
                          </option>
                        ))}
                      </select>
                    </label>

                    <label className="block space-y-1">
                      <span className="text-xs font-semibold text-[#9AA0AC]">Binding Imposition</span>
                      <select
                        value={impositionMode}
                        onChange={(e) => setImpositionMode(e.target.value)}
                        className="w-full px-3 py-2 rounded-lg bg-[#14161D] border border-[#272B38] text-sm text-[#F5F1E8]"
                      >
                        <option value="signatures">Signatures (Real hardcover binding — lies flat)</option>
                        <option value="saddle_stitch">Saddle-Stitch Booklet (single center fold)</option>
                      </select>
                    </label>

                    <label className="block space-y-1">
                      <span className="text-xs font-semibold text-[#9AA0AC]">Printer Duplex Support</span>
                      <select
                        value={duplexMode}
                        onChange={(e) => setDuplexMode(e.target.value)}
                        className="w-full px-3 py-2 rounded-lg bg-[#14161D] border border-[#272B38] text-sm text-[#F5F1E8]"
                      >
                        <option value="manual">Manual Duplex (Works on ANY home printer!)</option>
                        <option value="auto">Auto-Duplex (Flip on Short Edge)</option>
                      </select>
                    </label>
                  </div>

                  <div className="space-y-3 pt-1">
                    <label className="flex items-center gap-2 text-xs text-[#66E0AE] font-semibold cursor-pointer">
                      <input
                        type="checkbox"
                        checked={fullBook}
                        onChange={(e) => setFullBook(e.target.checked)}
                        className="accent-[#38B884]"
                      />
                      Print Complete Full Book (all chapters — 4 book pages per folded sheet)
                    </label>
                    <div className="grid sm:grid-cols-2 gap-4">
                      {!fullBook && (
                        <label className="block space-y-1.5">
                          <div className="flex justify-between text-xs">
                            <span className="font-semibold text-[#9AA0AC]">Excerpt Limit</span>
                            <span className="font-mono text-[#E5A93C]">{maxPages} pp ({Math.ceil(maxPages / 4)} sheets/side)</span>
                          </div>
                          <input
                            type="range"
                            min={16}
                            max={800}
                            step={8}
                            value={maxPages}
                            onChange={(e) => {
                              const v = Number(e.target.value);
                              setMaxPages(v);
                              setPageCountFor3D(v);
                            }}
                            className="w-full obb-slider"
                          />
                        </label>
                      )}

                      {impositionMode === 'signatures' && (
                        <label className="block space-y-1.5">
                          <span className="text-xs font-semibold text-[#9AA0AC]">Signature Size</span>
                          <div className="flex gap-2">
                            {[8, 16, 32].map((sz) => (
                              <button
                                key={sz}
                                type="button"
                                onClick={() => setSignaturePages(sz)}
                                className={`flex-1 py-1.5 rounded-lg text-xs font-bold border transition ${
                                  signaturePages === sz
                                    ? 'bg-[#E5A93C] border-[#E5A93C] text-[#0B0C10]'
                                    : 'bg-[#14161D] border-[#272B38] text-[#C6CBD4]'
                                }`}
                              >
                                {sz} pp
                              </button>
                            ))}
                          </div>
                        </label>
                      )}
                    </div>
                  </div>

                  <button
                    onClick={handleGeneratePrint}
                    disabled={printLoading}
                    className="w-full inline-flex items-center justify-center gap-2 py-3 rounded-xl bg-[#F5F1E8] hover:bg-white disabled:opacity-60 text-[#0B0C10] font-bold text-sm transition"
                  >
                    {printLoading ? (
                      <>
                        <Loader2 className="w-4 h-4 animate-spin" /> Typesetting Book &amp; Generating PDFs...
                      </>
                    ) : (
                      <>
                        <Printer className="w-4 h-4" /> Generate Print-Ready PDF Bundle + Assembly Guide
                      </>
                    )}
                  </button>

                  {printError && <div className="text-xs text-[#E06A5E]">{printError}</div>}
                </div>

                {/* Download Results */}
                {printResult && (
                  <div className="p-4 rounded-xl bg-[#38B884]/10 border border-[#38B884]/40 space-y-3">
                    <div className="flex items-center gap-2 text-[#66E0AE] text-sm font-bold">
                      <CheckCircle2 className="w-4 h-4" />
                      Ready! {printResult.pages_typeset} book pages ({Math.ceil(printResult.pages_typeset / 4)} sheets per side • spine auto-synced!)
                      {printResult.is_sample_excerpt && (
                        <span className="text-[10px] font-semibold px-2 py-0.5 rounded bg-[#E5A93C]/20 text-[#E5A93C]">
                          Offline Demo Excerpt
                        </span>
                      )}
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {Object.entries(printResult.files).map(([key, url]) => (
                        <a
                          key={key}
                          href={url}
                          download
                          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#0B0C10] border border-[#38B884]/40 hover:border-[#E5A93C] text-xs font-semibold text-[#F5F1E8]"
                        >
                          <Download className="w-3.5 h-3.5 text-[#E5A93C]" />
                          {key.replace(/_/g, ' ').toUpperCase()}
                        </a>
                      ))}
                    </div>
                    <ul className="space-y-1 text-xs text-[#D3D7DF] pt-1">
                      {printResult.duplex_instructions.map((ln, i) => (
                        <li key={i}>• {ln}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>

              {/* Right Column: Live Spine Calculator Sync */}
              <div className="lg:col-span-5 space-y-4">
                <div className="p-4 rounded-xl bg-[#0B0C10] border border-[#272B38] space-y-3">
                  <h3 className="text-xs uppercase tracking-widest text-[#E5A93C] font-bold">
                    Exact Spine Thickness (Synced to 3D Cover)
                  </h3>
                  {spineInfo ? (
                    <>
                      <div className="grid grid-cols-2 gap-2.5 text-xs">
                        <div className="p-3 rounded-lg bg-[#14161D] border border-[#272B38]">
                          <div className="text-[#9AA0AC] text-[10px]">Folded Sheets</div>
                          <div className="text-lg font-bold text-[#F5F1E8]">{spineInfo.sheets_total} sheets</div>
                        </div>
                        <div className="p-3 rounded-lg bg-[#14161D] border border-[#272B38]">
                          <div className="text-[#9AA0AC] text-[10px]">Text Block Thick.</div>
                          <div className="text-lg font-bold text-[#F5F1E8]">{spineInfo.text_block_thickness_mm.toFixed(2)} mm</div>
                        </div>
                        <div className="p-3 rounded-lg bg-[#14161D] border border-[#E5A93C]/40">
                          <div className="text-[#E5A93C] text-[10px] font-semibold">3D Spine Outer</div>
                          <div className="text-lg font-bold text-[#E5A93C]">{spineInfo.outer_spine_width_mm.toFixed(1)} mm</div>
                        </div>
                        <div className="p-3 rounded-lg bg-[#14161D] border border-[#272B38]">
                          <div className="text-[#9AA0AC] text-[10px]">Cover Board Size</div>
                          <div className="text-sm font-bold text-[#F5F1E8]">{spineInfo.cover_width_mm.toFixed(0)} × {spineInfo.cover_height_mm.toFixed(0)} mm</div>
                        </div>
                      </div>
                      <div className="space-y-1.5 text-[11px] text-[#C6CBD4]">
                        {spineInfo.notes.map((n, i) => (
                          <div key={i} className="flex items-start gap-1.5">
                            {n.includes('exceeds') ? (
                              <AlertTriangle className="w-3.5 h-3.5 text-[#E06A5E] shrink-0 mt-0.5" />
                            ) : (
                              <CheckCircle2 className="w-3.5 h-3.5 text-[#38B884] shrink-0 mt-0.5" />
                            )}
                            <span>{n}</span>
                          </div>
                        ))}
                      </div>
                      <button
                        onClick={() => setTab('cover3d')}
                        className="w-full py-2.5 rounded-lg bg-[#E5A93C]/15 border border-[#E5A93C]/50 text-[#E5A93C] text-xs font-bold hover:bg-[#E5A93C]/25 transition"
                      >
                        Send Exact Dimensions to 3D Cover Studio →
                      </button>
                    </>
                  ) : (
                    <div className="text-xs text-[#9AA0AC]">Calculating spine...</div>
                  )}
                </div>
              </div>
            </div>
          )}

          {/* TAB 3: 3D MULTI-COLOR COVER & SPINE STUDIO */}
          {tab === 'cover3d' && (
            <div className="grid lg:grid-cols-12 gap-6">
              {/* Left: Live Interactive 3D Viewer */}
              <div className="lg:col-span-6 space-y-3">
                <CoverPreview3D
                  frontUrl={previewFront}
                  backUrl={previewBack}
                  spineUrl={previewSpine}
                  coverWidthMm={spineInfo?.cover_width_mm || 108}
                  coverHeightMm={spineInfo?.cover_height_mm || 161}
                  spineWidthMm={spineInfo?.outer_spine_width_mm || 16}
                  bedXMm={selectedPrinter.bed_x_mm}
                  bedYMm={selectedPrinter.bed_y_mm}
                  primaryHex={activePrimaryHex}
                  hingeType={hingeType}
                  isAutoSplit={willAutoSplit}
                />

                {coverResult && (
                  <div className="grid grid-cols-3 gap-2 text-center">
                    {[
                      { label: 'Front (Quantized)', url: coverResult.preview_front_url },
                      { label: 'Spine', url: coverResult.preview_spine_url },
                      { label: 'Back (Quantized)', url: coverResult.preview_back_url },
                    ].map((p) => (
                      <div key={p.label} className="p-2 rounded-lg bg-[#0B0C10] border border-[#272B38]">
                        <img src={p.url} alt={p.label} className="h-24 mx-auto object-contain rounded" />
                        <div className="text-[10px] text-[#9AA0AC] mt-1">{p.label}</div>
                      </div>
                    ))}
                  </div>
                )}

                {coverResult && (
                  <div className="p-4 rounded-xl bg-[#38B884]/10 border border-[#38B884]/40 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-1.5 text-[#66E0AE] text-sm font-bold">
                        <CheckCircle2 className="w-4 h-4" />
                        {coverResult.bed_check.status}
                      </div>
                      <span className="text-[11px] font-mono text-[#F5F1E8]">
                        ~{coverResult.estimated_filament_g}g PLA • ~{coverResult.estimated_print_hours}h
                      </span>
                    </div>

                    <div className="flex flex-wrap gap-1.5">
                      {coverResult.palette_hex.map((hex, i) => (
                        <span
                          key={i}
                          className="inline-flex items-center gap-1.5 px-2 py-1 rounded-md bg-[#0B0C10] border border-[#272B38] text-[10px] text-[#F5F1E8]"
                        >
                          <span className="w-3 h-3 rounded-full border border-white/25" style={{ backgroundColor: hex }} />
                          Slot {i + 1}: {coverResult.palette_names[i]}
                        </span>
                      ))}
                      {coverResult.binding_hardware?.enabled && (
                        <span className="inline-flex items-center gap-1.5 px-2 py-1 rounded-md bg-[#38B884]/15 border border-[#38B884]/40 text-[10px] font-semibold text-[#66E0AE]">
                          Drill Jig + Inner Spine ({coverResult.binding_hardware.row_count || 1} rows × {coverResult.binding_hardware.hole_count} = {coverResult.binding_hardware.total_holes || coverResult.binding_hardware.hole_count} holes • {coverResult.binding_hardware.part_names?.length || 2} hw plates)
                        </span>
                      )}
                    </div>

                    <div className="flex flex-wrap gap-2">
                      <a
                        href={coverResult.threemf_url}
                        download
                        className="flex-1 min-w-[180px] inline-flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl bg-[#E5A93C] hover:bg-[#F0B952] text-[#0B0C10] font-bold text-xs transition"
                      >
                        <Download className="w-4 h-4" /> Download Bambu .3mf
                      </a>
                      <a
                        href={coverResult.bundle_zip_url}
                        download
                        className="inline-flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl bg-[#0B0C10] border border-[#272B38] hover:border-[#E5A93C] text-[#F5F1E8] font-semibold text-xs transition"
                      >
                        <Download className="w-4 h-4" /> STLs + README ZIP
                      </a>
                    </div>

                    <ul className="space-y-1 text-[11px] text-[#D3D7DF]">
                      {coverResult.assembly_tips.map((t, i) => (
                        <li key={i}>• {t}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>

              {/* Right: Multi-Color Hardware & Artwork Studio */}
              <div className="lg:col-span-6 space-y-4">
                <div className="p-4 rounded-xl bg-[#0B0C10] border border-[#272B38] space-y-4">
                  <h3 className="font-serif text-lg font-bold text-[#F5F1E8]">
                    Multi-Color 3D Cover Builder
                  </h3>

                  {/* Quick Small vs Large Printer Switch */}
                  <div className="space-y-2 p-3 rounded-xl bg-[#14161D] border border-[#272B38]">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[11px] uppercase tracking-wider font-bold text-[#9AA0AC]">
                        Printer Bed Size
                      </span>
                      <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${
                        willAutoSplit
                          ? 'bg-[#E5A93C]/20 text-[#E5A93C]'
                          : 'bg-[#38B884]/20 text-[#66E0AE]'
                      }`}>
                        {willAutoSplit ? 'Auto-Split: 6 Dovetail Halves' : 'Uncut: 3 Full Parts'}
                      </span>
                    </div>
                    <div className="grid grid-cols-2 gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          setPrinterId('bambu_a1_mini');
                          setAutoSplitForBed(true);
                        }}
                        className={`py-2 px-3 rounded-lg text-xs font-bold border transition text-left ${
                          isSmallBed
                            ? 'bg-[#E5A93C] border-[#E5A93C] text-[#0B0C10]'
                            : 'bg-[#0B0C10] border-[#272B38] text-[#C6CBD4] hover:border-[#E5A93C]'
                        }`}
                      >
                        <div>Small (A1 mini)</div>
                        <div className={`text-[10px] font-normal ${isSmallBed ? 'text-[#0B0C10]/80' : 'text-[#787F8C]'}`}>
                          180×180 mm • Auto-dovetails tall books
                        </div>
                      </button>
                      <button
                        type="button"
                        onClick={() => setPrinterId('bambu_a1_p1s_x1c')}
                        className={`py-2 px-3 rounded-lg text-xs font-bold border transition text-left ${
                          !isSmallBed
                            ? 'bg-[#E5A93C] border-[#E5A93C] text-[#0B0C10]'
                            : 'bg-[#0B0C10] border-[#272B38] text-[#C6CBD4] hover:border-[#E5A93C]'
                        }`}
                      >
                        <div>Large (A1 / P1S / X1C+)</div>
                        <div className={`text-[10px] font-normal ${!isSmallBed ? 'text-[#0B0C10]/80' : 'text-[#787F8C]'}`}>
                          256×256 mm+ • Full uncut covers
                        </div>
                      </button>
                    </div>
                    <label className="flex items-center gap-2 text-[11px] text-[#C6CBD4] pt-0.5 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={autoSplitForBed}
                        onChange={(e) => setAutoSplitForBed(e.target.checked)}
                        className="accent-[#E5A93C]"
                      />
                      Auto-cut tall normal-size books (Digest / A5) with hidden dovetail joints so they fit small beds
                    </label>
                    <label className="flex items-center gap-2 text-[11px] text-[#66E0AE] pt-0.5 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={includeBindingHardware}
                        onChange={(e) => setIncludeBindingHardware(e.target.checked)}
                        className="accent-[#38B884]"
                      />
                      Include 90° V-Cradle Center-Fold Jig &amp; Multi-Row Inner Spine (no-glue lie-flat sewn pamphlets)
                    </label>
                  </div>

                  <div className="grid sm:grid-cols-2 gap-3">
                    <label className="block space-y-1">
                      <span className="text-xs font-semibold text-[#9AA0AC]">Target 3D Printer</span>
                      <select
                        value={printerId}
                        onChange={(e) => setPrinterId(e.target.value)}
                        className="w-full px-3 py-2 rounded-lg bg-[#14161D] border border-[#272B38] text-sm text-[#F5F1E8]"
                      >
                        {printers.map((p) => (
                          <option key={p.id} value={p.id}>
                            {p.name} ({p.bed_x_mm}×{p.bed_y_mm} mm)
                          </option>
                        ))}
                      </select>
                    </label>

                    <label className="block space-y-1">
                      <span className="text-xs font-semibold text-[#9AA0AC]">Book Trim (Auto-Sized)</span>
                      <select
                        value={trimId}
                        onChange={(e) => setTrimId(e.target.value)}
                        className="w-full px-3 py-2 rounded-lg bg-[#14161D] border border-[#272B38] text-sm text-[#F5F1E8]"
                      >
                        {trims.map((t) => (
                          <option key={t.id} value={t.id}>
                            {t.label}
                          </option>
                        ))}
                      </select>
                    </label>

                    <label className="block space-y-1">
                      <span className="text-xs font-semibold text-[#9AA0AC]">Print Finish / Art Mode</span>
                      <select
                        value={artStyle}
                        onChange={(e) => setArtStyle(e.target.value)}
                        className="w-full px-3 py-2 rounded-lg bg-[#14161D] border border-[#272B38] text-sm text-[#F5F1E8]"
                      >
                        <option value="flush_inlay">Flush Face-Down Inlay (Smooth PEI — Recommended)</option>
                        <option value="raised_relief">Top-Facing Raised Relief (Tactile Emboss)</option>
                      </select>
                    </label>

                    <label className="block space-y-1">
                      <span className="text-xs font-semibold text-[#9AA0AC]">Spine Hinge Mechanism</span>
                      <select
                        value={hingeType}
                        onChange={(e) => setHingeType(e.target.value)}
                        className="w-full px-3 py-2 rounded-lg bg-[#14161D] border border-[#272B38] text-sm text-[#F5F1E8]"
                      >
                        <option value="filament_pin">1.75 mm Filament Pin Knuckle (Ø2.7 mm Easy-Slide Bore)</option>
                        <option value="living_flex">Living Flex Hinge Tabs (TPU / thin PETG)</option>
                        <option value="glue_flat">Flat Boards (Cloth / Leather Glue-On Spine)</option>
                      </select>
                    </label>
                  </div>

                  {/* Cover Artwork Style (Real Public-Domain Art Simplified for 2–4 Color 3D Printing!) */}
                  <div className="space-y-2 p-3 rounded-xl bg-[#14161D] border border-[#272B38]">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[11px] uppercase tracking-wider font-bold text-[#9AA0AC]">
                        Cover Artwork Style
                      </span>
                      <div className="flex gap-1">
                        {[
                          { n: 2, label: '2-Color' },
                          { n: 3, label: '3-Color' },
                          { n: 4, label: '4-Color' },
                        ].map((p) => (
                          <button
                            key={p.n}
                            type="button"
                            onClick={() => {
                              setNumColors(p.n);
                              setCoverResult(null);
                            }}
                            className={`px-2 py-0.5 rounded-full text-[10px] font-bold border transition ${
                              numColors === p.n
                                ? 'bg-[#E5A93C] border-[#E5A93C] text-[#0B0C10]'
                                : 'bg-[#0B0C10] border-[#272B38] text-[#C6CBD4] hover:border-[#E5A93C]'
                            }`}
                          >
                            {p.label}
                          </button>
                        ))}
                      </div>
                    </div>
                    <div className="grid grid-cols-3 gap-2">
                      {[
                        { id: 'artwork_framed', title: 'Vintage Art', sub: 'Framed real cover' },
                        { id: 'artwork_fullbleed', title: 'Full-Bleed', sub: 'Edge-to-edge woodcut' },
                        { id: 'geometric', title: 'Clean Crest', sub: 'Minimalist motif' },
                      ].map((m) => (
                        <button
                          key={m.id}
                          type="button"
                          onClick={() => {
                            setCoverMode(m.id);
                            setCoverResult(null);
                          }}
                          className={`py-2 px-2.5 rounded-lg border text-left transition ${
                            coverMode === m.id
                              ? 'bg-[#E5A93C] border-[#E5A93C] text-[#0B0C10]'
                              : 'bg-[#0B0C10] border-[#272B38] text-[#C6CBD4] hover:border-[#E5A93C]'
                          }`}
                        >
                          <div className="text-xs font-bold">{m.title}</div>
                          <div className={`text-[9px] ${coverMode === m.id ? 'text-[#0B0C10]/80' : 'text-[#787F8C]'}`}>
                            {m.sub}
                          </div>
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* Outer corner rounding slider (heirloom feel!) */}
                  <div className="p-3 rounded-xl bg-[#14161D] border border-[#272B38] space-y-1.5">
                    <div className="flex justify-between items-center text-xs">
                      <span className="font-semibold text-[#9AA0AC]">Outer Corner Rounding</span>
                      <span className="font-mono text-[#E5A93C]">
                        {cornerRadiusMm === 0 ? 'Sharp (0 mm)' : `${cornerRadiusMm.toFixed(1)} mm`}
                      </span>
                    </div>
                    <input
                      type="range"
                      min={0}
                      max={10}
                      step={0.5}
                      value={cornerRadiusMm}
                      onChange={(e) => setCornerRadiusMm(Number(e.target.value))}
                      className="w-full obb-slider"
                    />
                    <div className="text-[10px] text-[#787F8C]">
                      Rounds outer cover corners + adds a 0.55 mm comfort bevel along the inner hand edge (hinge stays crisp 90°).
                    </div>
                  </div>

                  {/* Page count slider + AMS colors */}
                  <div className="grid sm:grid-cols-2 gap-4">
                    <label className="block space-y-1.5">
                      <div className="flex justify-between items-center text-xs gap-2">
                        <span className="font-semibold text-[#9AA0AC]">Printed Page Count</span>
                        <span className="font-mono text-[#E5A93C]">
                          {pageCountFor3D} pp {spineSyncInfo?.is_exact && autoSpineFromBook ? '✓' : ''}
                        </span>
                      </div>
                      <input
                        type="range"
                        min={16}
                        max={800}
                        step={4}
                        value={pageCountFor3D}
                        onChange={(e) => {
                          setAutoSpineFromBook(false);
                          setPageCountFor3D(Number(e.target.value));
                        }}
                        className="w-full obb-slider"
                      />
                      <div className="flex items-center justify-between text-[10px]">
                        <span className={autoSpineFromBook ? 'text-[#66E0AE]' : 'text-[#787F8C]'}>
                          {autoSpineFromBook
                            ? spineSyncInfo?.is_exact
                              ? `Auto-synced to full book (${spineSyncInfo.sheets_per_side} sheets/side)`
                              : 'Auto-syncing real page count for trim...'
                            : 'Manual page count'}
                        </span>
                        {!autoSpineFromBook && (
                          <button
                            type="button"
                            onClick={() => setAutoSpineFromBook(true)}
                            className="text-[#E5A93C] hover:underline font-semibold"
                          >
                            Auto-Sync
                          </button>
                        )}
                      </div>
                    </label>

                    <label className="block space-y-1.5">
                      <div className="flex justify-between text-xs">
                        <span className="font-semibold text-[#9AA0AC]">AMS Filament Colors</span>
                        <span className="font-mono text-[#E5A93C]">{numColors} colors</span>
                      </div>
                      <input
                        type="range"
                        min={2}
                        max={8}
                        step={1}
                        value={numColors}
                        onChange={(e) => setNumColors(Number(e.target.value))}
                        className="w-full obb-slider"
                      />
                    </label>
                  </div>

                  {/* Filament Palette Selector */}
                  <div className="space-y-1.5">
                    <span className="text-xs font-semibold text-[#9AA0AC]">Filament Palette</span>
                    <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                      <button
                        type="button"
                        onClick={() => setPaletteId('')}
                        className={`p-2 rounded-lg border text-left text-[11px] transition ${
                          !paletteId ? 'border-[#E5A93C] bg-[#E5A93C]/10' : 'border-[#272B38] bg-[#14161D]'
                        }`}
                      >
                        <div className="font-bold text-[#F5F1E8] mb-1">Book Default</div>
                        <div className="flex gap-1">
                          {(book.cover_palette || []).map((hex, i) => (
                            <span key={i} className="w-3.5 h-3.5 rounded-full border border-white/20" style={{ backgroundColor: hex }} />
                          ))}
                        </div>
                      </button>
                      {Object.entries(palettes).map(([pid, swatches]) => (
                        <button
                          key={pid}
                          type="button"
                          onClick={() => setPaletteId(pid)}
                          className={`p-2 rounded-lg border text-left text-[11px] transition ${
                            paletteId === pid ? 'border-[#E5A93C] bg-[#E5A93C]/10' : 'border-[#272B38] bg-[#14161D]'
                          }`}
                        >
                          <div className="font-bold text-[#F5F1E8] mb-1 capitalize">{pid.replace('_', ' ')}</div>
                          <div className="flex gap-1">
                            {swatches.map((s, i) => (
                              <span key={i} className="w-3.5 h-3.5 rounded-full border border-white/20" style={{ backgroundColor: s.hex }} title={s.name} />
                            ))}
                          </div>
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* Custom Front / Back Cover Uploads */}
                  <div className="grid sm:grid-cols-2 gap-3">
                    <label className="flex items-center justify-center gap-2 py-2.5 px-3 rounded-lg bg-[#14161D] border border-dashed border-[#3B4254] hover:border-[#E5A93C] cursor-pointer text-xs text-[#C6CBD4]">
                      <Upload className="w-3.5 h-3.5 text-[#E5A93C]" />
                      {customFrontUrl ? 'Custom Front Loaded ✓' : 'Upload Front Cover Art'}
                      <input type="file" accept="image/*" className="hidden" onChange={(e) => handleFileUpload(e.target.files?.[0], setCustomFrontUrl)} />
                    </label>
                    <label className="flex items-center justify-center gap-2 py-2.5 px-3 rounded-lg bg-[#14161D] border border-dashed border-[#3B4254] hover:border-[#E5A93C] cursor-pointer text-xs text-[#C6CBD4]">
                      <Upload className="w-3.5 h-3.5 text-[#E5A93C]" />
                      {customBackUrl ? 'Custom Back Loaded ✓' : 'Upload Back Cover Art'}
                      <input type="file" accept="image/*" className="hidden" onChange={(e) => handleFileUpload(e.target.files?.[0], setCustomBackUrl)} />
                    </label>
                  </div>

                  {/* Spine Title */}
                  <div className="flex items-center gap-3">
                    <label className="flex-1 space-y-1">
                      <span className="text-xs font-semibold text-[#9AA0AC]">Spine Title Text</span>
                      <input
                        type="text"
                        value={spineTitleOverride}
                        onChange={(e) => setSpineTitleOverride(e.target.value)}
                        className="w-full px-3 py-1.5 rounded-lg bg-[#14161D] border border-[#272B38] text-xs text-[#F5F1E8]"
                      />
                    </label>
                    <label className="flex items-center gap-2 text-xs text-[#C6CBD4] pt-5 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={includeSpineText}
                        onChange={(e) => setIncludeSpineText(e.target.checked)}
                        className="accent-[#E5A93C]"
                      />
                      On Spine
                    </label>
                  </div>

                  <button
                    onClick={handleGenerateCover3D}
                    disabled={coverLoading}
                    className="w-full inline-flex items-center justify-center gap-2 py-3 rounded-xl bg-[#E5A93C] hover:bg-[#F0B952] disabled:opacity-60 text-[#0B0C10] font-bold text-sm shadow-lg shadow-[#E5A93C]/20 transition"
                  >
                    {coverLoading ? (
                      <>
                        <Loader2 className="w-4 h-4 animate-spin" /> Quantizing Colors &amp; Building Multi-Color .3mf...
                      </>
                    ) : (
                      <>
                        <Box className="w-4 h-4" /> Generate Multi-Color Cover &amp; Spine (.3mf)
                      </>
                    )}
                  </button>

                  {coverError && <div className="text-xs text-[#E06A5E]">{coverError}</div>}
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
