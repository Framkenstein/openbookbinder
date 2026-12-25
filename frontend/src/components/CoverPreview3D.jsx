import React, { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { RotateCcw, BookOpen, Layers } from 'lucide-react';

/**
 * Interactive Three.js 3D preview of the custom-bound hardcover book!
 * Supports:
 * - Drag to orbit around the book
 * - Toggle **Assembled Book** (closed / open animation) vs **Build-Plate Layout**
 * - Live bed outline matching selected printer (e.g., 180×180 mm A1 mini)
 * - Shows Front, Back, Spine artwork + paper text block + 1.75 mm filament hinge pins
 */
export default function CoverPreview3D({
  frontUrl,
  backUrl,
  spineUrl,
  coverWidthMm = 108,
  coverHeightMm = 161,
  spineWidthMm = 16,
  bedXMm = 180,
  bedYMm = 180,
  primaryHex = '#182438',
  hingeType = 'filament_pin',
  isAutoSplit = false,
}) {
  const containerRef = useRef(null);
  const [viewMode, setViewMode] = useState('book'); // 'book' | 'plate'
  const [bookOpen, setBookOpen] = useState(false);

  const stateRef = useRef({
    yaw: -0.48,
    pitch: 0.34,
    dragging: false,
    lastX: 0,
    lastY: 0,
    openTarget: 0,
    openCur: 0,
  });

  useEffect(() => {
    stateRef.current.openTarget = bookOpen ? 1.0 : 0.0;
  }, [bookOpen]);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const width = el.clientWidth || 460;
    const height = el.clientHeight || 340;
    const scene = new THREE.Scene();
    scene.background = new THREE.Color('#0E1016');

    const camera = new THREE.PerspectiveCamera(36, width / height, 0.1, 100);
    camera.position.set(0, 0.3, 4.2);

    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    el.innerHTML = '';
    el.appendChild(renderer.domElement);

    // Studio lighting
    scene.add(new THREE.AmbientLight(0xffffff, 0.85));
    const keyLight = new THREE.DirectionalLight(0xfff4df, 1.45);
    keyLight.position.set(4, 6, 5);
    scene.add(keyLight);
    const rimLight = new THREE.DirectionalLight(0x6da6d8, 0.75);
    rimLight.position.set(-5, 3, -4);
    scene.add(rimLight);

    // Scale book cleanly to ~2 scene units tall
    const scale = 1.9 / Math.max(coverHeightMm, 100);
    const cw = coverWidthMm * scale;
    const ch = coverHeightMm * scale;
    const sw = Math.max(10, spineWidthMm) * scale;
    const bt = Math.max(0.035, 2.4 * scale);

    const loader = new THREE.TextureLoader();
    loader.setCrossOrigin('anonymous');
    const mkTex = (url) => {
      if (!url) return null;
      const t = loader.load(url);
      t.colorSpace = THREE.SRGBColorSpace;
      return t;
    };

    const frontTex = mkTex(frontUrl);
    const backTex = mkTex(backUrl);
    const spineTex = mkTex(spineUrl);

    const bodyColor = new THREE.Color(primaryHex || '#182438');
    const matShell = new THREE.MeshStandardMaterial({ color: bodyColor, roughness: 0.62, metalness: 0.08 });
    const matFrontFace = frontTex
      ? new THREE.MeshStandardMaterial({ map: frontTex, roughness: 0.45, metalness: 0.06 })
      : matShell;
    const matBackFace = backTex
      ? new THREE.MeshStandardMaterial({ map: backTex, roughness: 0.45, metalness: 0.06 })
      : matShell;
    const matSpineFace = spineTex
      ? new THREE.MeshStandardMaterial({ map: spineTex, roughness: 0.48, metalness: 0.06 })
      : matShell;
    const matPages = new THREE.MeshStandardMaterial({ color: 0xf4eee0, roughness: 0.92, metalness: 0.0 });
    const matPin = new THREE.MeshStandardMaterial({ color: 0xe06a5e, roughness: 0.35, metalness: 0.25 });

    const root = new THREE.Group();
    scene.add(root);

    let frontPivot = null;
    let backPivot = null;

    if (viewMode === 'book') {
      // Spine fixed at X = 0 facing -X
      const spineMesh = new THREE.Mesh(
        new THREE.BoxGeometry(bt, ch, sw),
        [matShell, matSpineFace, matShell, matShell, matShell, matShell]
      );
      spineMesh.position.set(-sw * 0.5, 0, 0);
      // Orient spine face toward -X
      const spinePlate = new THREE.Mesh(new THREE.BoxGeometry(bt, ch, sw), [
        matShell,
        matSpineFace,
        matShell,
        matShell,
        matShell,
        matShell,
      ]);
      // Actually place cleanly centered along Z
      const sp = new THREE.Mesh(new THREE.BoxGeometry(sw, ch, bt), [
        matShell,
        matShell,
        matShell,
        matShell,
        matSpineFace,
        matShell,
      ]);
      sp.position.set(0, 0, -sw * 0.5);
      // Rotate whole assembled book so spine sits cleanly on left edge
      const bookHolder = new THREE.Group();
      root.add(bookHolder);

      // Text block inside spine
      const pageBlock = new THREE.Mesh(
        new THREE.BoxGeometry(cw - 0.04, ch - 0.08, Math.max(0.05, sw - bt * 2.1)),
        matPages
      );
      pageBlock.position.set(cw * 0.5 - 0.01, 0, 0);
      bookHolder.add(pageBlock);

      // Spine bar on left (-X)
      const spineBar = new THREE.Mesh(new THREE.BoxGeometry(bt, ch, sw), [
        matShell,
        matSpineFace,
        matShell,
        matShell,
        matShell,
        matShell,
      ]);
      spineBar.position.set(-bt * 0.5, 0, 0);
      bookHolder.add(spineBar);

      // Front Cover pivot (hinged at X=0, Z=+sw/2)
      frontPivot = new THREE.Group();
      frontPivot.position.set(0, 0, sw * 0.5 - bt * 0.5);
      const frontBoard = new THREE.Mesh(new THREE.BoxGeometry(cw, ch, bt), [
        matShell,
        matShell,
        matShell,
        matShell,
        matFrontFace,
        matShell,
      ]);
      frontBoard.position.set(cw * 0.5, 0, 0);
      frontPivot.add(frontBoard);
      bookHolder.add(frontPivot);

      // Back Cover pivot (hinged at X=0, Z=-sw/2)
      backPivot = new THREE.Group();
      backPivot.position.set(0, 0, -sw * 0.5 + bt * 0.5);
      const backBoard = new THREE.Mesh(new THREE.BoxGeometry(cw, ch, bt), [
        matShell,
        matShell,
        matShell,
        matShell,
        matShell,
        matBackFace,
      ]);
      backBoard.position.set(cw * 0.5, 0, 0);
      backPivot.add(backBoard);
      bookHolder.add(backPivot);

      // 1.75 mm Filament Hinge Pins (coral/terracotta accent!)
      if (hingeType === 'filament_pin') {
        const pinGeo = new THREE.CylinderGeometry(0.018, 0.018, ch * 1.02, 12);
        const p1 = new THREE.Mesh(pinGeo, matPin);
        p1.position.set(0, 0, sw * 0.5);
        const p2 = new THREE.Mesh(pinGeo, matPin);
        p2.position.set(0, 0, -sw * 0.5);
        bookHolder.add(p1, p2);
      }

      bookHolder.position.set(-cw * 0.42, 0, 0);
      // Avoid unused warning vars
      void spineMesh;
      void sp;
      void spinePlate;
    } else {
      // BUILD-PLATE FLAT VIEW (shows exact bed outline & part fit!)
      const bw = bedXMm * scale;
      const bh = bedYMm * scale;

      // Grid / build plate base
      const plateGeo = new THREE.PlaneGeometry(bw, bh);
      const plateMat = new THREE.MeshStandardMaterial({ color: 0x1b1f29, roughness: 0.9, side: THREE.DoubleSide });
      const plate = new THREE.Mesh(plateGeo, plateMat);
      plate.rotation.x = -Math.PI / 2;
      plate.position.y = -0.01;
      root.add(plate);

      const borderEdges = new THREE.EdgesGeometry(new THREE.BoxGeometry(bw, 0.005, bh));
      const border = new THREE.LineSegments(
        borderEdges,
        new THREE.LineBasicMaterial({ color: 0xe5a93c })
      );
      root.add(border);

      // Subtle print grid lines
      const grid = new THREE.GridHelper(bw, 10, 0x383f52, 0x242836);
      grid.position.y = -0.005;
      root.add(grid);

      // Laid-flat Back + Spine + Front spread
      const gap = 0.1;
      const totalSpread = cw * 2 + sw + gap * 2;
      const startX = -totalSpread * 0.5;

      const backFlat = new THREE.Mesh(new THREE.BoxGeometry(cw, bt, ch), [
        matShell, matShell, matBackFace, matShell, matShell, matShell,
      ]);
      backFlat.position.set(startX + cw * 0.5, bt * 0.5, 0);

      const spineFlat = new THREE.Mesh(new THREE.BoxGeometry(sw, bt, ch), [
        matShell, matShell, matSpineFace, matShell, matShell, matShell,
      ]);
      spineFlat.position.set(startX + cw + gap + sw * 0.5, bt * 0.5, 0);

      const frontFlat = new THREE.Mesh(new THREE.BoxGeometry(cw, bt, ch), [
        matShell, matShell, matFrontFace, matShell, matShell, matShell,
      ]);
      frontFlat.position.set(startX + cw + gap * 2 + sw + cw * 0.5, bt * 0.5, 0);

      root.add(backFlat, spineFlat, frontFlat);

      // Show dashed horizontal dovetail seam indicator when auto-split for small bed!
      if (isAutoSplit) {
        const seamMat = new THREE.LineDashedMaterial({ color: 0x38b884, dashSize: 0.08, gapSize: 0.05 });
        const seamGeo = new THREE.BufferGeometry().setFromPoints([
          new THREE.Vector3(startX - 0.14, bt + 0.02, 0),
          new THREE.Vector3(startX + totalSpread + 0.14, bt + 0.02, 0),
        ]);
        const seamLine = new THREE.Line(seamGeo, seamMat);
        seamLine.computeLineDistances();
        root.add(seamLine);
      }
      camera.position.set(0, 1.8, 4.4);
    }

    // Pointer drag orbit handlers
    const dom = renderer.domElement;
    const onDown = (e) => {
      stateRef.current.dragging = true;
      stateRef.current.lastX = e.clientX;
      stateRef.current.lastY = e.clientY;
    };
    const onMove = (e) => {
      if (!stateRef.current.dragging) return;
      const dx = e.clientX - stateRef.current.lastX;
      const dy = e.clientY - stateRef.current.lastY;
      stateRef.current.lastX = e.clientX;
      stateRef.current.lastY = e.clientY;
      stateRef.current.yaw += dx * 0.008;
      stateRef.current.pitch = Math.max(-1.0, Math.min(1.2, stateRef.current.pitch + dy * 0.008));
    };
    const onUp = () => {
      stateRef.current.dragging = false;
    };
    dom.addEventListener('pointerdown', onDown);
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);

    let rafId;
    const animate = () => {
      rafId = requestAnimationFrame(animate);
      const st = stateRef.current;
      if (!st.dragging && viewMode === 'book') {
        st.yaw += 0.0022;
      }
      st.openCur += (st.openTarget - st.openCur) * 0.08;
      if (frontPivot && backPivot) {
        frontPivot.rotation.y = -st.openCur * 1.15;
        backPivot.rotation.y = st.openCur * 0.55;
      }
      root.rotation.y = st.yaw;
      root.rotation.x = viewMode === 'plate' ? Math.max(0.25, st.pitch) : st.pitch * 0.5;
      renderer.render(scene, camera);
    };
    animate();

    return () => {
      cancelAnimationFrame(rafId);
      dom.removeEventListener('pointerdown', onDown);
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
      renderer.dispose();
    };
  }, [frontUrl, backUrl, spineUrl, coverWidthMm, coverHeightMm, spineWidthMm, bedXMm, bedYMm, primaryHex, hingeType, isAutoSplit, viewMode]);

  return (
    <div className="relative rounded-xl overflow-hidden border border-[#272B38] bg-[#0E1016]">
      <div ref={containerRef} className="w-full h-[320px] sm:h-[360px] cursor-grab active:cursor-grabbing" />

      {/* Top controls */}
      <div className="absolute top-3 left-3 right-3 flex items-center justify-between gap-2 pointer-events-none">
        <div className="flex items-center gap-1.5 pointer-events-auto">
          <button
            type="button"
            onClick={() => setViewMode('book')}
            className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold backdrop-blur transition ${
              viewMode === 'book'
                ? 'bg-[#E5A93C] text-[#0B0C10]'
                : 'bg-black/70 text-[#C6CBD4] border border-white/10'
            }`}
          >
            <BookOpen className="w-3 h-3" /> Assembled Book
          </button>
          <button
            type="button"
            onClick={() => setViewMode('plate')}
            className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold backdrop-blur transition ${
              viewMode === 'plate'
                ? 'bg-[#E5A93C] text-[#0B0C10]'
                : 'bg-black/70 text-[#C6CBD4] border border-white/10'
            }`}
          >
            <Layers className="w-3 h-3" /> Build Plate ({bedXMm}×{bedYMm})
          </button>
        </div>

        <div className="flex items-center gap-1.5 pointer-events-auto">
          {viewMode === 'book' && (
            <button
              type="button"
              onClick={() => setBookOpen((v) => !v)}
              className="px-2.5 py-1 rounded-lg text-[11px] font-semibold bg-black/75 border border-white/15 text-[#F5F1E8] hover:border-[#E5A93C]"
            >
              {bookOpen ? 'Close Cover' : 'Swing Open'}
            </button>
          )}
          <button
            type="button"
            onClick={() => {
              stateRef.current.yaw = -0.48;
              stateRef.current.pitch = 0.34;
            }}
            className="p-1.5 rounded-lg bg-black/75 border border-white/15 text-[#C6CBD4] hover:text-white"
            title="Reset camera"
          >
            <RotateCcw className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* Bottom caption */}
      <div className="absolute bottom-2.5 left-3 right-3 flex items-center justify-between text-[10px] text-[#9AA0AC] pointer-events-none">
        <span>Drag to orbit • {coverWidthMm.toFixed(0)} × {coverHeightMm.toFixed(0)} mm (spine {spineWidthMm.toFixed(1)} mm)</span>
        <span className="flex items-center gap-2">
          {isAutoSplit && (
            <span className="text-[#66E0AE] font-semibold">--- Auto-split dovetail seam</span>
          )}
          {hingeType === 'filament_pin' && (
            <span className="text-[#E06A5E] font-semibold">● 1.75 mm pin</span>
          )}
        </span>
      </div>
    </div>
  );
}
