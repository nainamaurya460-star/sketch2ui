import React, { useState, useEffect, useRef } from 'react';
import { 
  Sparkles, 
  Plus, 
  Layout, 
  FolderGit2, 
  History, 
  BookOpen, 
  GitBranch, 
  Settings, 
  Layers, 
  Cpu, 
  Download, 
  Monitor, 
  Tablet, 
  Smartphone, 
  Copy, 
  Check, 
  CheckCircle2,
  ArrowLeft,
  FileCode2,
  Save,
  FileArchive,
  Loader2,
  RotateCcw,
  Image as ImageIcon,
  Wand2,
  Menu,
  X,
  Sliders
} from 'lucide-react';
import { saveProject } from '../services/storage';
import { exportProjectZip, createProject, updateProjectApi, getAuthToken, refineUiCode } from '../services/api';
import ComponentInspector from './ComponentInspector';
import { generateJsxAndTailwind, normalizeThemeName, THEME_PALETTES } from '../utils/astCodeGenerator';

const COLOR_MAP = {
  button: 'bg-rose-500',
  checkbox: 'bg-amber-500',
  heading: 'bg-purple-500',
  image: 'bg-emerald-500',
  brandheader: 'bg-emerald-500',
  heroimage: 'bg-emerald-500',
  label: 'bg-indigo-500',
  link: 'bg-pink-500',
  footerlink: 'bg-pink-500',
  paragraph: 'bg-blue-500',
  radiobutton: 'bg-orange-500',
  select: 'bg-teal-500',
  textbox: 'bg-cyan-500',
};

function stripBalancedJsxAttr(markup, attrName) {
  let result = markup;
  const pattern = new RegExp(`\\s+${attrName}=\\{`, 'g');
  let match;
  while ((match = pattern.exec(result)) !== null) {
    const start = match.index;
    let idx = match.index + match[0].length;
    let depth = 1;
    let inQuote = null;
    while (idx < result.length && depth > 0) {
      const ch = result[idx];
      if (inQuote) {
        if (ch === inQuote && result[idx - 1] !== '\\') inQuote = null;
      } else if (ch === '"' || ch === "'" || ch === '`') {
        inQuote = ch;
      } else if (ch === '{') {
        depth += 1;
      } else if (ch === '}') {
        depth -= 1;
      }
      idx += 1;
    }
    if (depth === 0) {
      result = result.slice(0, start) + result.slice(idx);
      pattern.lastIndex = start;
    } else {
      break;
    }
  }
  return result;
}

function extractJsxReturnBody(jsxCode) {
  if (!jsxCode) return '';
  const cleaned = jsxCode.replace(/\{\/\*[\s\S]*?\*\/\}/g, '').trim();

  // Prefer the main exported component's return statement when inline-exported
  const exportIdx = cleaned.search(/\bexport\s+default\s+(?:function\b|\()/);
  const searchArea = exportIdx !== -1 ? cleaned.slice(exportIdx) : cleaned;
  const baseOffset = exportIdx !== -1 ? exportIdx : 0;

  const retMatch = searchArea.match(/\breturn\s*(\()?\s*(?=<)/);
  let body = '';
  if (retMatch) {
    const jsxStart = baseOffset + retMatch.index + retMatch[0].length;
    body = cleaned.slice(jsxStart);
    if (retMatch[1]) {
      body = body.replace(/\s*\)\s*;?\s*\}(?:\s*;?\s*export\s+default\s+\w+\s*;?)?\s*$/, '');
    } else {
      body = body.replace(/\s*;?\s*\}(?:\s*;?\s*export\s+default\s+\w+\s*;?)?\s*$/, '');
    }
  } else {
    // Only strip leading preamble if an explicit return statement exists; never leak raw JS/imports
    if (!/\breturn\s*\(?/.test(cleaned)) {
      return '';
    }
    body = cleaned.replace(/^[\s\S]*?\breturn\s*\(?\s*/m, '');
  }

  // Strictly start at the first root tag and end at the last closing tag
  const firstTag = body.indexOf('<');
  const lastTag = body.lastIndexOf('>');
  if (firstTag === -1 || lastTag === -1 || lastTag < firstTag) {
    return '';
  }
  body = body.slice(firstTag, lastTag + 1).trim();
  if (/(?:^|\n)\s*(?:import\s+React\b|export\s+default\b|const\s+\[)/.test(body)) {
    return '';
  }
  return body;
}

function extractRenderableHtmlFromJsx(jsxCode, tailwindHtml) {
  const rawTw = (tailwindHtml || '').trim();
  const hasReactPreamble = /(?:^|\n)\s*(?:import\s+|export\s+default\b|function\s+\w+\s*\(|const\s+\[|\breturn\s*\()/.test(rawTw);
  const hasRawJsxExpr = /\{[^}]*\}/.test(rawTw);
  let body = rawTw && !hasReactPreamble && !hasRawJsxExpr ? rawTw : '';

  if (!body) {
    body = jsxCode ? extractJsxReturnBody(jsxCode) : extractJsxReturnBody(rawTw);
  }

  if (body) {
    body = body
      .replace(/\{\/\*[\s\S]*?\*\/\}/g, '')
      .replace(/type=\{\s*[a-zA-Z0-9_]+\s*\?\s*["']text["']\s*:\s*["']password["']\s*\}/g, 'type="password" data-password-input="true"')
      .replace(/type=\{[^}]*show[^}]*\}/gi, 'type="password" data-password-input="true"')
      .replace(/\{\s*[a-zA-Z0-9_]+\s*\?\s*\(?\s*(<svg[\s\S]*?<\/svg>)\s*\)?\s*:\s*\(?\s*(<svg[\s\S]*?<\/svg>)\s*\)?\s*\}/g, '$2')
      .replace(/onClick=\{[^}]*(?:showPassword|setShow)[^}]*\}/gi, 'data-toggle-password="true"')
      .replace(/aria-label=\{[^}]*(?:password|Password)[^}]*\}/g, 'aria-label="Show password"')
      .replace(/aria-pressed=\{[^}]*\}/g, 'aria-pressed="false"')
      .replace(/aria-label=\{[^}]*\}/g, '');

    ['value', 'checked', 'defaultValue', 'readOnly', 'disabled', 'key', 'onChange', 'onClick', 'onSubmit'].forEach((attr) => {
      body = stripBalancedJsxAttr(body, attr);
    });

    body = body
      .replace(/className=/g, 'class=')
      .replace(/htmlFor=/g, 'for=')
      .replace(/defaultChecked/g, 'checked')
      .replace(/strokeWidth=/g, 'stroke-width=')
      .replace(/strokeLinecap=/g, 'stroke-linecap=')
      .replace(/strokeLinejoin=/g, 'stroke-linejoin=')
      .replace(/<(div|span|p|label|button|a)\b([^>]*?)\s*\/>/gi, '<$1$2></$1>');
  }

  return body
    .replace(/<script[\s\S]*?>[\s\S]*?<\/script>/gi, '')
    .replace(/\son[a-z]+\s*=\s*("[^"]*"|'[^']*')/gi, '');
}

function buildSandboxedPreviewDoc(jsxCode, tailwindHtml, theme = 'modern_dark') {
  const safeHtml = extractRenderableHtmlFromJsx(jsxCode, tailwindHtml);
  const activeTheme = normalizeThemeName(theme);
  const hasFullScreenWrapper = /\bmin-h-screen\b/.test(safeHtml);
  const bodyTheme = activeTheme === 'clean_light'
    ? 'background: #f8fafc; color: #0f172a;'
    : activeTheme === 'vibrant_brand'
      ? 'background: #4c1d95; color: #ffffff;'
      : 'background: #0b0f19; color: #f1f5f9;';
  const layoutCss = hasFullScreenWrapper
    ? 'margin: 0; padding: 0; min-height: 100vh;'
    : 'margin: 0; min-height: 100vh; display: flex; align-items: center; justify-content: center; padding: 20px;';
  const wrapperClass = hasFullScreenWrapper ? 'w-full' : 'w-full flex justify-center';
  const fallbackPalette = THEME_PALETTES[activeTheme] || THEME_PALETTES.modern_dark;
  const renderedContent = safeHtml || `<div class="max-w-sm w-full p-6 text-center text-sm ${fallbackPalette.fallbackBox} rounded-2xl">No previewable UI markup available.</div>`;

  return `<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <script src="https://cdn.tailwindcss.com"></script>
    <style>
      body {
        ${layoutCss}
        ${bodyTheme}
        font-family: system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
      }
    </style>
  </head>
  <body>
    <div class="${wrapperClass}">${renderedContent}</div>
    <script>
      document.addEventListener('click', function (e) {
        var btn = e.target.closest('[data-toggle-password]');
        if (!btn) return;
        var wrapper = btn.parentElement;
        if (!wrapper) return;
        var input = wrapper.querySelector('input');
        if (input) {
          var showing = input.type === 'password';
          input.type = showing ? 'text' : 'password';
          btn.setAttribute('aria-pressed', String(showing));
          btn.setAttribute('aria-label', showing ? 'Hide password' : 'Show password');
        }
      });
    </script>
  </body>
</html>`;
}

export default function StudioResultView({ data, sketchImage, onReset, onNavigate, onProjectUpdated }) {
  const [deviceView, setDeviceView] = useState('desktop');
  const [codeTab, setCodeTab] = useState('jsx');
  const [copied, setCopied] = useState(false);
  const [isSidebarOpen, setIsSidebarOpen] = useState(false);
  const previewHostRef = useRef(null);
  const [previewHostWidth, setPreviewHostWidth] = useState(0);
  const isVlmEngine = data?.engine_used === 'multimodal_vision';
  const [activeTheme, setActiveTheme] = useState(() => normalizeThemeName(data?.theme));
  const [hasRefinedJsx, setHasRefinedJsx] = useState(false);
  const [refineInput, setRefineInput] = useState('');
  const [isRefining, setIsRefining] = useState(false);
  const [refineError, setRefineError] = useState('');
  const [previewMode, setPreviewMode] = useState(() => (isVlmEngine && (data?.generated_code?.production_jsx || data?.generated_code?.jsx)) ? 'vlm' : 'inspector');

  // Track preview container width so scaled iframe matches Desktop / Tablet / Mobile cleanly
  useEffect(() => {
    const node = previewHostRef.current;
    if (!node) return;
    const updateWidth = () => {
      setPreviewHostWidth(node.clientWidth || 0);
    };
    updateWidth();
    if (typeof ResizeObserver === 'undefined') {
      window.addEventListener('resize', updateWidth);
      return () => window.removeEventListener('resize', updateWidth);
    }
    const ro = new ResizeObserver(updateWidth);
    ro.observe(node);
    return () => ro.disconnect();
  }, [previewMode, isVlmEngine, hasRefinedJsx]);

  // Close mobile sidebar drawer on Escape
  useEffect(() => {
    if (!isSidebarOpen) return;
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') setIsSidebarOpen(false);
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isSidebarOpen]);

  const viewportLogicalWidth = deviceView === 'mobile' ? 375 : deviceView === 'tablet' ? 768 : 1024;
  const iframeLogicalHeight = 560;
  const iframeScale = previewHostWidth > 0 ? Math.min(1, previewHostWidth / viewportLogicalWidth) : 1;

  const themeOptions = [
    { id: 'modern_dark', label: 'Modern Dark', dotClass: 'bg-cyan-400' },
    { id: 'clean_light', label: 'Clean Light', dotClass: 'bg-indigo-500' },
    { id: 'vibrant_brand', label: 'Vibrant Brand', dotClass: 'bg-fuchsia-500' },
  ];

  // Fallback defaults
  const [projectName, setProjectName] = useState(() => {
    return data?.name || data?.project_name || `Wireframe - ${new Date().toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })}`;
  });
  const [isEditingName, setIsEditingName] = useState(false);
  const [isSaved, setIsSaved] = useState(() => Boolean(data?.id));
  const [cloudId, setCloudId] = useState(() => {
    if (data?.cloudId) return data.cloudId;
    if (data?.isCloud && data?.id) return data.id;
    return null;
  });
  const cloudIdRef = useRef(cloudId);
  const pendingCloudCreateRef = useRef(null);
  const isInternalSaveRef = useRef(false);
  const originalCodeRef = useRef(
    data?.generated_code
      ? {
          jsx: data.generated_code.production_jsx || data.generated_code.jsx || '',
          tailwind: data.generated_code.tailwind || '',
          json: data.generated_code.json || JSON.stringify(data.detected_elements || [], null, 2),
          ...(data.generated_code.production_jsx ? { production_jsx: data.generated_code.production_jsx } : {}),
        }
      : null
  );
  const [showToast, setShowToast] = useState(false);
  const [toastMessage, setToastMessage] = useState('');
  const [isExportingZip, setIsExportingZip] = useState(false);

  // Human-in-the-Loop Elements State
  const [elements, setElements] = useState(() => {
    const raw = data?.detected_elements || [];
    return raw.map((el, i) => ({
      ...el,
      id: el.id || `node_${i}_${Date.now()}_${Math.random().toString(36).substring(2, 6)}`
    }));
  });

  // Original snapshot of AI detection for Revert action
  const [originalElements, setOriginalElements] = useState(() => {
    const raw = data?.detected_elements || [];
    return JSON.parse(JSON.stringify(raw));
  });

  // Selected Element Index for Inspector Drawer
  const [selectedElementIndex, setSelectedElementIndex] = useState(null);

  // Dynamic Synthesized Code State
  const [codeSnippets, setCodeSnippets] = useState(() => {
    const preferredJsx = data?.generated_code?.jsx || data?.generated_code?.production_jsx;
    if (preferredJsx) {
      return {
        jsx: preferredJsx,
        tailwind: data.generated_code.tailwind || '',
        json: data.generated_code.json || JSON.stringify(data.detected_elements || [], null, 2)
      };
    }
    const raw = data?.detected_elements || [];
    return generateJsxAndTailwind(raw, data?.name || data?.project_name, data?.theme || 'modern_dark');
  });

  useEffect(() => {
    const resolvedCloudId = data?.cloudId || (data?.isCloud ? data?.id : null);
    if (isInternalSaveRef.current) {
      isInternalSaveRef.current = false;
      if (resolvedCloudId && resolvedCloudId !== cloudIdRef.current) {
        setCloudId(resolvedCloudId);
        cloudIdRef.current = resolvedCloudId;
      }
      return;
    }

    if (data?.name || data?.project_name) {
      setProjectName(data.name || data.project_name);
    }
    if (data?.theme) {
      setActiveTheme(normalizeThemeName(data.theme));
    }
    if (data?.id) {
      setIsSaved(true);
    }
    setCloudId(resolvedCloudId);
    cloudIdRef.current = resolvedCloudId;
    const vlmActive = data?.engine_used === 'multimodal_vision' && Boolean(data?.generated_code?.jsx || data?.generated_code?.production_jsx);
    setHasRefinedJsx(false);
    setPreviewMode(vlmActive ? 'vlm' : 'inspector');
    if (data?.detected_elements && Array.isArray(data.detected_elements)) {
      const initialized = data.detected_elements.map((el, i) => ({
        ...el,
        id: el.id || `node_${i}_${Date.now()}_${Math.random().toString(36).substring(2, 6)}`
      }));
      setElements(initialized);
      setOriginalElements(JSON.parse(JSON.stringify(data.detected_elements)));

      const origJsx = data?.generated_code?.production_jsx || data?.generated_code?.jsx;
      originalCodeRef.current = origJsx
        ? {
            jsx: origJsx,
            tailwind: data.generated_code?.tailwind || '',
            json: data.generated_code?.json || JSON.stringify(initialized, null, 2),
            ...(data.generated_code?.production_jsx ? { production_jsx: data.generated_code.production_jsx } : {}),
          }
        : null;

      const preferredJsx = data?.generated_code?.jsx || data?.generated_code?.production_jsx;
      if (preferredJsx) {
        setCodeSnippets({
          jsx: preferredJsx,
          tailwind: data.generated_code?.tailwind || '',
          json: data.generated_code?.json || JSON.stringify(initialized, null, 2)
        });
      } else {
        const synthesized = generateJsxAndTailwind(initialized, data.name || data.project_name, data?.theme || 'modern_dark');
        setCodeSnippets(synthesized);
      }
    }
  }, [data]);

  // Synchronous Auto-Save Helper (updates existing cloud record in place via PUT)
  const autoSaveCurrentAst = (currentElements, currentCode, currentName, themeOverride = null) => {
    const nameToUse = (currentName || projectName).trim() || 'Untitled Wireframe';
    const themeToSave = normalizeThemeName(themeOverride || activeTheme);
    const existingCloudId = cloudIdRef.current || data?.cloudId || (data?.isCloud ? data?.id : null);
    const projectPayload = {
      id: data?.id || `proj_${Date.now()}_${Math.random().toString(36).substring(2, 9)}`,
      ...(existingCloudId ? { cloudId: existingCloudId, isCloud: true } : {}),
      name: nameToUse,
      theme: themeToSave,
      createdAt: data?.createdAt || new Date().toISOString(),
      updatedAt: new Date().toISOString(),
      thumbnail: sketchImage || data?.thumbnail || data?.preview || '',
      elements_count: currentElements.length,
      detected_elements: currentElements,
      ...(data?.engine_used ? { engine_used: data.engine_used } : {}),
      ...(data?.fallback_reason !== undefined ? { fallback_reason: data.fallback_reason } : {}),
      generated_code: {
        framework: 'React + Tailwind',
        jsx: currentCode.jsx,
        tailwind: currentCode.tailwind,
        json: currentCode.json,
        production_jsx: currentCode.production_jsx || null,
      }
    };
    const saved = saveProject(projectPayload);
    const token = getAuthToken();
    if (token || existingCloudId) {
      const syncCloud = async () => {
        try {
          if (pendingCloudCreateRef.current) {
            await pendingCloudCreateRef.current;
          }
          const targetId = cloudIdRef.current || existingCloudId;
          if (targetId) {
            await updateProjectApi(targetId, projectPayload, token);
          } else if (token) {
            const createPromise = createProject(projectPayload, token);
            pendingCloudCreateRef.current = createPromise;
            const created = await createPromise;
            pendingCloudCreateRef.current = null;
            if (created?.id) {
              cloudIdRef.current = created.id;
              setCloudId(created.id);
              const updatedLocal = saveProject({ ...projectPayload, cloudId: created.id, isCloud: true });
              if (onProjectUpdated) {
                isInternalSaveRef.current = true;
                onProjectUpdated(updatedLocal);
              }
            }
          }
        } catch (err) {
          pendingCloudCreateRef.current = null;
          console.warn('[StudioResultView] Cloud autosync notice:', err.message);
        }
      };
      syncCloud();
    }
    if (onProjectUpdated) {
      isInternalSaveRef.current = true;
      onProjectUpdated(saved);
    }
    setIsSaved(true);
  };

  // Update properties on the active element
  const handleUpdateElement = (updatedFields) => {
    if (selectedElementIndex === null || !elements[selectedElementIndex]) return;

    const updated = elements.map((el, idx) => {
      if (idx !== selectedElementIndex) return el;
      const merged = { ...el, ...updatedFields };
      if (updatedFields.name) {
        merged.name = updatedFields.name;
        merged.color = COLOR_MAP[updatedFields.name.toLowerCase()] || 'bg-cyan-500';
        if (!merged.text) {
          const carried = merged.label_above || merged.brand_name;
          if (carried) merged.text = carried;
        }
      }
      if (
        updatedFields.text !== undefined &&
        ['brandheader', 'brand_header'].includes((merged.name || '').toLowerCase()) &&
        updatedFields.brand_name === undefined
      ) {
        merged.brand_name = updatedFields.text;
      }
      return merged;
    });

    const newCode = generateJsxAndTailwind(updated, projectName, activeTheme);
    setElements(updated);
    setCodeSnippets(newCode);
    setHasRefinedJsx(false);
    setPreviewMode('inspector');
    autoSaveCurrentAst(updated, newCode, projectName);
  };

  // Delete element from AST
  const handleDeleteElement = (indexToDelete) => {
    const targetIdx = typeof indexToDelete === 'number' ? indexToDelete : selectedElementIndex;
    if (targetIdx === null) return;

    const updated = elements.filter((_, idx) => idx !== targetIdx);
    const newCode = generateJsxAndTailwind(updated, projectName, activeTheme);

    setElements(updated);
    setSelectedElementIndex(null);
    setCodeSnippets(newCode);
    setHasRefinedJsx(false);
    setPreviewMode('inspector');
    autoSaveCurrentAst(updated, newCode, projectName);

    setToastMessage('Element removed from layout');
    setShowToast(true);
    setTimeout(() => setShowToast(false), 2500);
  };

  // Reset to Original AI Detection
  const handleResetToOriginal = () => {
    const restored = originalElements.map((el, i) => ({
      ...el,
      id: el.id || `node_${i}_${Date.now()}_${Math.random().toString(36).substring(2, 6)}`
    }));
    setElements(restored);
    setSelectedElementIndex(null);
    setHasRefinedJsx(false);

    const origTheme = normalizeThemeName(data?.theme || activeTheme);
    setActiveTheme(origTheme);
    const origVlmCode = isVlmEngine && originalCodeRef.current?.jsx ? originalCodeRef.current : null;
    const newCode = origVlmCode
      ? {
          jsx: origVlmCode.jsx,
          tailwind: origVlmCode.tailwind || '',
          json: origVlmCode.json || JSON.stringify(restored, null, 2),
          ...(origVlmCode.production_jsx ? { production_jsx: origVlmCode.production_jsx } : {}),
        }
      : generateJsxAndTailwind(restored, projectName, origTheme);
    setCodeSnippets(newCode);
    setPreviewMode(origVlmCode ? 'vlm' : 'inspector');
    autoSaveCurrentAst(restored, newCode, projectName, origTheme);

    setToastMessage('Reverted to original AI detection');
    setShowToast(true);
    setTimeout(() => setShowToast(false), 2500);
  };

  // Switch active UI theme immediately
  const handleThemeSwitch = async (nextTheme) => {
    const normalized = normalizeThemeName(nextTheme);
    setActiveTheme(normalized);
    setRefineError('');

    if ((previewMode === 'vlm' || hasRefinedJsx) && codeSnippets.jsx) {
      setIsRefining(true);
      try {
        const res = await refineUiCode(
          codeSnippets.jsx,
          `Override all page background, card surface, border, heading, label, subtitle, input, icon, link, and button classes to strictly match the ${normalized.replace('_', ' ')} theme while preserving layout, copy, and interactivity.`,
          normalized
        );
        if (res?.jsx_code) {
          const updatedCode = {
            ...codeSnippets,
            jsx: res.jsx_code,
            tailwind: extractRenderableHtmlFromJsx(res.jsx_code, ''),
          };
          setCodeSnippets(updatedCode);
          setHasRefinedJsx(true);
          autoSaveCurrentAst(elements, updatedCode, projectName, normalized);
          return;
        }
      } catch {
        // Gracefully fall back to deterministic multi-theme AST generator when offline/no key
      } finally {
        setIsRefining(false);
      }
    }

    const regenerated = generateJsxAndTailwind(elements, projectName, normalized);
    setCodeSnippets(regenerated);
    if (previewMode === 'vlm') {
      setHasRefinedJsx(true);
    }
    autoSaveCurrentAst(elements, regenerated, projectName, normalized);
  };

  // Iterative AI Refinement Handler
  const handleRefineUi = async (e, presetInstruction = null) => {
    if (e) e.preventDefault();
    const instruction = (presetInstruction ?? refineInput).trim();
    if (!instruction || isRefining || !codeSnippets.jsx) return;

    setRefineError('');
    setIsRefining(true);
    try {
      let targetTheme = activeTheme;
      const low = instruction.toLowerCase();
      if (low.includes('light mode') || low.includes('clean light')) {
        targetTheme = 'clean_light';
        setActiveTheme('clean_light');
      } else if (low.includes('vibrant') || low.includes('purple') || low.includes('brand theme')) {
        targetTheme = 'vibrant_brand';
        setActiveTheme('vibrant_brand');
      } else if (low.includes('dark mode') || low.includes('modern dark')) {
        targetTheme = 'modern_dark';
        setActiveTheme('modern_dark');
      }

      const res = await refineUiCode(codeSnippets.jsx, instruction, targetTheme);
      if (res?.jsx_code) {
        const updatedCode = {
          ...codeSnippets,
          jsx: res.jsx_code,
          tailwind: extractRenderableHtmlFromJsx(res.jsx_code, ''),
        };
        setCodeSnippets(updatedCode);
        setHasRefinedJsx(true);
        setPreviewMode('vlm');
        setRefineInput('');
        autoSaveCurrentAst(elements, updatedCode, projectName, targetTheme);
        setToastMessage('UI refined with AI');
        setShowToast(true);
        setTimeout(() => setShowToast(false), 3000);
      }
    } catch (err) {
      setRefineError(err.message || 'Failed to refine UI.');
    } finally {
      setIsRefining(false);
    }
  };

  // Save Project Handler
  const handleSaveProject = (customName) => {
    const nameToUse = (typeof customName === 'string' ? customName : projectName).trim() || 'Untitled Wireframe';
    autoSaveCurrentAst(elements, codeSnippets, nameToUse);
    setToastMessage('Saved successfully');
    setShowToast(true);
    setTimeout(() => setShowToast(false), 3000);
  };

  // Clipboard copy handler
  const handleCopy = () => {
    navigator.clipboard.writeText(codeSnippets[codeTab]);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  // Real .jsx file download handler
  const handleDownloadFile = () => {
    const element = document.createElement("a");
    const file = new Blob([codeSnippets.jsx], { type: 'text/javascript' });
    element.href = URL.createObjectURL(file);
    element.download = `${projectName.toLowerCase().replace(/\s+/g, '_')}.jsx`;
    document.body.appendChild(element);
    element.click();
    document.body.removeChild(element);
  };

  // In-Memory Project ZIP export handler
  const handleExportZip = async () => {
    if (isExportingZip) return;
    setIsExportingZip(true);
    try {
      await exportProjectZip(projectName, codeSnippets.jsx);
      setToastMessage('ZIP downloaded successfully');
      setShowToast(true);
      setTimeout(() => setShowToast(false), 3000);
    } catch (err) {
      setToastMessage(err.message || 'Failed to download ZIP');
      setShowToast(true);
      setTimeout(() => setShowToast(false), 4000);
    } finally {
      setIsExportingZip(false);
    }
  };

  const selectedElement = (selectedElementIndex !== null && elements[selectedElementIndex])
    ? elements[selectedElementIndex]
    : null;

  return (
    <div className="flex flex-col lg:flex-row min-h-screen lg:h-screen bg-[#070709] text-white selection:bg-pink-500 selection:text-white overflow-x-hidden lg:overflow-hidden">
      
      {/* Mobile/Tablet Sidebar Backdrop */}
      {isSidebarOpen && (
        <div
          className="fixed inset-0 bg-black/70 backdrop-blur-sm z-30 lg:hidden"
          onClick={() => setIsSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* 1. Left Navigation Sidebar */}
      <aside
        aria-label="Studio sidebar"
        className={`fixed inset-y-0 left-0 z-40 lg:static lg:z-20 w-72 lg:w-64 border-r border-white/10 bg-[#090b10]/95 lg:bg-[#090b10]/90 backdrop-blur-2xl flex flex-col justify-between p-5 shrink-0 transition-transform duration-200 ease-out overflow-y-auto ${
          isSidebarOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'
        }`}
      >
        <div className="space-y-6">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-lg bg-gradient-to-tr from-cyan-400 to-pink-500 flex items-center justify-center shadow-[0_0_15px_#22d3ee]">
                <Sparkles className="w-4 h-4 text-black font-bold" aria-hidden="true" />
              </div>
              <span className="font-semibold tracking-wider text-base text-white">Sketch2UI</span>
            </div>
            <div className="flex items-center gap-1.5">
              {onReset && (
                <button 
                  type="button"
                  onClick={() => {
                    setIsSidebarOpen(false);
                    onReset();
                  }}
                  title="New Upload"
                  aria-label="Start new sketch upload"
                  className="min-h-[38px] min-w-[38px] flex items-center justify-center rounded-lg bg-white/5 hover:bg-white/10 text-zinc-400 hover:text-white transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
                >
                  <ArrowLeft className="w-4 h-4" aria-hidden="true" />
                </button>
              )}
              <button
                type="button"
                onClick={() => setIsSidebarOpen(false)}
                aria-label="Close navigation menu"
                className="lg:hidden min-h-[38px] min-w-[38px] flex items-center justify-center rounded-lg bg-white/5 hover:bg-white/10 text-zinc-400 hover:text-white transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
              >
                <X className="w-4 h-4" aria-hidden="true" />
              </button>
            </div>
          </div>

          <button 
            type="button"
            onClick={() => {
              setIsSidebarOpen(false);
              if (onReset) onReset();
            }}
            className="w-full min-h-[40px] flex items-center justify-center gap-2 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 text-xs font-semibold uppercase tracking-wider text-white shadow-[0_0_20px_rgba(6,182,212,0.35)] transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
          >
            <Plus className="w-4 h-4" aria-hidden="true" />
            <span>New Project</span>
          </button>

          <div className="space-y-1">
            <p className="text-[10px] uppercase font-mono tracking-widest text-zinc-500 px-3">Workspace</p>
            <nav aria-label="Workspace navigation" className="space-y-0.5 pt-1">
              <button 
                type="button"
                aria-current="page"
                onClick={() => {
                  setIsSidebarOpen(false);
                  if (onReset) onReset();
                }}
                className="w-full min-h-[38px] flex items-center gap-3 px-3 py-2 rounded-xl bg-cyan-500/10 text-cyan-400 border border-cyan-500/20 text-xs font-medium cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
              >
                <Layout className="w-4 h-4" aria-hidden="true" />
                <span>Workspace</span>
              </button>
              <button 
                type="button"
                onClick={() => {
                  setIsSidebarOpen(false);
                  if (onNavigate) onNavigate("projects");
                }}
                className="w-full min-h-[38px] flex items-center gap-3 px-3 py-2 rounded-xl text-zinc-400 hover:text-white hover:bg-white/[0.04] text-xs font-medium transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
              >
                <FolderGit2 className="w-4 h-4" aria-hidden="true" />
                <span>Projects</span>
              </button>
              <button 
                type="button"
                onClick={() => {
                  setIsSidebarOpen(false);
                  if (onNavigate) onNavigate("history");
                }}
                className="w-full min-h-[38px] flex items-center gap-3 px-3 py-2 rounded-xl text-zinc-400 hover:text-white hover:bg-white/[0.04] text-xs font-medium transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
              >
                <History className="w-4 h-4" aria-hidden="true" />
                <span>History</span>
              </button>
            </nav>
          </div>

          <div className="space-y-1">
            <p className="text-[10px] uppercase font-mono tracking-widest text-zinc-500 px-3">Resources</p>
            <nav aria-label="Resources navigation" className="space-y-0.5 pt-1">
              <button 
                type="button"
                onClick={() => {
                  setIsSidebarOpen(false);
                  if (onNavigate) onNavigate("docs");
                }} 
                className="w-full min-h-[38px] flex items-center gap-3 px-3 py-2 rounded-xl text-zinc-400 hover:text-white hover:bg-white/[0.04] text-xs font-medium transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
              >
                <BookOpen className="w-4 h-4" aria-hidden="true" />
                <span>Documentation</span>
              </button>
              <a href="https://github.com/nainamaurya460-star/sketch2ui" target="_blank" rel="noreferrer" className="min-h-[38px] flex items-center gap-3 px-3 py-2 rounded-xl text-zinc-400 hover:text-white hover:bg-white/[0.04] text-xs font-medium transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400">
                <GitBranch className="w-4 h-4" aria-hidden="true" />
                <span>GitHub</span>
              </a>
              <button 
                type="button"
                onClick={() => {
                  setIsSidebarOpen(false);
                  if (onNavigate) onNavigate("settings");
                }} 
                className="w-full min-h-[38px] flex items-center gap-3 px-3 py-2 rounded-xl text-zinc-400 hover:text-white hover:bg-white/[0.04] text-xs font-medium transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
              >
                <Settings className="w-4 h-4" aria-hidden="true" />
                <span>Settings</span>
              </button>
            </nav>
          </div>
        </div>

        <div className="p-4 rounded-2xl bg-white/[0.02] border border-white/5 space-y-2 mt-6">
          <div className="w-6 h-6 rounded-md bg-gradient-to-tr from-cyan-400 to-pink-500 flex items-center justify-center">
            <Sparkles className="w-3 h-3 text-black font-bold" aria-hidden="true" />
          </div>
          <p className="text-xs font-medium text-white leading-tight">Turn your ideas into real interfaces.</p>
          <p className="text-[10px] text-zinc-500 font-mono">Sketch → AI → Code</p>
        </div>
      </aside>

      {/* 2. Main Studio Content */}
      <div className="flex-1 min-w-0 flex flex-col overflow-y-auto overflow-x-hidden">
        <header className="min-h-[64px] border-b border-white/10 bg-[#070709]/80 backdrop-blur-xl px-4 sm:px-6 lg:px-8 py-2.5 flex flex-col xl:flex-row xl:items-center justify-between gap-2.5 sticky top-0 z-10 shrink-0">
          <div className="flex items-center gap-2 sm:gap-3 min-w-0 overflow-x-auto flex-nowrap sm:flex-wrap pb-0.5 sm:pb-0">
            <button
              type="button"
              onClick={() => setIsSidebarOpen(true)}
              aria-label="Open navigation menu"
              className="lg:hidden min-h-[38px] min-w-[38px] flex items-center justify-center rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-zinc-300 shrink-0 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
            >
              <Menu className="w-4 h-4" aria-hidden="true" />
            </button>

            {isEditingName ? (
              <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg border border-cyan-500 bg-white/[0.04] shrink-0">
                <input
                  id="studio-project-name-input"
                  aria-label="Project name"
                  type="text"
                  value={projectName}
                  onChange={(e) => setProjectName(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      setIsEditingName(false);
                      handleSaveProject(projectName);
                    } else if (e.key === 'Escape') {
                      setIsEditingName(false);
                    }
                  }}
                  onBlur={() => {
                    setIsEditingName(false);
                    handleSaveProject(projectName);
                  }}
                  autoFocus
                  className="bg-transparent text-sm font-medium text-white outline-none w-40 sm:w-64 rounded focus-visible:ring-2 focus-visible:ring-cyan-400"
                />
                <button
                  type="button"
                  onClick={() => {
                    setIsEditingName(false);
                    handleSaveProject(projectName);
                  }}
                  aria-label="Save project name"
                  className="min-h-[32px] min-w-[32px] flex items-center justify-center rounded text-cyan-400 hover:text-cyan-300 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
                  title="Save name"
                >
                  <Check className="w-3.5 h-3.5" aria-hidden="true" />
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => setIsEditingName(true)}
                aria-label={`Rename project ${projectName}`}
                className="min-h-[38px] shrink-0 flex items-center gap-2 px-3 py-1.5 rounded-lg border border-white/10 bg-white/[0.02] hover:border-cyan-500/30 hover:bg-white/[0.05] transition-all cursor-pointer group focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 max-w-[200px] sm:max-w-xs"
                title="Click to rename project"
              >
                <span className="text-xs text-zinc-400 group-hover:text-cyan-400 shrink-0" aria-hidden="true">✏️</span>
                <span className="text-sm font-medium text-zinc-200 truncate">{projectName}</span>
              </button>
            )}

            {isSaved ? (
              <span className="shrink-0 whitespace-nowrap flex items-center gap-1.5 px-2.5 py-1.5 rounded-full bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 text-[11px] font-mono">
                <CheckCircle2 className="w-3 h-3 shrink-0" aria-hidden="true" />
                <span>Saved</span>
              </span>
            ) : (
              <span className="shrink-0 whitespace-nowrap flex items-center gap-1.5 px-2.5 py-1.5 rounded-full bg-amber-500/10 border border-amber-500/20 text-amber-400 text-[11px] font-mono">
                <Sparkles className="w-3 h-3 shrink-0" aria-hidden="true" />
                <span>Draft</span>
              </span>
            )}

            {/* Vision Engine Diagnostics Badge */}
            {data?.engine_used === 'multimodal_vision' ? (
              <span 
                className="shrink-0 whitespace-nowrap flex items-center gap-1.5 px-2.5 py-1.5 rounded-full bg-emerald-500/10 border border-emerald-500/30 text-emerald-400 text-[11px] font-mono shadow-[0_0_10px_rgba(16,185,129,0.15)]"
                title="Multimodal Vision Engine Active (Gemini 3.5 Flash-Lite)"
              >
                <Sparkles className="w-3 h-3 text-emerald-400 animate-pulse shrink-0" aria-hidden="true" />
                <span>Gemini Vision Active</span>
              </span>
            ) : (
              <span 
                className="shrink-0 whitespace-nowrap flex items-center gap-1.5 px-2.5 py-1.5 rounded-full bg-amber-500/10 border border-amber-500/25 text-amber-300 text-[11px] font-mono"
                title={data?.fallback_reason ? `Fallback Reason: ${data.fallback_reason}` : "Demo fallback mode (local CV)"}
              >
                <Cpu className="w-3 h-3 text-amber-400 shrink-0" aria-hidden="true" />
                <span>Demo Fallback</span>
              </span>
            )}
          </div>

          <div className="flex items-center gap-2 overflow-x-auto flex-nowrap sm:flex-wrap pb-0.5 sm:pb-0 max-w-full">
            <button 
              type="button"
              onClick={handleResetToOriginal}
              aria-label="Reset edits to original AI detection"
              className="min-h-[38px] shrink-0 whitespace-nowrap flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-xs font-medium text-zinc-400 hover:text-white transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
              title="Reset all manual edits back to initial AI detection"
            >
              <RotateCcw className="w-3.5 h-3.5 text-zinc-400" aria-hidden="true" />
              <span>Reset AI</span>
            </button>
            <button 
              type="button"
              onClick={() => handleSaveProject(projectName)}
              aria-label="Save project"
              className="min-h-[38px] shrink-0 whitespace-nowrap flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-cyan-500/10 hover:bg-cyan-500/20 border border-cyan-500/30 text-xs font-medium text-cyan-300 shadow-[0_0_12px_rgba(6,182,212,0.15)] transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
              title="Save Project to Local Storage"
            >
              <Save className="w-3.5 h-3.5 text-cyan-400" aria-hidden="true" />
              <span>Save</span>
            </button>
            <button 
              type="button"
              onClick={handleCopy}
              aria-label={copied ? 'Code copied to clipboard' : 'Copy generated code'}
              className="min-h-[38px] shrink-0 whitespace-nowrap flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-xs font-medium text-zinc-300 transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
            >
              {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" aria-hidden="true" /> : <Copy className="w-3.5 h-3.5" aria-hidden="true" />}
              <span>{copied ? 'Copied!' : 'Copy Code'}</span>
            </button>
            <button 
              type="button"
              onClick={handleDownloadFile}
              aria-label="Export single JSX component file"
              className="min-h-[38px] shrink-0 whitespace-nowrap flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-xs font-medium text-zinc-300 transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
              title="Download single .JSX component"
            >
              <Download className="w-3.5 h-3.5" aria-hidden="true" />
              <span>Export .JSX</span>
            </button>
            <button 
              type="button"
              onClick={handleExportZip}
              disabled={isExportingZip}
              aria-label="Download full Vite React Tailwind project ZIP"
              className="min-h-[38px] shrink-0 whitespace-nowrap flex items-center gap-1.5 px-4 py-1.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 text-xs font-semibold text-white shadow-[0_0_15px_rgba(6,182,212,0.3)] transition-all cursor-pointer disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
              title="Download ready-to-run Vite + React 19 + Tailwind project (.zip)"
            >
              {isExportingZip ? (
                <>
                  <Loader2 className="w-3.5 h-3.5 animate-spin text-cyan-200" aria-hidden="true" />
                  <span>Packaging ZIP...</span>
                </>
              ) : (
                <>
                  <FileArchive className="w-3.5 h-3.5" aria-hidden="true" />
                  <span>Download Full Project (.zip)</span>
                </>
              )}
            </button>
          </div>
        </header>

        <div className="px-4 sm:px-6 lg:px-8 py-3.5 border-b border-white/5 bg-[#090b10]/40 flex flex-col md:flex-row md:items-center justify-between gap-3 shrink-0">
          <div className="min-w-0">
            <h2 className="text-base sm:text-lg font-semibold tracking-tight text-white truncate">{projectName}</h2>
            <p className="text-xs text-zinc-400">Tap or click any element below to edit text, swap types, or delete from the layout.</p>
          </div>

          <div className="flex items-center gap-2 overflow-x-auto flex-nowrap sm:flex-wrap text-xs font-mono text-zinc-400 max-w-full pb-0.5 sm:pb-0">
            <div role="group" aria-label="Output theme selector" className="flex items-center gap-1 p-1 rounded-xl bg-white/[0.03] border border-white/10 font-sans shrink-0">
              {themeOptions.map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  aria-label={`Switch theme to ${opt.label}`}
                  aria-pressed={activeTheme === opt.id}
                  onClick={() => handleThemeSwitch(opt.id)}
                  className={`min-h-[38px] shrink-0 whitespace-nowrap flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-[11px] font-medium transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 ${
                    activeTheme === opt.id
                      ? 'bg-white/10 text-white border border-white/15 shadow-sm'
                      : 'text-zinc-400 hover:text-zinc-200'
                  }`}
                >
                  <span className={`w-1.5 h-1.5 rounded-full ${opt.dotClass}`} aria-hidden="true" />
                  <span>{opt.label}</span>
                </button>
              ))}
            </div>
            <span className="min-h-[38px] shrink-0 whitespace-nowrap flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-white/[0.02] border border-white/5">
              <Layers className="w-3.5 h-3.5 text-cyan-400" aria-hidden="true" />
              <span>{elements.length} Components</span>
            </span>
            <span className="min-h-[38px] shrink-0 whitespace-nowrap flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-white/[0.02] border border-white/5 text-pink-400">
              <Cpu className="w-3.5 h-3.5" aria-hidden="true" />
              <span>{isVlmEngine ? 'Gemini VLM' : 'YOLOv8 + CV'}</span>
            </span>
          </div>
        </div>

        {/* Studio Workspace Responsive Layout (stacks vertically on mobile/tablet, 12-col grid on lg+) */}
        <main className="p-4 sm:p-6 lg:p-8 flex flex-col lg:grid lg:grid-cols-12 gap-6 flex-1 items-stretch lg:items-start w-full min-w-0">
          
          {/* LEFT: Wireframe Source + Detected Elements List */}
          <div className="order-2 lg:order-1 lg:col-span-3 space-y-4 min-w-0">
            <div className="p-4 rounded-2xl bg-white/[0.02] border border-white/10 space-y-3">
              <span className="text-[11px] font-mono uppercase tracking-wider text-zinc-400 flex items-center justify-between">
                <span>Input Source</span>
                <span className="text-cyan-400 text-[10px]">Active</span>
              </span>
              <div className="rounded-xl border border-dashed border-zinc-700/80 p-2 bg-[#0a0d14] flex flex-col items-center justify-center min-h-[180px] overflow-hidden">
                {sketchImage ? (
                  <img 
                    src={sketchImage} 
                    alt="Original Sketch" 
                    className="w-full max-h-48 object-contain rounded-lg"
                  />
                ) : (
                  <div className="text-center p-4 text-xs font-mono text-zinc-500">
                    Demo Wireframe Preview
                  </div>
                )}
              </div>
            </div>

            <div className="p-4 rounded-2xl bg-white/[0.02] border border-white/10 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-mono uppercase tracking-wider text-zinc-400">Detected Classes</span>
                <span className="text-[10px] font-mono text-cyan-400">{elements.length} elements</span>
              </div>
              <div className="space-y-1.5 max-h-[260px] overflow-y-auto pr-1">
                {elements.map((item, idx) => (
                  <button
                    key={item.id || idx}
                    type="button"
                    onClick={() => setSelectedElementIndex(idx)}
                    aria-pressed={selectedElementIndex === idx}
                    aria-label={`Inspect ${item.name.replace('_', ' ')}${item.text ? `: ${item.text}` : ''}`}
                    className={`w-full min-h-[38px] text-left flex items-center justify-between p-2 rounded-xl border text-xs cursor-pointer transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 ${
                      selectedElementIndex === idx 
                        ? 'border-cyan-500 bg-cyan-500/10 text-cyan-300' 
                        : 'border-white/5 bg-white/[0.015] hover:border-cyan-500/30 text-zinc-300'
                    }`}
                  >
                    <div className="flex items-center gap-2 truncate">
                      <span className={`w-2.5 h-2.5 rounded shrink-0 ${item.color || 'bg-cyan-500'}`} aria-hidden="true" />
                      <span className="font-medium capitalize truncate">{item.name.replace('_', ' ')}</span>
                      {(item.text || item.label_above || item.brand_name) && (
                        <span className="text-[10px] text-zinc-400 truncate">"{item.text || item.label_above || item.brand_name}"</span>
                      )}
                    </div>
                    <span className="font-mono text-zinc-400 text-[11px] shrink-0">{item.conf || '95%'}</span>
                  </button>
                ))}
              </div>
            </div>
          </div>

          {/* CENTER: Interactive Sandbox Canvas with Selection Bounds */}
          <div className="order-1 lg:order-2 lg:col-span-5 space-y-3 min-w-0">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <div className="flex items-center gap-2 flex-wrap">
                <span className="text-[11px] font-mono uppercase tracking-wider text-zinc-400">Interactive Sandbox</span>
                {(isVlmEngine || hasRefinedJsx) && (
                  <div role="group" aria-label="Preview mode" className="flex items-center gap-0.5 p-0.5 rounded-lg bg-white/[0.04] border border-white/10 text-[10px] font-mono">
                    <button
                      type="button"
                      aria-pressed={previewMode === 'vlm'}
                      onClick={() => setPreviewMode('vlm')}
                      className={`min-h-[34px] px-2.5 py-1 rounded-md transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 ${previewMode === 'vlm' ? 'bg-emerald-500/20 text-emerald-300' : 'text-zinc-400 hover:text-white'}`}
                    >
                      Live Render
                    </button>
                    <button
                      type="button"
                      aria-pressed={previewMode === 'inspector'}
                      onClick={() => setPreviewMode('inspector')}
                      className={`min-h-[34px] px-2.5 py-1 rounded-md transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 ${previewMode === 'inspector' ? 'bg-cyan-500/20 text-cyan-300' : 'text-zinc-400 hover:text-white'}`}
                    >
                      Inspector
                    </button>
                  </div>
                )}
              </div>
              <div className="flex items-center gap-2 flex-wrap">
                <div role="group" aria-label="Preview viewport size" className="flex items-center gap-1 p-1 rounded-xl bg-white/[0.04] border border-white/10 text-xs">
                  <button 
                    type="button"
                    onClick={() => setDeviceView('desktop')}
                    aria-label="Desktop viewport preview"
                    aria-pressed={deviceView === 'desktop'}
                    title="Desktop viewport (1024px)"
                    className={`min-h-[38px] min-w-[38px] flex items-center justify-center rounded-lg transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 ${deviceView === 'desktop' ? 'bg-cyan-500/20 text-cyan-400' : 'text-zinc-400 hover:text-white'}`}
                  >
                    <Monitor className="w-4 h-4" aria-hidden="true" />
                  </button>
                  <button 
                    type="button"
                    onClick={() => setDeviceView('tablet')}
                    aria-label="Tablet viewport preview"
                    aria-pressed={deviceView === 'tablet'}
                    title="Tablet viewport (768px)"
                    className={`min-h-[38px] min-w-[38px] flex items-center justify-center rounded-lg transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 ${deviceView === 'tablet' ? 'bg-cyan-500/20 text-cyan-400' : 'text-zinc-400 hover:text-white'}`}
                  >
                    <Tablet className="w-4 h-4" aria-hidden="true" />
                  </button>
                  <button 
                    type="button"
                    onClick={() => setDeviceView('mobile')}
                    aria-label="Mobile viewport preview"
                    aria-pressed={deviceView === 'mobile'}
                    title="Mobile viewport (375px)"
                    className={`min-h-[38px] min-w-[38px] flex items-center justify-center rounded-lg transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 ${deviceView === 'mobile' ? 'bg-cyan-500/20 text-cyan-400' : 'text-zinc-400 hover:text-white'}`}
                  >
                    <Smartphone className="w-4 h-4" aria-hidden="true" />
                  </button>
                </div>

                {/* Toggleable Inspector Drawer Button on Mobile/Tablet (< xl) */}
                {elements.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setSelectedElementIndex(selectedElementIndex !== null ? null : 0)}
                    aria-label={selectedElement ? 'Close element inspector' : 'Open element inspector'}
                    aria-expanded={Boolean(selectedElement)}
                    className={`xl:hidden min-h-[38px] shrink-0 whitespace-nowrap flex items-center gap-1.5 px-3 py-1.5 rounded-xl border text-xs font-medium transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 ${
                      selectedElement
                        ? 'bg-cyan-500/20 border-cyan-500/40 text-cyan-300'
                        : 'bg-white/[0.04] border-white/10 text-zinc-300 hover:text-white'
                    }`}
                  >
                    <Sliders className="w-3.5 h-3.5" aria-hidden="true" />
                    <span>Inspector</span>
                  </button>
                )}
              </div>
            </div>

            <div className="rounded-2xl border border-white/10 bg-[#0d1017] shadow-2xl overflow-hidden flex flex-col min-h-[420px] sm:min-h-[500px]">
              <div className="px-3 sm:px-4 py-2 bg-black/40 border-b border-white/5 flex items-center justify-between gap-2">
                <div className="flex gap-1.5 shrink-0" aria-hidden="true">
                  <div className="w-2.5 h-2.5 rounded-full bg-rose-500/80" />
                  <div className="w-2.5 h-2.5 rounded-full bg-amber-500/80" />
                  <div className="w-2.5 h-2.5 rounded-full bg-emerald-500/80" />
                </div>
                <div className="px-2.5 py-0.5 rounded-md bg-white/[0.03] border border-white/5 text-[10px] sm:text-[11px] font-mono text-zinc-400 truncate">
                  <span>sandbox:{viewportLogicalWidth}px{iframeScale < 1 && previewMode === 'vlm' ? ` (${Math.round(iframeScale * 100)}%)` : ''}</span>
                </div>
                <span className="hidden sm:inline text-[10px] font-mono text-zinc-500 shrink-0">Tap elements to inspect</span>
              </div>

              <div className={`flex-1 p-3 sm:p-5 flex items-start justify-center overflow-hidden ${activeTheme === 'clean_light' ? 'bg-slate-100' : activeTheme === 'vibrant_brand' ? 'bg-[#4c1d95]' : 'bg-[#0b0f19]'}`} onClick={() => setSelectedElementIndex(null)}>
                {previewMode === 'vlm' && (isVlmEngine || hasRefinedJsx) && codeSnippets.jsx ? (
                  <div ref={previewHostRef} className="w-full flex justify-center overflow-hidden">
                    <div
                      className="relative transition-all duration-300 rounded-2xl overflow-hidden border border-white/10 shadow-xl shrink-0"
                      style={{
                        width: `${Math.round(viewportLogicalWidth * iframeScale)}px`,
                        height: `${Math.round(iframeLogicalHeight * iframeScale)}px`,
                      }}
                    >
                      <iframe
                        title="Sketch2UI live component preview"
                        aria-label="Interactive preview of generated UI component"
                        sandbox="allow-scripts"
                        srcDoc={buildSandboxedPreviewDoc(codeSnippets.jsx, codeSnippets.tailwind, activeTheme)}
                        className="border-0 bg-transparent block"
                        style={{
                          width: `${viewportLogicalWidth}px`,
                          height: `${iframeLogicalHeight}px`,
                          transform: `scale(${iframeScale})`,
                          transformOrigin: 'top left',
                        }}
                      />
                    </div>
                  </div>
                ) : (
                <div className={`transition-all duration-300 w-full mx-auto ${
                  deviceView === 'mobile' ? 'max-w-[320px]' : deviceView === 'tablet' ? 'max-w-[420px]' : 'max-w-md'
                }`}>
                  <div className={`w-full p-6 space-y-4 ${THEME_PALETTES[activeTheme]?.card || 'rounded-3xl bg-[#090b10]/95 border border-white/10 shadow-2xl'}`}>
                    <h3 className={`text-lg font-bold tracking-tight text-center ${activeTheme === 'clean_light' ? 'text-slate-900' : 'text-white'}`}>{projectName}</h3>
                    {elements && elements.length > 0 ? (
                      elements.map((el, i) => {
                        const isSelected = selectedElementIndex === i;
                        const type = (el.name || "").toLowerCase();
                        const customText = (el.text || "").trim();

                        return (
                          <div
                            key={el.id || i}
                            className={`relative group rounded-2xl p-2 transition-all ${
                              isSelected
                                ? 'ring-2 ring-cyan-400 bg-cyan-500/[0.08] shadow-[0_0_20px_rgba(6,182,212,0.25)]'
                                : 'hover:ring-2 hover:ring-cyan-400 hover:bg-white/[0.04]'
                            }`}
                            title="Click to inspect and edit element"
                          >
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                setSelectedElementIndex(i);
                              }}
                              aria-pressed={isSelected}
                              aria-label={`Inspect ${el.name || 'component'}${customText ? `: ${customText}` : ''}`}
                              className="absolute inset-0 z-20 w-full h-full rounded-2xl cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
                            />
                            {/* Floating Element Pill on Hover/Select */}
                            <div aria-hidden="true" className={`absolute -top-2.5 right-2 px-2 py-0.5 rounded-full text-[9px] font-mono uppercase tracking-wider transition-opacity flex items-center gap-1 z-10 pointer-events-none ${
                              isSelected
                                ? 'bg-cyan-500 text-black font-bold shadow'
                                : 'bg-black/90 text-cyan-400 border border-cyan-500/30 opacity-0 group-hover:opacity-100'
                            }`}>
                              <span>{el.name || 'Component'}</span>
                              {isSelected && <span>• Inspected</span>}
                            </div>

                            {/* Rendered Element */}
                            <div aria-hidden="true" className="pointer-events-none">
                            {(() => {
                              const pal = THEME_PALETTES[activeTheme] || THEME_PALETTES.modern_dark;
                              const rawNoise = new Set([
                                'image', 'img', 'image asset', 'image placeholder', 'logo', 'photo',
                                'textbox', 'input', 'input_field', 'text_box', 'textfield',
                                'action button', 'button', 'button 1', 'button 2', 'container', 'card',
                                'lorem ipsum', 'user@example.com', 'you@example.com'
                              ]);
                              const cleanText = customText && !rawNoise.has(customText.toLowerCase()) ? customText : '';

                              // 0. FooterLink
                              if (
                                type === 'footerlink' || type === 'footer_link' || type === 'footer' ||
                                customText.toLowerCase().includes("don't have an account") ||
                                customText.toLowerCase().includes('already have an account')
                              ) {
                                const rawFooter = customText || "Don't have an account? Sign Up";
                                const parts = rawFooter.includes('?') ? rawFooter.split('?') : [rawFooter, el.highlight_text || 'Sign Up'];
                                const prefix = rawFooter.includes('?') ? `${parts[0].trim()}?` : parts[0];
                                const hi = el.highlight_text || (rawFooter.includes('?') ? parts.slice(1).join('?').trim() : 'Sign Up') || 'Sign Up';
                                return (
                                  <p className={pal.footerText}>
                                    {prefix} <span className={pal.footerLink}>{hi}</span>
                                  </p>
                                );
                              }

                              // 1. Heading: Bold <h2> typography block + optional subtitle
                              if (type === "heading" || type.includes("heading") || type.includes("title") || type.includes("header")) {
                                const headingText = cleanText || (i === 0 ? "Welcome Back" : "Section Heading");
                                const hLow = headingText.toLowerCase();
                                const sub = el.subtitle || (
                                  (hLow.includes('welcome back') || hLow.includes('sign in') || hLow.includes('login'))
                                    ? 'Sign in to continue to your account'
                                    : (hLow.includes('create account') || hLow.includes('sign up'))
                                      ? 'Get started with your free workspace'
                                      : null
                                );
                                return (
                                  <div className="w-full py-1 space-y-1">
                                    <h2 className={`${pal.heading} leading-snug`}>
                                      {headingText}
                                    </h2>
                                    {sub && <p className={pal.subtitle}>{sub}</p>}
                                  </div>
                                );
                              }

                              // 2. Button: Production gradient CTA button
                              if (type === "button" || type.includes("button") || type.includes("btn") || type.includes("submit")) {
                                const isSec = el.variant === 'secondary';
                                return (
                                  <button className={`w-full py-2.5 px-4 rounded-xl tracking-wide pointer-events-none flex items-center justify-center gap-2 ${
                                    isSec ? pal.secondaryBtn : pal.primaryBtn
                                  }`}>
                                    <span>{cleanText || (isSec ? "Cancel" : "Continue")}</span>
                                  </button>
                                );
                              }

                              // 3. TextBox: Explicit <label> + focus-ring <input>
                              if (type === "textbox" || type === "text_box" || type.includes("textbox") || type.includes("input") || type.includes("field") || type === "text") {
                                const rawLbl = el.label_above || (el.label && !Object.prototype.hasOwnProperty.call(COLOR_MAP, el.label.toLowerCase()) && !['input', 'textfield', 'input_field', 'text_box'].includes(el.label.toLowerCase()) ? el.label : '');
                                const ph = el.placeholder || cleanText || '';
                                const isPwd = el.type === 'password' || ph.toLowerCase().includes('password') || (rawLbl && rawLbl.toLowerCase().includes('password'));
                                const isEmail = el.type === 'email' || ph.toLowerCase().includes('email') || ph.includes('@') || (rawLbl && rawLbl.toLowerCase().includes('email'));
                                const labelText = rawLbl || (isEmail ? 'Email Address' : isPwd ? 'Password' : 'Full Name');
                                const placeholder = ph || (isEmail ? 'alex@company.com' : isPwd ? '••••••••' : `Enter ${labelText.toLowerCase()}...`);
                                return (
                                  <div className="w-full space-y-1.5">
                                    <label className={pal.label}>{labelText}</label>
                                    <input
                                      type={isPwd ? "password" : isEmail ? "email" : "text"}
                                      placeholder={placeholder}
                                      readOnly
                                      className={`w-full px-3.5 py-2.5 rounded-xl pointer-events-none ${pal.input}`}
                                    />
                                  </div>
                                );
                              }

                              // 4. Image / BrandHeader / HeroImage: Brand Emblem or Styled Visual
                              if (type === "image" || type.includes("image") || type.includes("img") || type.includes("photo") || type.includes("brand") || type.includes("hero")) {
                                const isGrid = el.is_grid || el.variant === 'grid' || type.includes("grid");
                                const isSmallSquare = Boolean(el.w && el.h && el.h > 0 && (el.w / el.h >= 0.55 && el.w / el.h <= 1.75) && el.w <= 180 && el.h <= 160);
                                const isLogo = type.includes('brand') || el.context === 'auth_logo' || (isSmallSquare && !type.includes('hero') && el.context !== 'banner');
                                const brandCaption = el.brand_name || cleanText;

                                if (isLogo && !isGrid) {
                                  return (
                                    <div className="flex flex-col items-center text-center space-y-2 py-1">
                                      <div className={`w-12 h-12 rounded-2xl ${pal.brandBg} flex items-center justify-center`}>
                                        <Layers className={`w-6 h-6 ${pal.brandIcon}`} />
                                      </div>
                                      {brandCaption && (
                                        <span className={pal.brandText}>{brandCaption}</span>
                                      )}
                                    </div>
                                  );
                                }
                                if (isGrid) {
                                  return (
                                    <div className="w-full grid grid-cols-2 gap-2.5">
                                      {[1, 2, 3, 4].map((tileIdx) => (
                                        <div
                                          key={tileIdx}
                                          className={`aspect-square rounded-2xl overflow-hidden ${pal.heroBg} flex flex-col items-center justify-center gap-1.5 p-2 text-center`}
                                        >
                                          <div className="w-7 h-7 rounded-lg bg-white/10 border border-white/15 flex items-center justify-center">
                                            <ImageIcon className={`w-3.5 h-3.5 ${pal.heroIcon}`} />
                                          </div>
                                          <span className={`text-[10px] ${pal.heroText}`}>
                                            {cleanText ? `${cleanText} ${tileIdx}` : `Preview ${tileIdx}`}
                                          </span>
                                        </div>
                                      ))}
                                    </div>
                                  );
                                }
                                return (
                                  <div className={`relative w-full aspect-video rounded-2xl overflow-hidden ${pal.heroBg} shadow-inner flex flex-col items-center justify-center gap-2 p-4 text-center`}>
                                    <div className="w-10 h-10 rounded-xl bg-white/10 border border-white/15 backdrop-blur-md flex items-center justify-center">
                                      <ImageIcon className={`w-5 h-5 ${pal.heroIcon}`} />
                                    </div>
                                    <span className={pal.heroText}>
                                      {brandCaption || "Featured Visual"}
                                    </span>
                                  </div>
                                );
                              }

                              // 5. Paragraph
                              if (type.includes("paragraph") || type.includes("desc")) {
                                return <p className={pal.paragraph}>{cleanText || "Turn sketches into production-ready UI components."}</p>;
                              }

                              // 6. Label
                              if (type.includes("label")) {
                                return <label className={pal.label}>{cleanText || "Email Address"}</label>;
                              }

                              // 7. CheckBox
                              if (type.includes("check")) {
                                return (
                                  <label className={`${pal.checkboxLabel} pointer-events-none`}>
                                    <input type="checkbox" className={pal.checkbox} readOnly />
                                    <span>{cleanText || "Remember me"}</span>
                                  </label>
                                );
                              }

                              // 8. RadioButton
                              if (type.includes("radio")) {
                                return (
                                  <label className={`${pal.checkboxLabel} pointer-events-none`}>
                                    <input type="radio" name={`preview-radio-${el.id || i}`} defaultChecked readOnly className={pal.checkbox} />
                                    <span>{cleanText || "Radio Option"}</span>
                                  </label>
                                );
                              }

                              // 9. Select / Dropdown
                              if (type.includes("select") || type.includes("dropdown")) {
                                return (
                                  <select disabled className={`w-full px-3.5 py-2.5 rounded-xl text-xs pointer-events-none ${pal.select}`}>
                                    <option>{cleanText || "Select Option"}</option>
                                  </select>
                                );
                              }

                              // 10. Link
                              if (type.includes("link") || type.includes("anchor")) {
                                return <span className={pal.link}>{cleanText || "Forgot Password?"}</span>;
                              }

                              return (
                                <div className={`p-3 rounded-xl text-xs ${pal.fallbackBox}`}>
                                  {cleanText || el.name || "Component"}
                                </div>
                              );
                            })()}
                            </div>
                          </div>
                        );
                      })
                    ) : (
                      <div className="text-center p-8 text-xs font-mono text-zinc-500">
                        No elements in layout. Click New Project or Reset AI.
                      </div>
                    )}
                  </div>
                </div>
                )}
              </div>

              <div className="px-4 py-2 bg-black/30 border-t border-white/5 flex items-center justify-between text-[11px] text-zinc-400 font-mono">
                <span className="flex items-center gap-1.5 text-emerald-400">
                  <CheckCircle2 className="w-3 h-3" />
                  <span>{previewMode === 'vlm' && (isVlmEngine || hasRefinedJsx) ? 'Live Interactive JSX Preview' : 'Deterministic AST Renderer'}</span>
                </span>
                <span className="text-zinc-500">{previewMode === 'vlm' && (isVlmEngine || hasRefinedJsx) ? 'Live Tailwind Sandbox' : 'Interactive Canvas'}</span>
              </div>
            </div>

            {/* Compact Refine UI with AI Bar */}
            <form
              onSubmit={(e) => handleRefineUi(e)}
              className="p-3 rounded-2xl bg-white/[0.02] border border-white/10 space-y-2.5"
            >
              <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2">
                <div className="flex items-center gap-2 flex-1 min-w-0">
                  <div className="w-8 h-8 rounded-lg bg-gradient-to-tr from-cyan-500/20 to-fuchsia-500/20 border border-cyan-500/30 flex items-center justify-center shrink-0">
                    <Wand2 className="w-3.5 h-3.5 text-cyan-400" aria-hidden="true" />
                  </div>
                  <label htmlFor="refine-ui-input" className="sr-only">
                    Refine UI with AI instruction
                  </label>
                  <input
                    id="refine-ui-input"
                    type="text"
                    value={refineInput}
                    onChange={(e) => setRefineInput(e.target.value)}
                    disabled={isRefining}
                    placeholder='Refine UI with AI... (e.g., "Make it light mode")'
                    className="flex-1 min-w-0 min-h-[38px] bg-white/[0.04] border border-white/10 rounded-xl px-3 py-2 text-xs text-white placeholder-zinc-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 focus:border-cyan-400 disabled:opacity-50"
                  />
                </div>
                <button
                  type="submit"
                  disabled={isRefining || !refineInput.trim()}
                  className="min-h-[38px] flex items-center justify-center gap-1.5 px-3.5 py-2 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 text-xs font-semibold text-white shadow-[0_0_15px_rgba(6,182,212,0.25)] transition-all cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed shrink-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
                >
                  {isRefining ? (
                    <>
                      <Loader2 className="w-3.5 h-3.5 animate-spin" aria-hidden="true" />
                      <span>Refining...</span>
                    </>
                  ) : (
                    <>
                      <Sparkles className="w-3.5 h-3.5" aria-hidden="true" />
                      <span>Refine</span>
                    </>
                  )}
                </button>
              </div>
              {refineError && (
                <p role="alert" className="text-[11px] font-mono text-rose-400 px-1">{refineError}</p>
              )}
            </form>
          </div>

          {/* RIGHT: Generated Code Tabs & Actions */}
          <div className="order-3 lg:order-3 lg:col-span-4 space-y-3 min-w-0">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <span className="text-[11px] font-mono uppercase tracking-wider text-zinc-400 flex items-center gap-2 shrink-0">
                <FileCode2 className="w-3.5 h-3.5 text-cyan-400" aria-hidden="true" />
                Live Generated Code
              </span>
              <div className="flex items-center gap-1.5 overflow-x-auto flex-nowrap sm:flex-wrap max-w-full">
                <button 
                  type="button"
                  onClick={handleCopy}
                  aria-label={copied ? 'Code copied to clipboard' : 'Copy generated code'}
                  className="min-h-[38px] shrink-0 whitespace-nowrap flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white/5 hover:bg-white/10 text-xs text-zinc-300 hover:text-white transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
                >
                  {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" aria-hidden="true" /> : <Copy className="w-3.5 h-3.5" aria-hidden="true" />}
                  <span>{copied ? 'Copied' : 'Copy'}</span>
                </button>
                <button 
                  type="button"
                  onClick={handleDownloadFile}
                  aria-label="Download single JSX file"
                  className="min-h-[38px] shrink-0 whitespace-nowrap flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white/5 hover:bg-white/10 text-xs text-zinc-300 hover:text-white transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
                  title="Download single .JSX file"
                >
                  <Download className="w-3.5 h-3.5" aria-hidden="true" />
                  <span>.JSX</span>
                </button>
                <button 
                  type="button"
                  onClick={handleExportZip}
                  disabled={isExportingZip}
                  aria-label="Download full project ZIP"
                  className="min-h-[38px] shrink-0 whitespace-nowrap flex items-center gap-1 px-2.5 py-1 rounded-lg bg-cyan-500/10 hover:bg-cyan-500/20 text-xs text-cyan-300 hover:text-cyan-200 transition-all cursor-pointer disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
                  title="Download Full Project ZIP"
                >
                  {isExportingZip ? (
                    <>
                      <Loader2 className="w-3.5 h-3.5 animate-spin text-cyan-400" aria-hidden="true" />
                      <span>Packaging...</span>
                    </>
                  ) : (
                    <>
                      <FileArchive className="w-3.5 h-3.5 text-cyan-400" aria-hidden="true" />
                      <span>.ZIP</span>
                    </>
                  )}
                </button>
              </div>
            </div>

            <div className="rounded-2xl border border-white/10 bg-[#06080d] shadow-2xl flex flex-col min-h-[360px] lg:min-h-[500px] overflow-hidden min-w-0">
              <div role="tablist" aria-label="Generated code format" className="flex items-center border-b border-white/5 px-3 pt-2 gap-1 bg-[#090b10] overflow-x-auto flex-nowrap">
                {['jsx', 'tailwind', 'json'].map((tab) => (
                  <button 
                    key={tab}
                    type="button"
                    role="tab"
                    aria-selected={codeTab === tab}
                    aria-label={`View ${tab.toUpperCase()} code`}
                    onClick={() => setCodeTab(tab)}
                    className={`min-h-[38px] shrink-0 px-3 py-1.5 rounded-t-lg text-xs font-mono transition-all uppercase cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 ${
                      codeTab === tab 
                        ? 'bg-[#06080d] text-cyan-400 border-t border-x border-white/10' 
                        : 'text-zinc-400 hover:text-zinc-200'
                    }`}
                  >
                    {tab}
                  </button>
                ))}
              </div>

              <pre className="flex-1 p-4 font-mono text-[11px] text-zinc-300 overflow-x-auto leading-relaxed max-h-[420px] lg:max-h-[460px] selection:bg-cyan-500/30">
                <code>{codeSnippets[codeTab]}</code>
              </pre>
            </div>
          </div>

        </main>
      </div>

      {/* 3. Component Inspector Drawer */}
      {selectedElement && (
        <ComponentInspector
          element={selectedElement}
          onUpdateElement={handleUpdateElement}
          onDeleteElement={() => handleDeleteElement(selectedElementIndex)}
          onClose={() => setSelectedElementIndex(null)}
        />
      )}

      {/* Floating Save Toast Feedback */}
      {showToast && (
        <div role="status" aria-live="polite" className="fixed bottom-6 right-6 z-50 flex items-center gap-2.5 px-4 py-2.5 rounded-xl bg-[#090b10]/95 border border-emerald-500/40 text-emerald-300 text-xs font-mono shadow-[0_0_25px_rgba(16,185,129,0.2)] backdrop-blur-xl">
          <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" aria-hidden="true" />
          <span>{toastMessage}</span>
        </div>
      )}

    </div>
  );
}