import React, { useState } from 'react';
import { X, Check, Copy } from 'lucide-react';
import Logo, { ObbMark } from './Logo';

const SWATCHES = [
  { name: 'Obsidian Press', hex: '#0B0C10', role: 'Primary background' },
  { name: 'Charcoal Bindery', hex: '#14161D', role: 'Elevated panels & cards' },
  { name: 'Foil Brass', hex: '#E5A93C', role: 'Hero CTA & OBB score accent' },
  { name: 'Rag Ivory', hex: '#F5F1E8', role: 'Primary display typography' },
  { name: 'Hinge Terracotta', hex: '#E06A5E', role: '1.75 mm pin & warning highlight' },
  { name: 'Library Emerald', hex: '#38B884', role: 'Audiobook & bed-fit pass badge' },
];

export default function BrandSheet({ onClose }) {
  const [copied, setCopied] = useState(null);

  const copyHex = (hex) => {
    navigator.clipboard?.writeText(hex);
    setCopied(hex);
    setTimeout(() => setCopied(null), 1400);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-sm">
      <div className="w-full max-w-3xl max-h-[90vh] overflow-y-auto rounded-2xl bg-[#14161D] border border-[#272B38] shadow-2xl p-6 sm:p-8 space-y-6">
        <div className="flex items-start justify-between gap-4">
          <div>
            <div className="text-[11px] uppercase tracking-[0.2em] text-[#E5A93C] font-bold">
              Brand Identity System
            </div>
            <h2 className="font-serif text-2xl sm:text-3xl font-bold mt-1">
              OpenBookBinder (OBB)
            </h2>
            <p className="text-sm text-[#9AA0AC] mt-1">
              Domain: <span className="text-[#F5F1E8] font-semibold">openbookbinder.com</span>  •  Tagline: “Stream it. Listen. Print it. Bind it in 3D.”
            </p>
          </div>
          <button
            onClick={onClose}
            className="p-2 rounded-full bg-[#1C1F29] text-[#C6CBD4] hover:text-white"
            aria-label="Close brand kit"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Logo Lockups */}
        <div className="grid sm:grid-cols-2 gap-4">
          <div className="p-6 rounded-xl bg-[#0B0C10] border border-[#272B38] flex flex-col items-center justify-center gap-3">
            <Logo />
            <span className="text-[10px] uppercase tracking-widest text-[#7B818E]">Dark Primary Lockup</span>
          </div>
          <div className="p-6 rounded-xl bg-[#F5F1E8] border border-[#E5DEC9] flex flex-col items-center justify-center gap-3">
            <div className="flex items-center gap-2.5">
              <ObbMark size={34} />
              <div className="font-serif font-bold text-[#0B0C10] text-lg">
                OpenBook<span className="text-[#B88122]">Binder</span>
              </div>
            </div>
            <span className="text-[10px] uppercase tracking-widest text-[#686257]">Print / Light Lockup</span>
          </div>
        </div>

        {/* Palette */}
        <div>
          <h3 className="text-xs uppercase tracking-widest text-[#9AA0AC] font-bold mb-3">
            Color Palette (click to copy)
          </h3>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
            {SWATCHES.map((sw) => (
              <button
                key={sw.hex}
                onClick={() => copyHex(sw.hex)}
                className="text-left p-3 rounded-xl bg-[#0B0C10] border border-[#272B38] hover:border-[#E5A93C] transition"
              >
                <div className="h-12 rounded-lg mb-2.5 border border-white/10" style={{ backgroundColor: sw.hex }} />
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-[#F5F1E8]">{sw.name}</span>
                  {copied === sw.hex ? (
                    <Check className="w-3.5 h-3.5 text-[#38B884]" />
                  ) : (
                    <Copy className="w-3.5 h-3.5 text-[#7B818E]" />
                  )}
                </div>
                <div className="text-[11px] text-[#E5A93C] font-mono">{sw.hex}</div>
                <div className="text-[10px] text-[#9AA0AC] mt-0.5">{sw.role}</div>
              </button>
            ))}
          </div>
        </div>

        {/* Concept */}
        <div className="p-4 rounded-xl bg-[#0B0C10] border border-[#272B38] text-sm text-[#C6CBD4] leading-relaxed">
          <strong className="text-[#F5F1E8]">Why the OBB mark works:</strong> The monogram pairs an open hardcover book silhouette in foil brass &amp; rag ivory with a single terracotta vertical center axis representing the signature <span className="text-[#E06A5E] font-semibold">1.75 mm filament hinge pin</span> — instantly uniting classic print publishing with modern multi-color 3D printing.
        </div>
      </div>
    </div>
  );
}
