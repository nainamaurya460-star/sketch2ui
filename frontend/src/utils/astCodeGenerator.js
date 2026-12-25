/**
 * Deterministic Client-Side AST & Layout Synthesizer for Sketch2UI.
 * Mirrors backend heuristic clustering and JSX/Tailwind code generation with zero latency.
 */

function sanitizeComponentName(name) {
  if (!name || !name.trim()) return "SynthesizedWireframe";
  return name
    .replace(/[^a-zA-Z0-9\s]/g, "")
    .trim()
    .split(/\s+/)
    .map(w => w.charAt(0).toUpperCase() + w.slice(1).toLowerCase())
    .join("") || "SynthesizedWireframe";
}

function normalizeElementCoords(el, idx) {
  let x1 = 0, y1 = 0, x2 = 100, y2 = 40;
  if (Array.isArray(el.box) && el.box.length === 4) {
    y1 = el.box[0];
    x1 = el.box[1];
    y2 = el.box[2];
    x2 = el.box[3];
  } else if (el.x1 !== undefined && el.y1 !== undefined) {
    x1 = el.x1;
    y1 = el.y1;
    x2 = el.x2;
    y2 = el.y2;
  }

  const w = Math.max(1, x2 - x1);
  const h = Math.max(1, y2 - y1);

  return {
    ...el,
    id: el.id || `el_${idx}`,
    x1,
    y1,
    x2,
    y2,
    w,
    h,
    area: w * h,
  };
}

function computeVerticalOverlap(a, b) {
  const interY = Math.min(a.y2, b.y2) - Math.max(a.y1, b.y1);
  if (interY <= 0) return 0.0;
  const minH = Math.min(a.h, b.h);
  return minH > 0 ? interY / minH : 0.0;
}

function areHorizontallyAligned(a, b) {
  const standalone = [
    'heading', 'header', 'title', 'image', 'img', 'photo',
    'brandheader', 'brand_header', 'heroimage', 'hero_image',
    'footerlink', 'footer_link', 'footer'
  ];
  const aType = (a.name || '').toLowerCase();
  const bType = (b.name || '').toLowerCase();

  if (standalone.includes(aType) || standalone.includes(bType)) return false;
  const overlapY = computeVerticalOverlap(a, b);
  if (overlapY < 0.5) return false;

  const minH = Math.min(a.h, b.h);
  const maxH = Math.max(a.h, b.h);
  if (maxH > 0 && minH / maxH < 0.35) return false;

  const ix1 = Math.max(a.x1, b.x1);
  const ix2 = Math.min(a.x2, b.x2);
  const interX = ix2 - ix1;
  const minW = Math.min(a.w, b.w);
  const tolerance = Math.max(15, Math.floor(0.15 * minW));
  if (interX > tolerance) return false;

  return true;
}

export function clusterElementsIntoRows(elements) {
  if (!elements || elements.length === 0) return [];
  const normalized = elements.map((el, i) => normalizeElementCoords(el, i));
  normalized.sort((a, b) => (a.y1 - b.y1) || (a.x1 - b.x1));

  const n = normalized.length;
  const adj = Array.from({ length: n }, () => []);

  for (let i = 0; i < n; i++) {
    for (let j = i + 1; j < n; j++) {
      if (areHorizontallyAligned(normalized[i], normalized[j])) {
        adj[i].push(j);
        adj[j].push(i);
      }
    }
  }

  const visited = new Set();
  const clusters = [];

  for (let i = 0; i < n; i++) {
    if (visited.has(i)) continue;

    const comp = [];
    const queue = [i];
    visited.add(i);

    while (queue.length > 0) {
      const curr = queue.shift();
      comp.push(curr);
      for (const neighbor of adj[curr]) {
        if (!visited.has(neighbor)) {
          visited.add(neighbor);
          queue.push(neighbor);
        }
      }
    }

    const clusterElems = comp.map(idx => normalized[idx]);
    clusterElems.sort((a, b) => a.x1 - b.x1);

    if (clusterElems.length >= 2) {
      clusters.push({
        type: 'row_cluster',
        is_row: true,
        elements: clusterElems,
        is_all_buttons: clusterElems.every(e => ['button', 'btn', 'submit'].includes((e.name || '').toLowerCase()))
      });
    } else {
      clusters.push({
        type: 'single',
        is_row: false,
        element: clusterElems[0]
      });
    }
  }

  return clusters;
}

const RAW_PLACEHOLDER_NOISE = new Set([
  'image', 'img', 'image asset', 'image placeholder', 'logo', 'photo',
  'textbox', 'input', 'input_field', 'text_box', 'textfield',
  'action button', 'button', 'button 1', 'button 2', 'container', 'card',
]);

export const THEME_PALETTES = {
  modern_dark: {
    pageBg: 'min-h-screen bg-[#0b0f19] bg-gradient-to-br from-slate-950 via-[#0d1323] to-indigo-950/60 flex items-center justify-center p-4',
    card: 'rounded-2xl bg-[#111827]/95 border border-white/10 backdrop-blur-xl shadow-2xl text-slate-100',
    nestedCard: 'rounded-2xl bg-white/[0.03] border border-white/10 shadow-lg',
    heading: 'text-2xl font-bold tracking-tight text-white',
    subtitle: 'text-sm text-slate-300 mt-1',
    label: 'block text-xs font-medium text-slate-200',
    input: 'bg-slate-900/90 border border-slate-600 text-white text-xs placeholder-slate-400 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 focus-visible:border-cyan-400 transition-all',
    inputIcon: 'text-slate-300',
    eyeBtn: 'text-slate-300 hover:text-cyan-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 rounded-md p-1',
    primaryBtn: 'bg-gradient-to-r from-cyan-700 to-blue-700 hover:from-cyan-600 hover:to-blue-600 text-white font-semibold text-xs shadow-lg shadow-cyan-500/20 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-300 focus-visible:ring-offset-2 focus-visible:ring-offset-[#111827] transition-all cursor-pointer',
    secondaryBtn: 'border border-slate-500 hover:bg-white/10 text-slate-100 font-semibold text-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 transition-all cursor-pointer',
    checkbox: 'w-4 h-4 rounded bg-slate-900/90 border-slate-500 accent-cyan-400 text-cyan-400 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 cursor-pointer',
    checkboxLabel: 'flex items-center gap-2.5 text-xs text-slate-200 cursor-pointer',
    link: 'text-xs text-cyan-300 hover:text-cyan-200 hover:underline underline-offset-2 rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 transition-colors',
    footerText: 'text-xs text-slate-300 mt-4 text-center',
    footerLink: 'text-cyan-300 font-medium hover:underline rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400',
    paragraph: 'text-xs text-slate-300 leading-relaxed',
    select: 'bg-slate-900/90 border border-slate-600 text-white text-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 focus-visible:border-cyan-400 cursor-pointer',
    option: 'bg-[#0b0f19] text-white',
    brandBg: 'bg-gradient-to-br from-cyan-600 to-blue-700 shadow-lg shadow-cyan-500/25 ring-1 ring-white/20',
    brandIcon: 'text-white',
    brandText: 'text-xs font-semibold tracking-wide text-slate-200',
    heroBg: 'bg-gradient-to-br from-slate-900 via-cyan-950/50 to-indigo-950/70 border border-white/10',
    heroIcon: 'text-cyan-300',
    heroText: 'text-xs font-medium text-slate-200',
    fallbackBox: 'bg-slate-900/80 border border-white/10 text-slate-200',
  },
  clean_light: {
    pageBg: 'min-h-screen bg-gradient-to-br from-slate-50 via-blue-50/40 to-indigo-50/50 flex items-center justify-center p-4',
    card: 'rounded-2xl bg-white border border-slate-200 shadow-xl text-slate-900',
    nestedCard: 'rounded-2xl bg-slate-50 border border-slate-200 shadow-sm',
    heading: 'text-2xl font-bold tracking-tight text-slate-900',
    subtitle: 'text-sm text-slate-600 mt-1',
    label: 'block text-xs font-medium text-slate-800',
    input: 'bg-white border border-slate-300 text-slate-900 text-xs placeholder-slate-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 focus-visible:border-blue-600 transition-all',
    inputIcon: 'text-slate-600',
    eyeBtn: 'text-slate-600 hover:text-blue-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 rounded-md p-1',
    primaryBtn: 'bg-blue-700 hover:bg-blue-800 text-white font-semibold text-xs shadow-md shadow-blue-500/20 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 focus-visible:ring-offset-2 focus-visible:ring-offset-white transition-all cursor-pointer',
    secondaryBtn: 'border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 font-semibold text-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 transition-all cursor-pointer',
    checkbox: 'w-4 h-4 rounded bg-white border-slate-400 accent-blue-700 text-blue-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 cursor-pointer',
    checkboxLabel: 'flex items-center gap-2.5 text-xs text-slate-700 cursor-pointer',
    link: 'text-xs text-blue-700 hover:text-blue-800 hover:underline underline-offset-2 rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 transition-colors',
    footerText: 'text-xs text-slate-600 mt-4 text-center',
    footerLink: 'text-blue-700 font-medium hover:underline rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600',
    paragraph: 'text-xs text-slate-700 leading-relaxed',
    select: 'bg-white border border-slate-300 text-slate-900 text-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 focus-visible:border-blue-600 cursor-pointer',
    option: 'bg-white text-slate-900',
    brandBg: 'bg-gradient-to-br from-blue-600 to-indigo-700 shadow-lg shadow-blue-500/25 ring-1 ring-blue-600/20',
    brandIcon: 'text-white',
    brandText: 'text-xs font-semibold tracking-wide text-slate-700',
    heroBg: 'bg-gradient-to-br from-slate-100 via-blue-50 to-indigo-50 border border-slate-200',
    heroIcon: 'text-blue-700',
    heroText: 'text-xs font-medium text-slate-700',
    fallbackBox: 'bg-slate-50 border border-slate-300 text-slate-800',
  },
  vibrant_brand: {
    pageBg: 'min-h-screen bg-gradient-to-br from-violet-900 via-fuchsia-800 to-rose-700 flex items-center justify-center p-4',
    card: 'rounded-2xl bg-slate-950/40 backdrop-blur-2xl border border-white/25 shadow-2xl text-white',
    nestedCard: 'rounded-2xl bg-slate-950/30 border border-white/20 shadow-lg',
    heading: 'text-2xl font-bold tracking-tight text-white',
    subtitle: 'text-sm text-white/90 mt-1',
    label: 'block text-xs font-medium text-white',
    input: 'bg-slate-950/35 border border-white/30 text-white text-xs placeholder-white/75 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300 focus-visible:border-amber-200 transition-all',
    inputIcon: 'text-white/90',
    eyeBtn: 'text-white/90 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300 rounded-md p-1',
    primaryBtn: 'bg-gradient-to-r from-fuchsia-700 via-pink-700 to-purple-800 hover:from-fuchsia-600 hover:via-pink-600 hover:to-purple-700 text-white font-semibold text-xs shadow-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300 focus-visible:ring-offset-2 focus-visible:ring-offset-purple-950 transition-all cursor-pointer',
    secondaryBtn: 'border border-white/35 bg-white/10 hover:bg-white/20 text-white font-semibold text-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300 transition-all cursor-pointer',
    checkbox: 'w-4 h-4 rounded bg-slate-950/35 border-white/40 accent-amber-300 text-amber-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300 cursor-pointer',
    checkboxLabel: 'flex items-center gap-2.5 text-xs text-white cursor-pointer',
    link: 'text-xs text-amber-200 hover:text-white hover:underline underline-offset-2 rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300 transition-colors',
    footerText: 'text-xs text-white/90 mt-4 text-center',
    footerLink: 'text-amber-200 font-medium hover:underline rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300',
    paragraph: 'text-xs text-white/90 leading-relaxed',
    select: 'bg-slate-950/35 border border-white/30 text-white text-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300 focus-visible:border-amber-200 cursor-pointer',
    option: 'bg-violet-950 text-white',
    brandBg: 'bg-gradient-to-br from-fuchsia-600 to-violet-700 shadow-lg shadow-fuchsia-900/40 ring-1 ring-white/30',
    brandIcon: 'text-white',
    brandText: 'text-xs font-semibold tracking-wide text-white/95',
    heroBg: 'bg-gradient-to-br from-violet-950/80 via-fuchsia-900/70 to-rose-900/70 border border-white/25',
    heroIcon: 'text-amber-200',
    heroText: 'text-xs font-medium text-white',
    fallbackBox: 'bg-slate-950/35 border border-white/25 text-white',
  },
};

export function normalizeThemeName(theme) {
  const t = String(theme || 'modern_dark').trim().toLowerCase().replace(/[- ]/g, '_');
  if (THEME_PALETTES[t]) return t;
  if (t.includes('light')) return 'clean_light';
  if (t.includes('vibrant') || t.includes('brand') || t.includes('purple')) return 'vibrant_brand';
  return 'modern_dark';
}

function getPalette(theme) {
  return THEME_PALETTES[normalizeThemeName(theme)];
}

function makeStateVar(labelText, inputType, usedVars) {
  let base;
  if (inputType === 'email' && !usedVars.has('email')) {
    base = 'email';
  } else if (inputType === 'password' && !usedVars.has('password')) {
    base = 'password';
  } else {
    const words = (labelText || '').match(/[a-zA-Z0-9]+/g) || [];
    base = words.length > 0
      ? words[0].toLowerCase() + words.slice(1).map(w => w.charAt(0).toUpperCase() + w.slice(1)).join('')
      : 'fieldValue';
    if (/^\d/.test(base)) base = `field${base}`;
    if (['const', 'let', 'var', 'function', 'return', 'class', 'showPassword'].includes(base)) {
      base = `${base}Value`;
    }
  }
  let candidate = base;
  let suffix = 2;
  while (usedVars.has(candidate)) {
    candidate = `${base}${suffix}`;
    suffix += 1;
  }
  usedVars.add(candidate);
  const setter = `set${candidate.charAt(0).toUpperCase()}${candidate.slice(1)}`;
  return { varName: candidate, setterName: setter };
}

function makeFieldId(prefix, labelText, idx = 0) {
  const slug = String(labelText || prefix)
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '');
  return slug ? `${slug}-${idx}` : `${prefix}-${idx}`;
}

function svgInputIcon(attr, inputType, iconCls) {
  const props = `${attr}="w-4 h-4 ${iconCls} shrink-0" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"`;
  if (inputType === 'email') {
    return `<svg ${props}><rect x="2" y="4" width="20" height="16" rx="2" /><path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7" /></svg>`;
  }
  if (inputType === 'password') {
    return `<svg ${props}><rect x="3" y="11" width="18" height="11" rx="2" ry="2" /><path d="M7 11V7a5 5 0 0 1 10 0v4" /></svg>`;
  }
  if (inputType === 'search') {
    return `<svg ${props}><circle cx="11" cy="11" r="8" /><path d="m21 21-4.3-4.3" /></svg>`;
  }
  if (inputType === 'tel') {
    return `<svg ${props}><path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z" /></svg>`;
  }
  return `<svg ${props}><path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2" /><circle cx="12" cy="7" r="4" /></svg>`;
}

function svgButtonIcon(attr, text) {
  const low = (text || '').toLowerCase();
  const props = `${attr}="w-4 h-4 shrink-0" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"`;
  if (low.includes('generate') || low.includes('create') || low.includes('ai') || low.includes('sparkle')) {
    return `<svg ${props}><path d="m12 3-1.912 5.813a2 2 0 0 1-1.275 1.275L3 12l5.813 1.912a2 2 0 0 1 1.275 1.275L12 21l1.912-5.813a2 2 0 0 1 1.275-1.275L21 12l-5.813-1.912a2 2 0 0 1-1.275-1.275L12 3Z" /></svg>`;
  }
  if (low.includes('save') || low.includes('update')) {
    return `<svg ${props}><path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z" /><polyline points="17 21 17 13 7 13 7 21" /><polyline points="7 3 7 8 15 8" /></svg>`;
  }
  return `<svg ${props}><path d="M5 12h14" /><path d="m12 5 7 7-7 7" /></svg>`;
}

function inferContextButtonLabel(customText, isSecondary, inRow, idx, formCtx = {}) {
  if (customText) {
    const low = customText.trim().toLowerCase();
    if (!/^(button|btn)\s*\d+$/.test(low) && !RAW_PLACEHOLDER_NOISE.has(low)) {
      return customText;
    }
  }
  if (isSecondary) {
    const sec = ['Cancel', 'Reset', 'Back', 'Dismiss'];
    return sec[idx % sec.length];
  }
  if (formCtx.hasPassword && formCtx.hasEmail) return 'Sign In';
  if (formCtx.hasPassword) return 'Continue';
  if (inRow) {
    const rowLabels = ['Save Changes', 'Submit', 'Continue', 'Confirm'];
    return rowLabels[idx % rowLabels.length];
  }
  const labels = ['Continue', 'Sign In', 'Save Changes', 'Submit', 'Get Started'];
  return labels[idx % labels.length];
}

function cleanOcrTextValue(raw) {
  if (raw === null || raw === undefined) return null;
  const cleaned = String(raw).replace(/\s+/g, ' ').trim().replace(/^[ ._\-|~`'":;,\[\](){}\\/]+|[ ._\-|~`'":;,\[\](){}\\/]+$/g, '');
  if (!cleaned) return null;
  const nonAlnum = (cleaned.match(/[^a-zA-Z0-9 .@_\-?!'•*]/g) || []).length;
  if (cleaned.length > 50 || (cleaned.length > 4 && nonAlnum / cleaned.length > 0.35)) {
    return null;
  }
  if (RAW_PLACEHOLDER_NOISE.has(cleaned.toLowerCase())) {
    return null;
  }
  return cleaned;
}

function inferHeadingSubtitle(headingText, explicitSubtitle = null) {
  if (explicitSubtitle && String(explicitSubtitle).trim()) {
    return String(explicitSubtitle).trim();
  }
  const h = (headingText || '').toLowerCase();
  if (h.includes('welcome back') || h.includes('sign in') || h.includes('log in') || h.includes('login')) {
    return 'Sign in to continue to your account';
  }
  if (h.includes('create account') || h.includes('sign up') || h.includes('get started') || h.includes('register')) {
    return 'Get started with your free workspace';
  }
  if (h.includes('dashboard') || h.includes('analytics') || h.includes('overview')) {
    return 'Real-time metrics and workspace activity';
  }
  return null;
}

function isFooterPromptText(text) {
  if (!text) return false;
  const low = text.toLowerCase();
  return (
    low.includes("don't have an account") ||
    low.includes('already have an account') ||
    low.includes('new here?') ||
    low.includes('need an account')
  );
}

const COMPONENT_TYPE_LABEL_NOISE = new Set([
  'textbox', 'text_box', 'input', 'textfield', 'input_field',
  'button', 'btn', 'submit', 'heading', 'header', 'title',
  'checkbox', 'check_box', 'radiobutton', 'radio_button', 'radio',
  'select', 'dropdown', 'link', 'anchor', 'footerlink', 'footer_link',
  'paragraph', 'label', 'image', 'brandheader', 'heroimage',
]);

function resolveInputFields(el, idx = 0) {
  let rawLabel = el.label_above;
  if (!rawLabel && el.label && !COMPONENT_TYPE_LABEL_NOISE.has(String(el.label).toLowerCase())) {
    rawLabel = el.label;
  }
  const cleanLabel = cleanOcrTextValue(rawLabel);
  const cleanPlaceholder = cleanOcrTextValue(el.placeholder);
  const cleanText = cleanOcrTextValue(el.text);

  const candidatePh = cleanPlaceholder || cleanText || '';
  let inputType = 'text';
  const explicitType = (el.type || '').toLowerCase();
  if (['email', 'password', 'number', 'tel', 'search', 'text'].includes(explicitType)) {
    inputType = explicitType;
  } else if (candidatePh.toLowerCase().includes('email') || candidatePh.includes('@') || (cleanLabel && cleanLabel.toLowerCase().includes('email'))) {
    inputType = 'email';
  } else if (candidatePh.toLowerCase().includes('password') || (cleanLabel && cleanLabel.toLowerCase().includes('password'))) {
    inputType = 'password';
  } else if (candidatePh.toLowerCase().includes('phone') || (cleanLabel && cleanLabel.toLowerCase().includes('phone'))) {
    inputType = 'tel';
  } else if (candidatePh.toLowerCase().includes('search') || (cleanLabel && cleanLabel.toLowerCase().includes('search'))) {
    inputType = 'search';
  }

  let labelText = cleanLabel;
  if (!labelText) {
    if (inputType === 'email') labelText = 'Email Address';
    else if (inputType === 'password') labelText = 'Password';
    else if (inputType === 'tel') labelText = 'Phone Number';
    else if (inputType === 'search') labelText = 'Search';
    else if (cleanText && cleanText.split(' ').length <= 3 && !cleanText.includes('@')) {
      labelText = cleanText;
    } else {
      const defaults = [
        ['Email Address', 'email', 'alex@company.com'],
        ['Password', 'password', '••••••••'],
        ['Full Name', 'text', 'Alex Morgan'],
        ['Workspace Name', 'text', 'Acme Studio'],
      ];
      const pick = defaults[idx % defaults.length];
      labelText = pick[0];
      if (!el.type) inputType = pick[1];
    }
  }

  let placeholder = cleanPlaceholder;
  if (!placeholder) {
    if (cleanText && cleanText.toLowerCase() !== labelText.toLowerCase()) {
      placeholder = cleanText;
    } else if (inputType === 'email') {
      placeholder = 'alex@company.com';
    } else if (inputType === 'password') {
      placeholder = '••••••••';
    } else if (inputType === 'tel') {
      placeholder = '+1 (555) 234-5678';
    } else if (inputType === 'search') {
      placeholder = 'Search workspace...';
    } else {
      placeholder = `Enter ${labelText.toLowerCase()}...`;
    }
  }

  return { labelText, inputType, placeholder };
}

function renderBrandOrHeroImage(el, attr, type, theme = 'modern_dark') {
  const pal = getPalette(theme);
  const ctx = (el.context || '').toLowerCase();
  const isSmallSquare = Boolean(el.w && el.h && el.h > 0 && (el.w / el.h >= 0.55 && el.w / el.h <= 1.75) && el.w <= 180 && el.h <= 160);
  const isLogo = type.includes('brand') || ctx === 'auth_logo' || (isSmallSquare && !type.includes('hero') && ctx !== 'banner');
  const cleanBrand = cleanOcrTextValue(el.brand_name) || cleanOcrTextValue(el.text);

  if (isLogo) {
    const logoLabel = cleanBrand ? `${cleanBrand} logo` : 'Brand logo';
    const brandSpan = cleanBrand
      ? `\n  <span ${attr}="${pal.brandText}">${cleanBrand}</span>`
      : '';
    return `<div ${attr}="flex flex-col items-center text-center space-y-2 pb-1">
  <div role="img" aria-label="${logoLabel}" ${attr}="w-12 h-12 rounded-2xl ${pal.brandBg} flex items-center justify-center">
    <svg aria-hidden="true" ${attr}="w-6 h-6 ${pal.brandIcon}" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M12 2L2 7l10 5 10-5-10-5z" />
      <path d="M2 17l10 5 10-5" />
      <path d="M2 12l10 5 10-5" />
    </svg>
  </div>${brandSpan}
</div>`;
  }

  const caption = cleanBrand || 'Workspace Preview';
  return `<div role="img" aria-label="${caption}" ${attr}="relative w-full aspect-video rounded-2xl overflow-hidden ${pal.heroBg} shadow-inner flex items-center justify-center p-6">
  <div aria-hidden="true" ${attr}="absolute -top-10 -left-10 w-36 h-36 rounded-full bg-cyan-500/20 blur-2xl" />
  <div aria-hidden="true" ${attr}="absolute -bottom-10 -right-10 w-40 h-40 rounded-full bg-blue-600/20 blur-2xl" />
  <div ${attr}="relative z-10 flex flex-col items-center text-center gap-2">
    <div ${attr}="w-10 h-10 rounded-xl bg-white/10 border border-white/15 backdrop-blur-md flex items-center justify-center">
      <svg aria-hidden="true" ${attr}="w-5 h-5 ${pal.heroIcon}" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <rect x="3" y="3" width="18" height="18" rx="3" />
        <circle cx="8.5" cy="8.5" r="1.5" />
        <path d="M21 15l-5-5L5 21" />
      </svg>
    </div>
    <span ${attr}="${pal.heroText}">${caption}</span>
  </div>
</div>`;
}

function renderFooterLink(el, attr, theme = 'modern_dark') {
  const pal = getPalette(theme);
  const raw = (el.text || "Don't have an account?").trim();
  let prefix = raw;
  let hi = (el.highlight_text || '').trim();
  if (!hi && raw.includes('?')) {
    const parts = raw.split('?');
    prefix = `${parts[0].trim()}?`;
    hi = parts.slice(1).join('?').trim() || 'Sign Up';
  } else if (!hi) {
    const ctas = ['Sign Up', 'Sign In', 'Log In', 'Register', 'Create one'];
    const found = ctas.find(c => raw.toLowerCase().includes(c.toLowerCase()));
    if (found) {
      const idx = raw.toLowerCase().lastIndexOf(found.toLowerCase());
      prefix = raw.slice(0, idx).trim();
      hi = raw.slice(idx).trim();
    } else {
      hi = 'Sign Up';
    }
  }
  const href = el.href || '#signup';
  return `<p ${attr}="${pal.footerText}">
  ${prefix} <a href="${href}" ${attr}="${pal.footerLink}">${hi}</a>
</p>`;
}

function renderElement(
  el,
  isJsx = true,
  inRow = false,
  isSecondaryBtn = false,
  idx = 0,
  theme = 'modern_dark',
  stateTracker = null,
  formCtx = {}
) {
  const pal = getPalette(theme);
  const type = (el.name || 'TextBox').toLowerCase().replace(/[- ]/g, '_');
  const attr = isJsx ? 'className' : 'class';
  const customText = cleanOcrTextValue(el.text) || '';

  // 0. FooterLink
  if (['footerlink', 'footer_link', 'footer'].includes(type) || isFooterPromptText(el.text)) {
    return renderFooterLink(el, attr, theme);
  }

  // 1. Heading
  if (['heading', 'title', 'header'].includes(type)) {
    const text = customText || 'Sign In to Workspace';
    const subtitle = inferHeadingSubtitle(text, el.subtitle);
    const headingTag = `<h2 ${attr}="${pal.heading}">${text}</h2>`;
    if (subtitle) {
      return `<div ${attr}="space-y-1">\n  ${headingTag}\n  <p ${attr}="${pal.subtitle}">${subtitle}</p>\n</div>`;
    }
    return headingTag;
  }

  // 2. Button
  if (['button', 'btn', 'submit'].includes(type)) {
    const isSecondary = isSecondaryBtn || el.variant === 'secondary';
    const text = inferContextButtonLabel(customText, isSecondary, inRow, idx, formCtx);
    if (isSecondary) {
      return `<button type="button" ${attr}="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl ${pal.secondaryBtn}">${text}</button>`;
    }
    const wCls = inRow ? '' : 'w-full ';
    const btnIcon = svgButtonIcon(attr, text);
    return `<button type="button" ${attr}="${wCls}inline-flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl ${pal.primaryBtn}">${btnIcon}${text}</button>`;
  }

  // 3. TextBox / Input (always explicit <label htmlFor> bound to <input id>)
  if (['textbox', 'input', 'input_field', 'textfield'].includes(type)) {
    const { labelText, inputType, placeholder } = resolveInputFields(el, idx);
    const labelForAttr = isJsx ? 'htmlFor' : 'for';
    const fieldId = makeFieldId(inputType || 'input', labelText, idx);
    const containerW = inRow ? 'flex-1 w-full' : 'w-full';
    const iconSvg = svgInputIcon(attr, inputType, pal.inputIcon);

    if (isJsx && stateTracker) {
      const { varName, setterName } = makeStateVar(labelText, inputType, stateTracker.usedVars);
      stateTracker.inputs.push({ varName, setterName });

      if (inputType === 'password') {
        stateTracker.hasPassword = true;
        return `<div className="${containerW} space-y-1.5">
  <label htmlFor="${fieldId}" className="${pal.label}">${labelText}</label>
  <div className="relative flex items-center">
    <span className="absolute left-3.5 pointer-events-none flex items-center">${iconSvg}</span>
    <input id="${fieldId}" type={showPassword ? "text" : "password"} value={${varName}} onChange={(e) => ${setterName}(e.target.value)} placeholder="${placeholder}" className="w-full pl-10 pr-10 py-2.5 rounded-xl ${pal.input}" />
    <button type="button" onClick={() => setShowPassword((prev) => !prev)} aria-label={showPassword ? "Hide password" : "Show password"} aria-pressed={showPassword} className="absolute right-2.5 flex items-center justify-center ${pal.eyeBtn} transition-colors cursor-pointer">
      {showPassword ? (
        <svg aria-hidden="true" className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24" /><line x1="1" y1="1" x2="23" y2="23" /></svg>
      ) : (
        <svg aria-hidden="true" className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" /><circle cx="12" cy="12" r="3" /></svg>
      )}
    </button>
  </div>
</div>`;
      }

      return `<div className="${containerW} space-y-1.5">
  <label htmlFor="${fieldId}" className="${pal.label}">${labelText}</label>
  <div className="relative flex items-center">
    <span className="absolute left-3.5 pointer-events-none flex items-center">${iconSvg}</span>
    <input id="${fieldId}" type="${inputType}" value={${varName}} onChange={(e) => ${setterName}(e.target.value)} placeholder="${placeholder}" className="w-full pl-10 pr-3.5 py-2.5 rounded-xl ${pal.input}" />
  </div>
</div>`;
    }

    return `<div ${attr}="${containerW} space-y-1.5">
  <label ${labelForAttr}="${fieldId}" ${attr}="${pal.label}">${labelText}</label>
  <div ${attr}="relative flex items-center">
    <span ${attr}="absolute left-3.5 pointer-events-none flex items-center">${iconSvg}</span>
    <input id="${fieldId}" type="${inputType}" placeholder="${placeholder}" ${attr}="w-full pl-10 pr-3.5 py-2.5 rounded-xl ${pal.input}" />
  </div>
</div>`;
  }

  // 4. Paragraph
  if (['paragraph', 'desc', 'description'].includes(type)) {
    const text = customText || 'Turn your hand-drawn wireframes into production-ready UI components instantly.';
    return `<p ${attr}="${pal.paragraph}">${text}</p>`;
  }

  // 5. Label
  if (['label', 'text'].includes(type)) {
    const text = customText || 'Email Address';
    return `<label ${attr}="${pal.label}">${text}</label>`;
  }

  // 6. CheckBox
  if (['checkbox', 'check_box'].includes(type)) {
    const text = customText || 'Remember me';
    const labelForAttr = isJsx ? 'htmlFor' : 'for';
    const checkboxId = makeFieldId('checkbox', text, idx);
    return `<label ${labelForAttr}="${checkboxId}" ${attr}="${pal.checkboxLabel}">
  <input id="${checkboxId}" type="checkbox" ${attr}="${pal.checkbox}" />
  <span>${text}</span>
</label>`;
  }

  // 7. RadioButton
  if (['radiobutton', 'radio_button', 'radio'].includes(type)) {
    const text = customText || 'Standard Option';
    const labelForAttr = isJsx ? 'htmlFor' : 'for';
    const radioId = makeFieldId('radio', text, idx);
    return `<label ${labelForAttr}="${radioId}" ${attr}="${pal.checkboxLabel}">
  <input id="${radioId}" type="radio" name="wireframe_radio_group" ${attr}="${pal.checkbox.replace('rounded ', '')}" />
  <span>${text}</span>
</label>`;
  }

  // 8. Image / BrandHeader / HeroImage
  if (['image', 'img', 'photo', 'image_placeholder', 'brandheader', 'brand_header', 'heroimage', 'hero_image'].includes(type)) {
    return renderBrandOrHeroImage(el, attr, type, theme);
  }

  // 9. Select
  if (['select', 'dropdown'].includes(type)) {
    const opt = customText || 'Choose workspace role...';
    const labelForAttr = isJsx ? 'htmlFor' : 'for';
    const rawSelectLabel = el.label_above || (el.label && !COMPONENT_TYPE_LABEL_NOISE.has(String(el.label).toLowerCase()) ? el.label : '');
    const selectLabel = cleanOcrTextValue(rawSelectLabel) || cleanText || 'Select Option';
    const selectId = makeFieldId('select', selectLabel, idx);
    return `<div ${attr}="relative w-full space-y-1.5">
  <label ${labelForAttr}="${selectId}" ${attr}="${pal.label}">${selectLabel}</label>
  <select id="${selectId}" ${attr}="w-full px-3.5 py-2.5 rounded-xl ${pal.select} appearance-none">
    <option value="" disabled selected>${opt}</option>
    <option value="admin" ${attr}="${pal.option}">Workspace Admin</option>
    <option value="member" ${attr}="${pal.option}">Team Member</option>
  </select>
</div>`;
  }

  // 10. Link
  if (['link', 'anchor'].includes(type)) {
    const text = customText || 'Forgot Password?';
    const href = el.href || '#details';
    return `<a href="${href}" ${attr}="${pal.link}">${text}</a>`;
  }

  // Fallback
  const fallbackTitle = customText || (el.name && !RAW_PLACEHOLDER_NOISE.has(el.name.toLowerCase()) ? el.name : 'Workspace Panel');
  return `<div ${attr}="p-3 rounded-xl ${pal.fallbackBox} text-xs">${fallbackTitle}</div>`;
}

/**
 * Deterministically generates interactive React JSX and Tailwind markup from an elements array.
 */
export function generateJsxAndTailwind(elements, projectName = 'Synthesized Wireframe', theme = 'modern_dark') {
  const activeTheme = normalizeThemeName(theme);
  const pal = getPalette(activeTheme);
  const componentName = sanitizeComponentName(projectName);
  const clusters = clusterElementsIntoRows(elements);

  const formCtx = {
    hasPassword: (elements || []).some(el => {
      const s = `${el.type || ''} ${el.text || ''} ${el.label_above || ''} ${el.placeholder || ''}`.toLowerCase();
      return s.includes('password');
    }),
    hasEmail: (elements || []).some(el => {
      const s = `${el.type || ''} ${el.text || ''} ${el.label_above || ''} ${el.placeholder || ''}`.toLowerCase();
      return s.includes('email') || s.includes('@');
    }),
  };

  const stateTracker = {
    usedVars: new Set(),
    inputs: [],
    hasPassword: false,
  };

  const jsxLines = [];
  const twLines = [];
  let inputIdx = 0;

  for (const cluster of clusters) {
    if (cluster.is_row) {
      if (cluster.is_all_buttons) {
        jsxLines.push('      <div className="flex items-center justify-end gap-3 w-full pt-2">');
        twLines.push('  <div class="flex items-center justify-end gap-3 w-full pt-2">');
        cluster.elements.forEach((el, idx) => {
          const isSecondary = idx === 0 && cluster.elements.length > 1;
          jsxLines.push(`        ${renderElement(el, true, true, isSecondary, idx, activeTheme, stateTracker, formCtx)}`);
          twLines.push(`    ${renderElement(el, false, true, isSecondary, idx, activeTheme, null, formCtx)}`);
        });
        jsxLines.push('      </div>');
        twLines.push('  </div>');
      } else if (cluster.elements.some(e => ['checkbox', 'check_box'].includes((e.name || '').toLowerCase()))) {
        jsxLines.push('      <div className="flex items-center justify-between py-1">');
        twLines.push('  <div class="flex items-center justify-between py-1">');
        cluster.elements.forEach((el, idx) => {
          jsxLines.push(`        ${renderElement(el, true, true, false, idx, activeTheme, stateTracker, formCtx)}`);
          twLines.push(`    ${renderElement(el, false, true, false, idx, activeTheme, null, formCtx)}`);
        });
        jsxLines.push('      </div>');
        twLines.push('  </div>');
      } else {
        jsxLines.push('      <div className="flex flex-col sm:flex-row items-center gap-4 w-full">');
        twLines.push('  <div class="flex flex-col sm:flex-row items-center gap-4 w-full">');
        cluster.elements.forEach((el) => {
          const idx = inputIdx++;
          jsxLines.push(`        ${renderElement(el, true, true, false, idx, activeTheme, stateTracker, formCtx)}`);
          twLines.push(`    ${renderElement(el, false, true, false, idx, activeTheme, null, formCtx)}`);
        });
        jsxLines.push('      </div>');
        twLines.push('  </div>');
      }
    } else {
      const idx = inputIdx++;
      jsxLines.push(`      ${renderElement(cluster.element, true, false, false, idx, activeTheme, stateTracker, formCtx)}`);
      twLines.push(`  ${renderElement(cluster.element, false, false, false, idx, activeTheme, null, formCtx)}`);
    }
  }

  const innerMarkup = jsxLines.join('\n');
  const hasHooks = stateTracker.inputs.length > 0 || stateTracker.hasPassword;
  const importLine = hasHooks ? 'import React, { useState } from "react";' : 'import React from "react";';
  const hooksLines = stateTracker.inputs.map(
    ({ varName, setterName }) => `  const [${varName}, ${setterName}] = useState("");`
  );
  if (stateTracker.hasPassword) {
    hooksLines.push('  const [showPassword, setShowPassword] = useState(false);');
  }
  const hooksBlock = hooksLines.length > 0 ? `${hooksLines.join('\n')}\n\n` : '';

  const jsx = `${importLine}

export default function ${componentName}() {
${hooksBlock}  return (
    <div className="${pal.pageBg}">
      <div className="w-full max-w-md mx-auto p-6 ${pal.card} space-y-4">
${innerMarkup}
      </div>
    </div>
  );
}
`;

  const tailwind = `<div class="${pal.pageBg}">
  <div class="w-full max-w-md mx-auto p-6 ${pal.card} space-y-4">
${twLines.join('\n')}
  </div>
</div>`;

  return {
    jsx,
    tailwind,
    json: JSON.stringify(elements, null, 2),
    framework: 'React + Tailwind',
    theme: activeTheme,
  };
}
