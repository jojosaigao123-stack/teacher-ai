/**
 * Animation Renderer Engine v1.0
 * Reads a JSON scene description and renders interactive animations on Canvas 2D.
 * This is a FIXED, TESTED engine — no LLM-generated code runs here.
 */
(function () {
  'use strict';

  // ======================== Easing Functions ========================
  const Easing = {
    linear: t => t,
    easeInQuad: t => t * t,
    easeOutQuad: t => t * (2 - t),
    easeInOutQuad: t => t < 0.5 ? 2 * t * t : -1 + (4 - 2 * t) * t,
    easeInCubic: t => t * t * t,
    easeOutCubic: t => (--t) * t * t + 1,
    easeInOutCubic: t => t < 0.5 ? 4 * t * t * t : (t - 1) * (2 * t - 2) * (2 * t - 2) + 1,
    easeOutBounce: t => {
      if (t < 1 / 2.75) return 7.5625 * t * t;
      if (t < 2 / 2.75) return 7.5625 * (t -= 1.5 / 2.75) * t + 0.75;
      if (t < 2.5 / 2.75) return 7.5625 * (t -= 2.25 / 2.75) * t + 0.9375;
      return 7.5625 * (t -= 2.625 / 2.75) * t + 0.984375;
    },
    easeOutElastic: t => {
      if (t === 0 || t === 1) return t;
      return Math.pow(2, -10 * t) * Math.sin((t - 0.075) * (2 * Math.PI) / 0.3) + 1;
    },
    easeOutBack: t => {
      const s = 1.70158;
      return (t -= 1) * t * ((s + 1) * t + s) + 1;
    },
    spring: t => {
      return 1 - Math.cos(t * 4.5 * Math.PI) * Math.exp(-t * 6);
    },
  };

  function getEasing(name) {
    return Easing[name] || Easing.easeInOutCubic;
  }

  // ======================== Color Interpolation ========================
  function parseColor(str) {
    if (!str || typeof str !== 'string') return null;
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = 1;
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = str;
    ctx.fillRect(0, 0, 1, 1);
    const d = ctx.getImageData(0, 0, 1, 1).data;
    return [d[0], d[1], d[2], d[3] / 255];
  }

  function lerpColor(from, to, t) {
    if (!from || !to) return to ? to : from;
    const fc = parseColor(from);
    const tc = parseColor(to);
    if (!fc || !tc) return t < 0.5 ? from : to;
    const r = Math.round(fc[0] + (tc[0] - fc[0]) * t);
    const g = Math.round(fc[1] + (tc[1] - fc[1]) * t);
    const b = Math.round(fc[2] + (tc[2] - fc[2]) * t);
    const a = fc[3] + (tc[3] - fc[3]) * t;
    return `rgba(${r},${g},${b},${a.toFixed(3)})`;
  }

  // ======================== Tween Engine ========================
  function interpolateValue(from, to, progress, prop) {
    if (prop === 'fill' || prop === 'stroke') {
      return lerpColor(from, to, progress);
    }
    if (typeof from === 'number' && typeof to === 'number') {
      return from + (to - from) * progress;
    }
    return progress < 0.5 ? from : to;
  }

  // ======================== Drawing Functions ========================
  function drawObject(ctx, obj, images) {
    const st = obj._state;
    if (!st || st.opacity <= 0) return;

    ctx.save();
    ctx.globalAlpha = st.opacity;
    ctx.translate(st.x, st.y);
    if (st.scale !== undefined && st.scale !== 1) {
      ctx.scale(st.scale, st.scale);
    }
    if (st.rotation) {
      ctx.rotate(st.rotation * Math.PI / 180);
    }

    const p = obj.props || {};

    switch (obj.type) {
      case 'circle':
        drawCircle(ctx, p, st);
        break;
      case 'rect':
        drawRect(ctx, p, st);
        break;
      case 'ellipse':
        drawEllipse(ctx, p, st);
        break;
      case 'line':
        drawLine(ctx, p, st);
        break;
      case 'arrow':
        drawArrow(ctx, p, st);
        break;
      case 'text':
        drawText(ctx, p, st);
        break;
      case 'image':
        drawImage(ctx, p, st, images);
        break;
      case 'path':
        drawPath(ctx, p, st);
        break;
      case 'group':
        drawGroup(ctx, obj, st, images);
        break;
    }

    if (p.label && obj.type !== 'text') {
      drawLabel(ctx, p, st);
    }

    ctx.restore();
  }

  function drawCircle(ctx, p, st) {
    const r = st.r !== undefined ? st.r : (p.r || 20);
    ctx.beginPath();
    ctx.arc(0, 0, r, 0, Math.PI * 2);
    if (st.fill || p.fill) { ctx.fillStyle = st.fill || p.fill; ctx.fill(); }
    if (p.stroke) { ctx.strokeStyle = st.stroke || p.stroke; ctx.lineWidth = p.strokeWidth || 2; ctx.stroke(); }
  }

  function drawRect(ctx, p, st) {
    const w = st.width !== undefined ? st.width : (p.width || 60);
    const h = st.height !== undefined ? st.height : (p.height || 40);
    const rx = p.borderRadius || 0;
    if (rx > 0) {
      roundRect(ctx, -w / 2, -h / 2, w, h, rx);
    } else {
      ctx.beginPath();
      ctx.rect(-w / 2, -h / 2, w, h);
    }
    if (st.fill || p.fill) { ctx.fillStyle = st.fill || p.fill; ctx.fill(); }
    if (p.stroke) { ctx.strokeStyle = st.stroke || p.stroke; ctx.lineWidth = p.strokeWidth || 2; ctx.stroke(); }
  }

  function roundRect(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.lineTo(x + w - r, y);
    ctx.quadraticCurveTo(x + w, y, x + w, y + r);
    ctx.lineTo(x + w, y + h - r);
    ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
    ctx.lineTo(x + r, y + h);
    ctx.quadraticCurveTo(x, y + h, x, y + h - r);
    ctx.lineTo(x, y + r);
    ctx.quadraticCurveTo(x, y, x + r, y);
    ctx.closePath();
  }

  function drawEllipse(ctx, p, st) {
    const rx = st.rx !== undefined ? st.rx : (p.rx || 60);
    const ry = st.ry !== undefined ? st.ry : (p.ry || 40);
    ctx.beginPath();
    ctx.ellipse(0, 0, rx, ry, 0, 0, Math.PI * 2);
    if (st.fill || p.fill) { ctx.fillStyle = st.fill || p.fill; ctx.fill(); }
    if (p.stroke) { ctx.strokeStyle = st.stroke || p.stroke; ctx.lineWidth = p.strokeWidth || 2; ctx.stroke(); }
  }

  function drawLine(ctx, p, st) {
    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.lineTo(p.x2 || 100, p.y2 || 0);
    ctx.strokeStyle = st.stroke || p.stroke || '#333';
    ctx.lineWidth = p.strokeWidth || 2;
    ctx.stroke();
  }

  function drawArrow(ctx, p, st) {
    const x2 = p.x2 || 100;
    const y2 = p.y2 || 0;
    const headLen = p.headLength || 12;
    const angle = Math.atan2(y2, x2);

    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.lineTo(x2, y2);
    ctx.strokeStyle = st.stroke || p.stroke || '#333';
    ctx.lineWidth = p.strokeWidth || 2;
    ctx.stroke();

    ctx.beginPath();
    ctx.moveTo(x2, y2);
    ctx.lineTo(x2 - headLen * Math.cos(angle - Math.PI / 6), y2 - headLen * Math.sin(angle - Math.PI / 6));
    ctx.lineTo(x2 - headLen * Math.cos(angle + Math.PI / 6), y2 - headLen * Math.sin(angle + Math.PI / 6));
    ctx.closePath();
    ctx.fillStyle = st.fill || p.stroke || '#333';
    ctx.fill();
  }

  function drawText(ctx, p, st) {
    const size = st.fontSize !== undefined ? st.fontSize : (p.fontSize || 16);
    const family = p.fontFamily || 'Microsoft YaHei, sans-serif';
    ctx.font = `${p.fontWeight || 'normal'} ${size}px ${family}`;
    ctx.fillStyle = st.fill || p.fill || '#1e293b';
    ctx.textAlign = p.textAlign || 'center';
    ctx.textBaseline = p.textBaseline || 'middle';
    const content = p.content || p.label || '';
    const lines = content.split('\n');
    const lineHeight = size * 1.3;
    const startY = -(lines.length - 1) * lineHeight / 2;
    lines.forEach((line, i) => {
      ctx.fillText(line, 0, startY + i * lineHeight);
    });
  }

  function drawImage(ctx, p, st, images) {
    const src = p.src;
    const img = images[src];
    if (!img || !img.complete) return;
    const w = st.width !== undefined ? st.width : (p.width || img.naturalWidth);
    const h = st.height !== undefined ? st.height : (p.height || img.naturalHeight);
    ctx.drawImage(img, -w / 2, -h / 2, w, h);
  }

  function drawPath(ctx, p, st) {
    const pts = p.points;
    if (!pts || pts.length < 2) return;
    ctx.beginPath();
    ctx.moveTo(pts[0].x, pts[0].y);
    for (let i = 1; i < pts.length; i++) {
      ctx.lineTo(pts[i].x, pts[i].y);
    }
    if (p.closed) ctx.closePath();
    if (st.fill || p.fill) { ctx.fillStyle = st.fill || p.fill; ctx.fill(); }
    ctx.strokeStyle = st.stroke || p.stroke || '#333';
    ctx.lineWidth = p.strokeWidth || 2;
    ctx.stroke();
  }

  function drawGroup(ctx, obj, st, images) {
    if (!obj.props || !obj.props.children) return;
    obj.props.children.forEach(child => {
      if (child._state) drawObject(ctx, child, images);
    });
  }

  function drawLabel(ctx, p, st) {
    const size = p.fontSize || 14;
    ctx.font = `bold ${size}px Microsoft YaHei, sans-serif`;
    ctx.fillStyle = p.labelColor || st.fill || '#1e293b';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(p.label, 0, 0);
  }

  // ======================== Scene Renderer ========================
  class SceneRenderer {
    constructor(containerEl, sceneData) {
      this.container = containerEl;
      this.scene = sceneData;
      this.canvas = null;
      this.ctx = null;
      this.images = {};
      this.objects = [];
      this.objectMap = {};
      this.currentStep = 0;
      this.stepStartTime = 0;
      this.animating = false;
      this.rafId = null;

      this._init();
    }

    _init() {
      const c = this.scene.canvas || { width: 800, height: 600, background: '#f0f4f8' };

      // Build DOM
      this.container.innerHTML = '';
      this.container.style.cssText = 'display:flex;flex-direction:column;align-items:center;font-family:Microsoft YaHei,sans-serif;background:#f8fafc;padding:12px;box-sizing:border-box;height:100%;';

      // Title
      const titleEl = document.createElement('div');
      titleEl.textContent = this.scene.title || '';
      titleEl.style.cssText = 'font-size:20px;font-weight:700;color:#1e293b;margin-bottom:8px;';
      this.container.appendChild(titleEl);

      // Canvas wrapper
      const canvasWrap = document.createElement('div');
      canvasWrap.style.cssText = 'position:relative;border-radius:12px;overflow:hidden;box-shadow:0 4px 20px rgba(0,0,0,0.08);';
      this.container.appendChild(canvasWrap);

      this.canvas = document.createElement('canvas');
      this.canvas.width = c.width;
      this.canvas.height = c.height;
      this.canvas.style.cssText = 'display:block;max-width:100%;height:auto;';
      canvasWrap.appendChild(this.canvas);
      this.ctx = this.canvas.getContext('2d');

      // Narration
      this.narrationEl = document.createElement('div');
      this.narrationEl.style.cssText = 'margin-top:10px;padding:10px 20px;background:white;border-radius:10px;font-size:15px;color:#334155;max-width:' + c.width + 'px;text-align:center;min-height:24px;box-shadow:0 1px 4px rgba(0,0,0,0.06);line-height:1.6;';
      this.container.appendChild(this.narrationEl);

      // Controls
      const controls = document.createElement('div');
      controls.style.cssText = 'margin-top:10px;display:flex;gap:10px;align-items:center;';
      this.container.appendChild(controls);

      this.prevBtn = this._createBtn('◀ 上一步', () => this.goStep(this.currentStep - 1));
      this.stepLabel = document.createElement('span');
      this.stepLabel.style.cssText = 'font-size:14px;color:#64748b;min-width:80px;text-align:center;';
      this.nextBtn = this._createBtn('下一步 ▶', () => this.goStep(this.currentStep + 1));
      this.replayBtn = this._createBtn('🔄 重播', () => this.goStep(this.currentStep));

      controls.appendChild(this.prevBtn);
      controls.appendChild(this.stepLabel);
      controls.appendChild(this.nextBtn);
      controls.appendChild(this.replayBtn);

      // Math expressions area
      this.mathEl = document.createElement('div');
      this.mathEl.style.cssText = 'margin-top:8px;font-size:14px;color:#475569;font-family:Cambria Math,serif;text-align:center;min-height:20px;';
      this.container.appendChild(this.mathEl);

      // Parse objects
      this._parseObjects();

      // Load images then start
      this._loadImages().then(() => {
        this.goStep(0);
      });
    }

    _createBtn(text, onClick) {
      const btn = document.createElement('button');
      btn.textContent = text;
      btn.onclick = onClick;
      btn.style.cssText = 'padding:8px 18px;border:1px solid #d1d5db;border-radius:8px;background:white;cursor:pointer;font-size:13px;font-family:inherit;transition:all 0.2s;';
      btn.onmouseenter = () => { btn.style.background = '#f1f5f9'; };
      btn.onmouseleave = () => { btn.style.background = 'white'; };
      return btn;
    }

    _parseObjects() {
      this.objects = (this.scene.objects || []).map(o => {
        const clone = JSON.parse(JSON.stringify(o));
        clone._state = { ...clone.initial };
        clone._base = { ...clone.initial };
        return clone;
      });
      this.objectMap = {};
      this.objects.forEach(o => { this.objectMap[o.id] = o; });
    }

    _loadImages() {
      const assets = this.scene.assets || {};
      const promises = [];
      for (const [key, url] of Object.entries(assets)) {
        if (!url || url.startsWith('{{')) continue;
        const img = new Image();
        img.crossOrigin = 'anonymous';
        promises.push(new Promise(resolve => {
          img.onload = resolve;
          img.onerror = resolve;
          img.src = url;
        }));
        this.images[key] = img;
      }
      return Promise.all(promises);
    }

    goStep(index) {
      const steps = this.scene.steps || [];
      if (index < 0 || index >= steps.length) return;

      if (this.rafId) cancelAnimationFrame(this.rafId);

      this.currentStep = index;
      const step = steps[index];

      // Update UI
      this.narrationEl.textContent = step.narration || '';
      this.stepLabel.textContent = `${index + 1} / ${steps.length}`;
      this.prevBtn.disabled = index === 0;
      this.nextBtn.disabled = index === steps.length - 1;

      // Math expressions
      const exprs = step.math_expressions || [];
      this.mathEl.textContent = exprs.join('    ');

      // Compute base state: apply all animations from previous steps
      this._resetToInitial();
      for (let i = 0; i < index; i++) {
        this._applyStepFinal(steps[i]);
      }
      this._snapshotBase();

      // Start animating current step
      this.stepStartTime = performance.now();
      this.animating = true;
      this._animate();
    }

    _resetToInitial() {
      this.objects.forEach(o => {
        o._state = { ...o.initial };
      });
    }

    _applyStepFinal(step) {
      (step.animations || []).forEach(anim => {
        const obj = this.objectMap[anim.target];
        if (!obj) return;
        for (const [k, v] of Object.entries(anim.to)) {
          obj._state[k] = v;
        }
      });
    }

    _snapshotBase() {
      this.objects.forEach(o => {
        o._base = { ...o._state };
      });
    }

    _animate() {
      const step = this.scene.steps[this.currentStep];
      const now = performance.now();
      const elapsed = (now - this.stepStartTime) / 1000;
      const stepDuration = step.duration || 5;

      // Update each animation
      (step.animations || []).forEach(anim => {
        const obj = this.objectMap[anim.target];
        if (!obj) return;

        const delay = anim.delay || 0;
        const dur = anim.duration || 1;
        const easeFn = getEasing(anim.easing || 'easeInOutCubic');

        let t = (elapsed - delay) / dur;
        if (t < 0) t = 0;
        if (t > 1) t = 1;
        const progress = easeFn(t);

        for (const [prop, toVal] of Object.entries(anim.to)) {
          const fromVal = obj._base[prop] !== undefined ? obj._base[prop] : (obj.initial[prop] !== undefined ? obj.initial[prop] : 0);
          obj._state[prop] = interpolateValue(fromVal, toVal, progress, prop);
        }
      });

      this._draw();

      if (elapsed < stepDuration) {
        this.rafId = requestAnimationFrame(() => this._animate());
      } else {
        this.animating = false;
      }
    }

    _draw() {
      const c = this.scene.canvas || { width: 800, height: 600, background: '#f0f4f8' };
      const ctx = this.ctx;

      // Clear
      ctx.clearRect(0, 0, c.width, c.height);

      // Background
      ctx.fillStyle = c.background;
      ctx.fillRect(0, 0, c.width, c.height);

      // Draw objects in order (first = bottom layer)
      this.objects.forEach(obj => {
        drawObject(ctx, obj, this.images);
      });
    }
  }

  // ======================== Bootstrap ========================
  window.AnimationRenderer = SceneRenderer;

  document.addEventListener('DOMContentLoaded', function () {
    const container = document.getElementById('animation-container');
    const dataEl = document.getElementById('scene-data');
    if (!container || !dataEl) return;
    try {
      const scene = JSON.parse(dataEl.textContent);
      new SceneRenderer(container, scene);
    } catch (e) {
      container.innerHTML = '<div style="padding:40px;color:#ef4444;text-align:center;">场景数据解析失败: ' + e.message + '</div>';
    }
  });
})();
