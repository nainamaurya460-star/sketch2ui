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
  'action button', 'button', 'container', 'card',
]);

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

function resolveInputFields(el, idx = 0) {
  let rawLabel = el.label_above;
  if (!rawLabel && el.label && !['textbox', 'input', 'textfield', 'input_field'].includes(el.label.toLowerCase())) {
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
        ['Email Address', 'email', 'you@example.com'],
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
      placeholder = 'you@example.com';
    } else if (inputType === 'password') {
      placeholder = '••••••••';
    } else if (inputType === 'tel') {
      placeholder = '+1 (555) 000-0000';
    } else if (inputType === 'search') {
      placeholder = 'Search...';
    } else {
      placeholder = `Enter ${labelText.toLowerCase()}...`;
    }
  }

  return { labelText, inputType, placeholder };
}

function renderBrandOrHeroImage(el, attr, type) {
  const ctx = (el.context || '').toLowerCase();
  const isSmallSquare = Boolean(el.w && el.h && el.h > 0 && (el.w / el.h >= 0.55 && el.w / el.h <= 1.75) && el.w <= 180 && el.h <= 160);
  const isLogo = type.includes('brand') || ctx === 'auth_logo' || (isSmallSquare && !type.includes('hero') && ctx !== 'banner');
  const cleanBrand = cleanOcrTextValue(el.brand_name) || cleanOcrTextValue(el.text);

  if (isLogo) {
    const brandSpan = cleanBrand
      ? `\n  <span ${attr}="text-xs font-semibold tracking-wide text-slate-300">${cleanBrand}</span>`
      : '';
    return `<div ${attr}="flex flex-col items-center text-center space-y-2 pb-1">
  <div ${attr}="w-12 h-12 rounded-2xl bg-gradient-to-br from-cyan-500 to-blue-600 flex items-center justify-center shadow-lg shadow-cyan-500/25 ring-1 ring-white/20">
    <svg ${attr}="w-6 h-6 text-slate-950" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M12 2L2 7l10 5 10-5-10-5z" />
      <path d="M2 17l10 5 10-5" />
      <path d="M2 12l10 5 10-5" />
    </svg>
  </div>${brandSpan}
</div>`;
  }

  const caption = cleanBrand || 'Featured Visual';
  return `<div ${attr}="relative w-full aspect-video rounded-2xl overflow-hidden bg-gradient-to-br from-slate-900 via-cyan-950/50 to-indigo-950/70 border border-white/10 shadow-inner flex items-center justify-center p-6">
  <div ${attr}="absolute -top-10 -left-10 w-36 h-36 rounded-full bg-cyan-500/20 blur-2xl" />
  <div ${attr}="absolute -bottom-10 -right-10 w-40 h-40 rounded-full bg-blue-600/20 blur-2xl" />
  <div ${attr}="relative z-10 flex flex-col items-center text-center gap-2">
    <div ${attr}="w-10 h-10 rounded-xl bg-white/10 border border-white/15 backdrop-blur-md flex items-center justify-center">
      <svg ${attr}="w-5 h-5 text-cyan-400" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <rect x="3" y="3" width="18" height="18" rx="3" />
        <circle cx="8.5" cy="8.5" r="1.5" />
        <path d="M21 15l-5-5L5 21" />
      </svg>
    </div>
    <span ${attr}="text-xs font-medium text-slate-300">${caption}</span>
  </div>
</div>`;
}

function renderFooterLink(el, attr) {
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
  return `<p ${attr}="text-xs text-slate-400 mt-4 text-center">
  ${prefix} <a href="${href}" ${attr}="text-cyan-400 font-medium hover:underline">${hi}</a>
</p>`;
}

function renderElement(el, isJsx = true, inRow = false, isSecondaryBtn = false, idx = 0) {
  const type = (el.name || 'TextBox').toLowerCase().replace(/[- ]/g, '_');
  const attr = isJsx ? 'className' : 'class';
  const customText = cleanOcrTextValue(el.text) || '';

  // 0. FooterLink
  if (['footerlink', 'footer_link', 'footer'].includes(type) || isFooterPromptText(el.text)) {
    return renderFooterLink(el, attr);
  }

  // 1. Heading
  if (['heading', 'title', 'header'].includes(type)) {
    const text = customText || 'Welcome Back';
    const subtitle = inferHeadingSubtitle(text, el.subtitle);
    const headingTag = `<h2 ${attr}="text-2xl font-bold tracking-tight text-white">${text}</h2>`;
    if (subtitle) {
      return `<div ${attr}="space-y-1">\n  ${headingTag}\n  <p ${attr}="text-sm text-slate-400 mt-1">${subtitle}</p>\n</div>`;
    }
    return headingTag;
  }

  // 2. Button
  if (['button', 'btn', 'submit'].includes(type)) {
    const isSecondary = isSecondaryBtn || el.variant === 'secondary';
    if (isSecondary) {
      const text = customText || 'Cancel';
      return `<button ${attr}="px-4 py-2.5 rounded-xl border border-white/10 hover:bg-white/5 text-zinc-300 font-semibold text-xs transition-all cursor-pointer">${text}</button>`;
    } else {
      const text = customText || 'Continue';
      const wCls = inRow ? '' : 'w-full ';
      return `<button ${attr}="${wCls}py-2.5 px-4 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-slate-950 font-semibold text-xs shadow-lg shadow-cyan-500/20 transition-all cursor-pointer">${text}</button>`;
    }
  }

  // 3. TextBox / Input (always explicit <label> above <input>)
  if (['textbox', 'input', 'input_field', 'textfield'].includes(type)) {
    const { labelText, inputType, placeholder } = resolveInputFields(el, idx);
    const containerW = inRow ? 'flex-1 w-full' : 'w-full';
    return `<div ${attr}="${containerW} space-y-1.5">\n  <label ${attr}="block text-xs font-medium text-zinc-300">${labelText}</label>\n  <input type="${inputType}" placeholder="${placeholder}" ${attr}="w-full px-3.5 py-2.5 rounded-xl bg-white/5 border border-white/10 text-white text-xs placeholder-zinc-500 focus:outline-none focus:ring-2 focus:ring-cyan-500/40 focus:border-cyan-400 transition-all" />\n</div>`;
  }

  // 4. Paragraph
  if (['paragraph', 'desc', 'description'].includes(type)) {
    const text = customText || 'Turn your hand-drawn wireframes into production-ready UI components instantly.';
    return `<p ${attr}="text-xs text-slate-400 leading-relaxed">${text}</p>`;
  }

  // 5. Label
  if (['label', 'text'].includes(type)) {
    const text = customText || 'Email Address';
    return `<label ${attr}="block text-xs font-medium text-zinc-300">${text}</label>`;
  }

  // 6. CheckBox
  if (['checkbox', 'check_box'].includes(type)) {
    const text = customText || 'Remember me';
    return `<label ${attr}="flex items-center gap-2.5 text-xs text-zinc-300 cursor-pointer">
  <input type="checkbox" ${attr}="w-4 h-4 rounded bg-white/5 border-white/10 accent-cyan-500 text-cyan-500 focus:ring-2 focus:ring-cyan-500/40 cursor-pointer" />
  <span>${text}</span>
</label>`;
  }

  // 7. RadioButton
  if (['radiobutton', 'radio_button', 'radio'].includes(type)) {
    const text = customText || 'Standard Option';
    return `<label ${attr}="flex items-center gap-2.5 text-xs text-zinc-300 cursor-pointer">
  <input type="radio" name="wireframe_radio_group" ${attr}="w-4 h-4 bg-white/5 border-white/10 accent-cyan-500 text-cyan-500 focus:ring-2 focus:ring-cyan-500/40 cursor-pointer" />
  <span>${text}</span>
</label>`;
  }

  // 8. Image / BrandHeader / HeroImage
  if (['image', 'img', 'photo', 'image_placeholder', 'brandheader', 'brand_header', 'heroimage', 'hero_image'].includes(type)) {
    return renderBrandOrHeroImage(el, attr, type);
  }

  // 9. Select
  if (['select', 'dropdown'].includes(type)) {
    const opt = customText || 'Select an option...';
    return `<div ${attr}="relative w-full">
  <select ${attr}="w-full px-3.5 py-2.5 rounded-xl bg-white/5 border border-white/10 text-white text-xs appearance-none focus:outline-none focus:ring-2 focus:ring-cyan-500/40 focus:border-cyan-400 cursor-pointer">
    <option value="" disabled selected>${opt}</option>
    <option value="1">Primary Tier</option>
    <option value="2">Secondary Option</option>
  </select>
</div>`;
  }

  // 10. Link
  if (['link', 'anchor'].includes(type)) {
    const text = customText || 'Forgot Password?';
    const href = el.href || '#details';
    return `<a href="${href}" ${attr}="text-xs text-cyan-400 hover:text-cyan-300 hover:underline underline-offset-2 transition-colors">${text}</a>`;
  }

  // Fallback
  return `<div ${attr}="p-3 rounded-xl bg-white/5 border border-white/10 text-xs text-zinc-300">${customText || el.name || 'Component'}</div>`;
}

/**
 * Deterministically generates React JSX and Tailwind markup from an elements array.
 */
export function generateJsxAndTailwind(elements, projectName = 'Synthesized Wireframe') {
  const componentName = sanitizeComponentName(projectName);
  const clusters = clusterElementsIntoRows(elements);

  const lines = [];

  let inputIdx = 0;

  for (const cluster of clusters) {
    if (cluster.is_row) {
      if (cluster.is_all_buttons) {
        // Button row
        lines.push('      <div className="flex items-center justify-end gap-3 w-full pt-2">');
        cluster.elements.forEach((el, idx) => {
          const isSecondary = idx === 0 && cluster.elements.length > 1;
          const rendered = renderElement(el, true, true, isSecondary, idx);
          lines.push(`        ${rendered}`);
        });
        lines.push('      </div>');
      } else if (cluster.elements.some(e => ['checkbox', 'check_box'].includes((e.name || '').toLowerCase()))) {
        // Production Checkbox flex row
        lines.push('      <div className="flex items-center justify-between py-1">');
        cluster.elements.forEach((el, idx) => {
          const rendered = renderElement(el, true, true, false, idx);
          lines.push(`        ${rendered}`);
        });
        lines.push('      </div>');
      } else {
        // Responsive input/element row
        lines.push('      <div className="flex flex-col sm:flex-row items-center gap-4 w-full">');
        cluster.elements.forEach((el) => {
          const rendered = renderElement(el, true, true, false, inputIdx++);
          lines.push(`        ${rendered}`);
        });
        lines.push('      </div>');
      }
    } else {
      const rendered = renderElement(cluster.element, true, false, false, inputIdx++);
      lines.push(`      ${rendered}`);
    }
  }

  const innerMarkup = lines.join('\n');

  const jsx = `import React from "react";

export default function ${componentName}() {
  return (
    <div className="w-full max-w-md mx-auto p-6 rounded-3xl bg-[#090b10]/90 border border-white/10 backdrop-blur-2xl shadow-2xl space-y-4">
${innerMarkup}
    </div>
  );
}
`;

  const tailwind = `<div class="w-full max-w-md mx-auto p-6 rounded-3xl bg-[#090b10]/90 border border-white/10 backdrop-blur-2xl shadow-2xl space-y-4">
${lines.map(line => line.replace(/className=/g, 'class=')).join('\n')}
</div>`;

  return {
    jsx,
    tailwind,
    json: JSON.stringify(elements, null, 2),
    framework: 'React + Tailwind',
  };
}
