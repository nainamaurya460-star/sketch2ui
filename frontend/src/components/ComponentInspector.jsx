import React, { useEffect } from 'react';
import { 
  X, 
  Trash2, 
  Sliders, 
  Type, 
  Layers, 
  Palette, 
  Maximize2 
} from 'lucide-react';

const COMPONENT_TYPES = [
  { value: 'Button', label: 'Button' },
  { value: 'TextBox', label: 'TextBox' },
  { value: 'Heading', label: 'Heading' },
  { value: 'BrandHeader', label: 'BrandHeader' },
  { value: 'HeroImage', label: 'HeroImage' },
  { value: 'Image', label: 'Image' },
  { value: 'CheckBox', label: 'CheckBox' },
  { value: 'Link', label: 'Link' },
  { value: 'FooterLink', label: 'FooterLink' },
  { value: 'Paragraph', label: 'Paragraph' },
  { value: 'Label', label: 'Label' },
  { value: 'RadioButton', label: 'RadioButton' },
  { value: 'Select', label: 'Select' },
];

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

export default function ComponentInspector({ element, onUpdateElement, onDeleteElement, onClose }) {
  useEffect(() => {
    if (!element) return;
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [element, onClose]);

  if (!element) return null;

  const currentType = element.name || 'TextBox';
  const normalizedType = currentType.toLowerCase();
  const isButton = ['button', 'btn', 'submit'].includes(normalizedType);
  const isInputField = ['textbox', 'text_box', 'input', 'input_field', 'textfield', 'select', 'dropdown'].includes(normalizedType);
  const isBrandHeader = ['brandheader', 'brand_header'].includes(normalizedType);

  return (
    <>
      {/* Mobile/Tablet Backdrop */}
      <div
        className="fixed inset-0 bg-black/70 backdrop-blur-sm z-30 xl:hidden"
        onClick={onClose}
        aria-hidden="true"
      />
      <aside
        aria-label="Element inspector"
        className="fixed inset-y-0 right-0 xl:static w-full max-w-[340px] sm:w-80 border-l border-white/10 bg-[#090b10]/95 backdrop-blur-2xl flex flex-col h-full z-40 xl:z-20 shrink-0 shadow-2xl animate-in slide-in-from-right duration-200"
      >
      
      {/* Header */}
      <div className="min-h-[56px] px-4 sm:px-5 border-b border-white/10 flex items-center justify-between shrink-0 bg-white/[0.01]">
        <div className="flex items-center gap-2">
          <div className="w-6 h-6 rounded-lg bg-cyan-500/10 border border-cyan-500/20 flex items-center justify-center">
            <Sliders className="w-3.5 h-3.5 text-cyan-400" aria-hidden="true" />
          </div>
          <span className="text-xs font-semibold text-white tracking-wide uppercase font-mono">
            Element Inspector
          </span>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close element inspector"
          className="min-h-[38px] min-w-[38px] flex items-center justify-center rounded-lg text-zinc-400 hover:text-white hover:bg-white/5 transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
          title="Close Inspector"
        >
          <X className="w-4 h-4" aria-hidden="true" />
        </button>
      </div>

      {/* Body */}
      <div className="flex-1 overflow-y-auto p-5 space-y-6">
        
        {/* Active Badge & Summary */}
        <div className="p-3.5 rounded-2xl bg-white/[0.02] border border-white/5 space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-[10px] font-mono uppercase tracking-wider text-zinc-500">
              Component Type
            </span>
            <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
              {element.conf || '100%'}
            </span>
          </div>
          <div className="flex items-center gap-2">
            <span className={`w-2.5 h-2.5 rounded-full ${element.color || COLOR_MAP[currentType.toLowerCase()] || 'bg-cyan-500'}`} />
            <span className="text-sm font-semibold text-white">
              {element.name || 'Component'}
            </span>
          </div>
        </div>

        {/* 1. Component Type Dropdown */}
        <div className="space-y-2">
          <label htmlFor="inspector-component-type" className="text-[11px] font-mono text-zinc-400 flex items-center gap-1.5">
            <Layers className="w-3 h-3 text-cyan-400" aria-hidden="true" />
            <span>Swap Component Type</span>
          </label>
          <select
            id="inspector-component-type"
            value={currentType}
            onChange={(e) => {
              const newType = e.target.value;
              onUpdateElement({
                name: newType,
                color: COLOR_MAP[newType.toLowerCase()] || 'bg-cyan-500'
              });
            }}
            className="w-full px-3 py-2 rounded-xl bg-white/5 border border-white/10 text-xs text-white focus:outline-none focus:border-cyan-500/50 focus-visible:ring-2 focus-visible:ring-cyan-400 cursor-pointer"
          >
            {COMPONENT_TYPES.map(type => (
              <option key={type.value} value={type.value} className="bg-[#090b10] text-white">
                {type.label}
              </option>
            ))}
          </select>
        </div>

        {/* 2. Text / Label & Placeholder Inputs */}
        <div className="space-y-2">
          <label htmlFor="inspector-element-text" className="text-[11px] font-mono text-zinc-400 flex items-center gap-1.5">
            <Type className="w-3 h-3 text-cyan-400" aria-hidden="true" />
            <span>
              {isButton
                ? 'Button Label'
                : isInputField
                  ? 'Field Label'
                  : isBrandHeader
                    ? 'Brand Name'
                    : 'Label / Text'}
            </span>
          </label>
          <input
            id="inspector-element-text"
            type="text"
            value={
              isInputField
                ? (element.label_above ?? element.text ?? '')
                : isBrandHeader
                  ? (element.brand_name ?? element.text ?? '')
                  : (element.text || '')
            }
            placeholder={
              isButton
                ? 'e.g. Submit, Cancel'
                : isInputField
                  ? 'e.g. Email Address'
                  : isBrandHeader
                    ? 'e.g. Acme Cloud'
                    : 'e.g. Welcome Back'
            }
            onChange={(e) => {
              const val = e.target.value;
              if (isInputField) {
                onUpdateElement({ label_above: val, text: val });
              } else if (isBrandHeader) {
                onUpdateElement({ brand_name: val, text: val });
              } else {
                onUpdateElement({ text: val });
              }
            }}
            className="w-full px-3.5 py-2.5 rounded-xl bg-white/5 border border-white/10 text-xs text-white placeholder-zinc-400 focus:outline-none focus:border-cyan-500/50 focus-visible:ring-2 focus-visible:ring-cyan-400"
          />
        </div>

        {isInputField && (
          <div className="space-y-2">
            <label htmlFor="inspector-element-placeholder" className="text-[11px] font-mono text-zinc-400 flex items-center gap-1.5">
              <Type className="w-3 h-3 text-cyan-400" aria-hidden="true" />
              <span>Placeholder Text</span>
            </label>
            <input
              id="inspector-element-placeholder"
              type="text"
              value={element.placeholder ?? ''}
              placeholder="e.g. alex@company.com"
              onChange={(e) => onUpdateElement({ placeholder: e.target.value })}
              className="w-full px-3.5 py-2.5 rounded-xl bg-white/5 border border-white/10 text-xs text-white placeholder-zinc-400 focus:outline-none focus:border-cyan-500/50 focus-visible:ring-2 focus-visible:ring-cyan-400"
            />
          </div>
        )}

        {/* 3. Button Variant Toggle */}
        {isButton && (
          <div className="space-y-2">
            <span className="text-[11px] font-mono text-zinc-400 flex items-center gap-1.5">
              <Palette className="w-3 h-3 text-cyan-400" aria-hidden="true" />
              <span>Button Variant</span>
            </span>
            <div role="group" aria-label="Button variant" className="grid grid-cols-2 gap-2">
              <button
                type="button"
                aria-pressed={element.variant !== 'secondary'}
                onClick={() => onUpdateElement({ variant: 'primary' })}
                className={`py-2 px-3 rounded-xl text-xs font-semibold transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 ${
                  (element.variant !== 'secondary')
                    ? 'bg-cyan-500 text-black shadow-lg shadow-cyan-500/20'
                    : 'bg-white/5 text-zinc-400 border border-white/10 hover:text-white'
                }`}
              >
                Primary
              </button>
              <button
                type="button"
                aria-pressed={element.variant === 'secondary'}
                onClick={() => onUpdateElement({ variant: 'secondary' })}
                className={`py-2 px-3 rounded-xl text-xs font-semibold transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 ${
                  element.variant === 'secondary'
                    ? 'border border-cyan-400 text-cyan-400 bg-cyan-500/10'
                    : 'bg-white/5 text-zinc-400 border border-white/10 hover:text-white'
                }`}
              >
                Secondary
              </button>
            </div>
          </div>
        )}

        {/* 4. Geometry / Bounding Box Details */}
        {Array.isArray(element.box) && (
          <div className="p-3.5 rounded-2xl bg-white/[0.02] border border-white/5 space-y-2 text-[11px] font-mono text-zinc-400">
            <span className="flex items-center gap-1.5 text-zinc-300">
              <Maximize2 className="w-3 h-3 text-cyan-400" />
              <span>Bounding Coordinates</span>
            </span>
            <div className="grid grid-cols-2 gap-2 text-[10px] text-zinc-500 pt-1">
              <div>Top-Left: [{element.box[0]}, {element.box[1]}]</div>
              <div>Btm-Right: [{element.box[2]}, {element.box[3]}]</div>
            </div>
          </div>
        )}

      </div>

      {/* Footer Actions */}
      <div className="p-5 border-t border-white/10 bg-[#090b10] shrink-0 space-y-2">
        <button
          type="button"
          onClick={() => onDeleteElement(element.id || element)}
          aria-label={`Delete ${currentType} component`}
          className="w-full min-h-[40px] flex items-center justify-center gap-2 py-2.5 rounded-xl bg-rose-500/10 hover:bg-rose-500/20 border border-rose-500/30 text-rose-400 text-xs font-semibold transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-rose-400"
        >
          <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
          <span>Delete Component</span>
        </button>
      </div>

      </aside>
    </>
  );
}
