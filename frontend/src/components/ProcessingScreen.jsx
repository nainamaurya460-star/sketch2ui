import React from 'react';
import { 
  Sparkles, 
  Eye, 
  Grid2X2, 
  Network, 
  Code2, 
  Layers, 
  Check, 
  Loader2, 
  Cpu, 
  FileText,
  Save, 
  ArrowRight, 
  HelpCircle,
  Clock,
  Activity
} from 'lucide-react';

export default function ProcessingScreen({
  onComplete,
  activeStep = 'Normalizing sketch...',
  progress = 30,
  jobData = null
}) {
  const currentStepText = jobData?.step || activeStep || 'Analyzing sketch using AI...';
  const currentProgressPct = typeof jobData?.progress === 'number' ? jobData.progress : (progress || 30);
  const estSeconds = jobData?.estimated_remaining_seconds != null ? jobData.estimated_remaining_seconds : 1.5;

  return (
    <div className="flex-1 flex flex-col min-h-screen bg-[#070709] text-white overflow-y-auto">
      
      {/* 1. Header Bar */}
      <header className="h-16 border-b border-white/10 bg-[#070709]/80 backdrop-blur-xl px-8 flex items-center justify-between sticky top-0 z-20">
        <div className="flex items-center gap-2">
          <span className="text-xs text-zinc-500">✏️</span>
          <span className="text-sm font-medium text-zinc-200">Async Inference Pipeline</span>
          {jobData?.job_id && (
            <span className="px-2 py-0.5 rounded-full bg-cyan-500/10 border border-cyan-500/20 text-cyan-400 font-mono text-[10px]">
              JOB: {jobData.job_id.slice(0, 8)}
            </span>
          )}
        </div>
        <div className="flex items-center gap-3">
          <button className="flex items-center gap-1.5 px-4 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-xs font-medium text-zinc-300 transition-all cursor-pointer">
            <Save className="w-3.5 h-3.5" />
            <span>Save</span>
          </button>
          <button 
            onClick={onComplete}
            className="flex items-center gap-1.5 px-4 py-1.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 text-xs font-medium text-white shadow-[0_0_15px_rgba(6,182,212,0.3)] transition-all cursor-pointer"
          >
            <span>Skip</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </header>

      {/* 2. Main Content Grid */}
      <div className="p-8 max-w-7xl mx-auto w-full grid grid-cols-1 xl:grid-cols-12 gap-8 items-start">
        
        {/* Left 9-Column: Active Pipeline Stage */}
        <div className="xl:col-span-9 space-y-6">
          
          {/* Headline & Dynamic Progress Bar */}
          <div className="p-6 rounded-2xl bg-white/[0.02] border border-white/10 backdrop-blur-xl space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <div className="w-8 h-8 rounded-lg bg-cyan-500/10 border border-cyan-500/30 flex items-center justify-center text-cyan-400">
                  <Activity className="w-4 h-4 animate-pulse" />
                </div>
                <div>
                  <h2 className="text-base font-semibold tracking-tight text-white flex items-center gap-2">
                    <span>Synthesizing Wireframe</span>
                    <span className="text-cyan-400 font-mono text-xs font-normal">({currentProgressPct}%)</span>
                  </h2>
                  <p className="text-xs text-zinc-400 flex items-center gap-1.5">
                    <Loader2 className="w-3 h-3 animate-spin text-cyan-400 shrink-0" />
                    <span>{currentStepText}</span>
                  </p>
                </div>
              </div>

              {estSeconds > 0 && (
                <div className="text-right">
                  <span className="text-[10px] uppercase font-mono text-zinc-500">Estimated</span>
                  <p className="text-xs font-mono text-cyan-400">~{estSeconds.toFixed(1)}s left</p>
                </div>
              )}
            </div>

            {/* Glowing Linear Progress Bar */}
            <div className="w-full bg-white/5 rounded-full h-2 overflow-hidden border border-white/10">
              <div 
                className="h-full bg-gradient-to-r from-cyan-500 via-blue-500 to-purple-500 transition-all duration-300 shadow-[0_0_12px_rgba(6,182,212,0.5)]"
                style={{ width: `${Math.min(100, Math.max(8, currentProgressPct))}%` }}
              />
            </div>
          </div>

          {/* Stepper Pipeline Pills (Top Stage Tracker) */}
          <div className="p-5 rounded-2xl bg-white/[0.02] border border-white/10 backdrop-blur-xl flex items-center justify-between overflow-x-auto gap-2">
            
            {/* Step 1: Normalizing */}
            <div className="flex flex-col items-center gap-2">
              <div className={`relative w-11 h-11 rounded-2xl border flex items-center justify-center shadow-lg transition-all ${
                currentProgressPct >= 15 
                  ? 'bg-cyan-500/10 border-cyan-500/40 text-cyan-400' 
                  : 'bg-white/5 border-white/10 text-zinc-500'
              }`}>
                <FileText className="w-5 h-5" />
                {currentProgressPct >= 25 && (
                  <span className="absolute -bottom-1 -right-1 w-4 h-4 rounded-full bg-emerald-500 flex items-center justify-center text-[9px] text-black font-bold">✓</span>
                )}
              </div>
              <span className="text-[11px] font-mono text-zinc-400">Normalize</span>
            </div>

            <div className={`h-[2px] flex-1 ${currentProgressPct >= 25 ? 'bg-cyan-500/60' : 'bg-white/10'}`} />

            {/* Step 2: Warp & Perspective */}
            <div className="flex flex-col items-center gap-2">
              <div className={`relative w-11 h-11 rounded-2xl border flex items-center justify-center shadow-lg transition-all ${
                currentProgressPct >= 25 
                  ? 'bg-cyan-500/10 border-cyan-500/40 text-cyan-400' 
                  : 'bg-white/5 border-white/10 text-zinc-500'
              }`}>
                <Eye className="w-5 h-5" />
                {currentProgressPct >= 50 && (
                  <span className="absolute -bottom-1 -right-1 w-4 h-4 rounded-full bg-emerald-500 flex items-center justify-center text-[9px] text-black font-bold">✓</span>
                )}
              </div>
              <span className="text-[11px] font-mono text-zinc-400">Perspective</span>
            </div>

            <div className={`h-[2px] flex-1 ${currentProgressPct >= 50 ? 'bg-cyan-500/60' : 'bg-white/10'}`} />

            {/* Step 3: Components YOLO */}
            <div className="flex flex-col items-center gap-2">
              <div className={`relative w-11 h-11 rounded-2xl border flex items-center justify-center shadow-lg transition-all ${
                currentProgressPct >= 50 
                  ? 'bg-cyan-500/10 border-cyan-500/40 text-cyan-400' 
                  : 'bg-white/5 border-white/10 text-zinc-500'
              }`}>
                <Grid2X2 className="w-5 h-5" />
                {currentProgressPct >= 75 && (
                  <span className="absolute -bottom-1 -right-1 w-4 h-4 rounded-full bg-emerald-500 flex items-center justify-center text-[9px] text-black font-bold">✓</span>
                )}
              </div>
              <span className="text-[11px] font-mono text-zinc-400">Components</span>
            </div>

            <div className={`h-[2px] flex-1 ${currentProgressPct >= 75 ? 'bg-purple-500/60' : 'bg-white/10'}`} />

            {/* Step 4: Spatial OCR & Structure */}
            <div className="flex flex-col items-center gap-2">
              <div className={`relative w-11 h-11 rounded-2xl border flex items-center justify-center shadow-lg transition-all ${
                currentProgressPct >= 75 
                  ? 'bg-purple-500/20 border-purple-400 text-purple-300' 
                  : 'bg-white/5 border-white/10 text-zinc-500'
              }`}>
                <Network className="w-5 h-5" />
                {currentProgressPct >= 90 && (
                  <span className="absolute -bottom-1 -right-1 w-4 h-4 rounded-full bg-emerald-500 flex items-center justify-center text-[9px] text-black font-bold">✓</span>
                )}
              </div>
              <span className="text-[11px] font-mono text-zinc-400">Spatial OCR</span>
            </div>

            <div className={`h-[2px] flex-1 ${currentProgressPct >= 90 ? 'bg-purple-500/60' : 'bg-white/10'}`} />

            {/* Step 5: Code Synthesis */}
            <div className="flex flex-col items-center gap-2">
              <div className={`relative w-11 h-11 rounded-2xl border flex items-center justify-center shadow-lg transition-all ${
                currentProgressPct >= 90 
                  ? 'bg-gradient-to-r from-cyan-500/20 to-purple-500/20 border-cyan-400 text-cyan-300' 
                  : 'bg-white/5 border-white/10 text-zinc-500'
              }`}>
                <Code2 className="w-5 h-5" />
                {currentProgressPct >= 100 && (
                  <span className="absolute -bottom-1 -right-1 w-4 h-4 rounded-full bg-emerald-500 flex items-center justify-center text-[9px] text-black font-bold">✓</span>
                )}
              </div>
              <span className="text-[11px] font-mono text-zinc-400">React Code</span>
            </div>

          </div>

          {/* Center Visual Processing Pipeline Grid */}
          <div className="p-8 rounded-3xl bg-white/[0.015] border border-white/10 backdrop-blur-2xl grid grid-cols-1 md:grid-cols-3 gap-6 items-center justify-center min-h-[340px]">
            
            {/* Box 1: Wireframe Sketch Input */}
            <div className="relative p-4 rounded-2xl bg-[#0c0f16] border border-white/15 shadow-xl flex flex-col items-center">
              <span className="text-[10px] font-mono uppercase tracking-widest text-zinc-400 mb-3">Input Wireframe</span>
              <div className="w-full h-44 rounded-xl border border-dashed border-zinc-700/80 p-3 space-y-2.5 bg-[#07090e]">
                <div className="text-[11px] font-mono text-zinc-400 pb-1 border-b border-zinc-800">Wireframe Layout</div>
                <div className="w-8 h-8 rounded border border-zinc-700 flex items-center justify-center text-[10px] text-zinc-500">Img</div>
                <div className="h-4 rounded bg-zinc-800/80 border border-zinc-700 text-[9px] text-zinc-500 px-2 flex items-center">Email input</div>
                <div className="h-4 rounded bg-zinc-800/80 border border-zinc-700 text-[9px] text-zinc-500 px-2 flex items-center">Password</div>
                <div className="h-5 rounded bg-zinc-700 text-[9px] text-zinc-300 flex items-center justify-center font-mono">Submit</div>
              </div>
            </div>

            {/* Box 2: Center YOLOv8 + OCR Processor Node */}
            <div className="flex flex-col items-center justify-center">
              <div className="w-24 h-24 rounded-3xl bg-gradient-to-br from-indigo-600 via-purple-600 to-pink-600 p-[1px] shadow-[0_0_35px_rgba(168,85,247,0.4)]">
                <div className="w-full h-full rounded-3xl bg-[#0b0c14] flex flex-col items-center justify-center space-y-1">
                  <Cpu className="w-8 h-8 text-cyan-400 animate-spin [animation-duration:10s]" />
                  <span className="text-[11px] font-bold tracking-widest text-white">YOLOv8</span>
                  <span className="text-[9px] text-purple-400 font-mono">Inferencing</span>
                </div>
              </div>
            </div>

            {/* Box 3: Hierarchy Tree Output */}
            <div className="p-4 rounded-2xl bg-[#0c0f16] border border-cyan-500/20 shadow-xl space-y-2">
              <div className="flex items-center gap-1.5 pb-2 border-b border-white/5 text-[10px] font-mono text-cyan-400">
                <Network className="w-3.5 h-3.5" />
                <span>Element Hierarchy</span>
              </div>
              <div className="font-mono text-xs space-y-1.5 text-zinc-300">
                <p className="text-purple-400">▾ container</p>
                <p className="pl-3 text-cyan-400">▸ input (email)</p>
                <p className="pl-3 text-cyan-400">▸ input (password)</p>
                <p className="pl-3 text-pink-400">▸ button (submit)</p>
              </div>
            </div>

          </div>

        </div>

        {/* Right 3-Column: Quick Info & Telemetry Cards */}
        <div className="xl:col-span-3 space-y-6">
          
          {/* Card 1: Processing Steps */}
          <div className="p-5 rounded-2xl bg-white/[0.02] border border-white/10 space-y-4">
            <h3 className="text-xs font-semibold tracking-wider uppercase text-zinc-400 font-mono">
              Pipeline Stages
            </h3>
            <div className="space-y-3 text-xs">
              <div className="flex items-center justify-between text-zinc-300">
                <span className={`flex items-center gap-2 ${currentProgressPct >= 25 ? 'text-emerald-400' : 'text-zinc-500'}`}>
                  {currentProgressPct >= 25 ? <Check className="w-3.5 h-3.5" /> : <Clock className="w-3.5 h-3.5" />}
                  Decompression & Normalization
                </span>
                <span className="text-[10px] font-mono text-zinc-500">
                  {currentProgressPct >= 25 ? 'Done' : 'Pending'}
                </span>
              </div>

              <div className="flex items-center justify-between text-zinc-300">
                <span className={`flex items-center gap-2 ${currentProgressPct >= 50 ? 'text-emerald-400' : currentProgressPct >= 25 ? 'text-cyan-400' : 'text-zinc-500'}`}>
                  {currentProgressPct >= 50 ? <Check className="w-3.5 h-3.5" /> : currentProgressPct >= 25 ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Clock className="w-3.5 h-3.5" />}
                  Component Detection
                </span>
                <span className="text-[10px] font-mono text-zinc-500">
                  {currentProgressPct >= 50 ? 'Done' : currentProgressPct >= 25 ? 'Active' : 'Pending'}
                </span>
              </div>

              <div className="flex items-center justify-between text-zinc-300">
                <span className={`flex items-center gap-2 ${currentProgressPct >= 75 ? 'text-emerald-400' : currentProgressPct >= 50 ? 'text-cyan-400' : 'text-zinc-500'}`}>
                  {currentProgressPct >= 75 ? <Check className="w-3.5 h-3.5" /> : currentProgressPct >= 50 ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Clock className="w-3.5 h-3.5" />}
                  Spatial OCR Extraction
                </span>
                <span className="text-[10px] font-mono text-zinc-500">
                  {currentProgressPct >= 75 ? 'Done' : currentProgressPct >= 50 ? 'Active' : 'Pending'}
                </span>
              </div>

              <div className="flex items-center justify-between text-zinc-300">
                <span className={`flex items-center gap-2 ${currentProgressPct >= 100 ? 'text-emerald-400' : currentProgressPct >= 75 ? 'text-purple-400' : 'text-zinc-500'}`}>
                  {currentProgressPct >= 100 ? <Check className="w-3.5 h-3.5" /> : currentProgressPct >= 75 ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Clock className="w-3.5 h-3.5" />}
                  React + Tailwind Code
                </span>
                <span className="text-[10px] font-mono text-zinc-500">
                  {currentProgressPct >= 100 ? 'Done' : currentProgressPct >= 75 ? 'Active' : 'Pending'}
                </span>
              </div>
            </div>
          </div>

          {/* Card 2: Quick Info Metadata */}
          <div className="p-5 rounded-2xl bg-white/[0.02] border border-white/10 space-y-3">
            <h3 className="text-xs font-semibold tracking-wider uppercase text-zinc-400 font-mono">
              Job Telemetry
            </h3>
            <div className="space-y-2.5 text-xs">
              <div className="flex justify-between items-center">
                <span className="text-zinc-500">Mode</span>
                <span className="text-cyan-400 font-mono">Async Task Runner</span>
              </div>
              <div className="flex justify-between items-center">
                <span className="text-zinc-500">Max Upload Cap</span>
                <span className="text-zinc-200 font-mono">8 MB</span>
              </div>
              <div className="flex justify-between items-center">
                <span className="text-zinc-500">Pixel Safety Limit</span>
                <span className="text-zinc-200 font-mono">10 Megapixels</span>
              </div>
              <div className="flex justify-between items-center">
                <span className="text-zinc-500">Target Output</span>
                <span className="text-cyan-400 font-mono">React 19 + Tailwind</span>
              </div>
            </div>
          </div>

          {/* Card 3: Architecture Tip */}
          <div className="p-4 rounded-2xl bg-cyan-500/5 border border-cyan-500/15 space-y-1.5">
            <div className="flex items-center gap-1.5 text-cyan-400 text-xs font-medium">
              <HelpCircle className="w-3.5 h-3.5" />
              <span>Concurrency Guard</span>
            </div>
            <p className="text-[11px] text-zinc-400 leading-relaxed">
              Inferences are managed through an in-memory worker queue to protect CPU and memory from buffer overflow during heavy loads.
            </p>
          </div>

        </div>

      </div>

    </div>
  );
}
