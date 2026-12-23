import React, { useEffect, useRef, useState } from "react";
import ProcessingScreen from "./ProcessingScreen";
import StudioResultView from "./StudioResultView";
import CameraCaptureModal from "./CameraCaptureModal";
import { predictSketch, predictSketchAsync, pollJobUntilComplete, createProject } from "../services/api";
import { saveProject, fileToDataUrl } from "../services/storage";
import { useAuth } from "../context/AuthContext";
import { generateJsxAndTailwind } from "../utils/astCodeGenerator";

import {
  Sparkles,
  Plus,
  Layout,
  FolderGit2,
  History,
  BookOpen,
  GitBranch,
  Settings,
  Save,
  Download,
  CloudUpload,
  FolderOpen,
  Camera,
  Lightbulb,
  CheckCircle2,
  ChevronDown,
  ArrowLeft,
  AlertCircle,
  RefreshCw,
  Menu,
  X,
} from "lucide-react";

export default function StudioWorkspace({
  onBack,
  onNavigate,
  isDemoMode = false,
  initialProject = null,
}) {
  const { isAuthenticated, token } = useAuth();
  // --------------------------------------------------
  // STATES
  // --------------------------------------------------
  const [workflowState, setWorkflowState] = useState(
    initialProject ? "result" : isDemoMode ? "processing" : "upload"
  );
  const [dragActive, setDragActive] = useState(false);
  const [resultData, setResultData] = useState(initialProject || null);
  const [previewImage, setPreviewImage] = useState(initialProject?.thumbnail || initialProject?.preview || null);
  const [errorMessage, setErrorMessage] = useState("");
  const [lastUploadedFile, setLastUploadedFile] = useState(null);
  const [isCameraModalOpen, setIsCameraModalOpen] = useState(false);
  const [processingStep, setProcessingStep] = useState("Normalizing sketch...");
  const [processingProgress, setProcessingProgress] = useState(15);
  const [activeJob, setActiveJob] = useState(null);
  const [selectedTheme, setSelectedTheme] = useState(initialProject?.theme || "clean_light");
  const [isSidebarOpen, setIsSidebarOpen] = useState(false);

  const themeOptions = [
    { id: "clean_light", label: "Clean Light", dotClass: "bg-blue-500" },
    { id: "modern_dark", label: "Modern Dark", dotClass: "bg-cyan-400" },
    { id: "vibrant_brand", label: "Vibrant Brand", dotClass: "bg-fuchsia-500" },
  ];

  const fileInputRef = useRef(null);

  // --------------------------------------------------
  // DEMO RESULT
  // --------------------------------------------------
  const demoElements = [
    { name: "BrandHeader", conf: "98%", color: "bg-emerald-500", brand_name: "Acme Cloud" },
    { name: "Heading", conf: "96%", color: "bg-purple-500", text: "Sign In to Workspace", subtitle: "Access your team projects and live deployments" },
    { name: "TextBox", conf: "95%", color: "bg-cyan-500", label_above: "Work Email", placeholder: "alex@company.com", type: "email" },
    { name: "TextBox", conf: "94%", color: "bg-cyan-500", label_above: "Password", placeholder: "••••••••", type: "password" },
    { name: "Button", conf: "97%", color: "bg-rose-500", text: "Sign In to Workspace", variant: "primary" },
  ];
  const demoGenerated = generateJsxAndTailwind(demoElements, "Interactive Demo UI", selectedTheme);
  const demoResult = {
    project_name: "Interactive Demo UI",
    theme: selectedTheme,
    elements_count: demoElements.length,
    detected_elements: demoElements,
    generated_code: demoGenerated,
  };

  // --------------------------------------------------
  // INITIAL PROJECT HANDLER
  // --------------------------------------------------
  useEffect(() => {
    if (initialProject) {
      setResultData(initialProject);
      setPreviewImage(initialProject.thumbnail || initialProject.preview || null);
      setWorkflowState("result");
    }
  }, [initialProject]);

  // --------------------------------------------------
  // DEMO MODE HANDLER
  // --------------------------------------------------
  useEffect(() => {
    if (!isDemoMode || initialProject) return;

    setWorkflowState("processing");
    const timer = setTimeout(() => {
      setResultData(demoResult);
      setWorkflowState("result");
    }, 3000);

    return () => clearTimeout(timer);
  }, [isDemoMode, initialProject]);

  // --------------------------------------------------
  // CLEANUP PREVIEW URL
  // --------------------------------------------------
  useEffect(() => {
    return () => {
      if (previewImage && previewImage.startsWith("blob:")) {
        URL.revokeObjectURL(previewImage);
      }
    };
  }, [previewImage]);

  // --------------------------------------------------
  // FILE VALIDATION
  // --------------------------------------------------
  const validateFile = (file) => {
    if (!file) {
      return "Please select an image.";
    }

    if (!file.type.startsWith("image/")) {
      return "Only image files (PNG, JPG, JPEG, WEBP) are supported.";
    }

    const maxSize = 10 * 1024 * 1024; // 10MB
    if (file.size > maxSize) {
      return "File size must be less than 10MB.";
    }

    return null;
  };

  // --------------------------------------------------
  // HANDLE FILE UPLOAD & PREDICTION
  // --------------------------------------------------
  const handleFile = async (file) => {
    const validationError = validateFile(file);

    if (validationError) {
      setErrorMessage(validationError);
      setWorkflowState("error");
      return;
    }

    setErrorMessage("");
    setLastUploadedFile(file);

    // Revoke previous preview URL if created
    if (previewImage && previewImage.startsWith("blob:")) {
      URL.revokeObjectURL(previewImage);
    }

    // Create local image preview
    const objectUrl = URL.createObjectURL(file);
    setPreviewImage(objectUrl);

    // Transition to processing animation screen
    setWorkflowState("processing");
    setProcessingStep("Normalizing sketch & validating safety guardrails...");
    setProcessingProgress(15);
    setActiveJob(null);

    try {
      let data;
      try {
        // Step 1: Dispatch asynchronous inference job
        const jobInfo = await predictSketchAsync(file, selectedTheme);
        setActiveJob(jobInfo);

        // Step 2: Poll /jobs/{job_id} every 800ms
        data = await pollJobUntilComplete(
          jobInfo.job_id,
          (job) => {
            setActiveJob(job);
            if (job.step) setProcessingStep(job.step);
            if (typeof job.progress === "number") setProcessingProgress(job.progress);
          },
          800
        );
      } catch (asyncErr) {
        console.warn("Async job execution notice, falling back to direct predict:", asyncErr.message);
        data = await predictSketch(file, selectedTheme);
      }

      if (data && typeof data === "object" && data.status === "success") {
        // Generate persistent compressed thumbnail dataURL
        const persistentThumbnail = await fileToDataUrl(file);
        setPreviewImage(persistentThumbnail);

        const defaultProjectName = (
          data.project_name ||
          `Wireframe - ${new Date().toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })}`
        ).trim();

        // Real unified project object
        const newProject = {
          id: `proj_${Date.now()}_${Math.random().toString(36).substring(2, 9)}`,
          name: defaultProjectName,
          theme: data.theme || selectedTheme,
          createdAt: new Date().toISOString(),
          updatedAt: new Date().toISOString(),
          thumbnail: persistentThumbnail,
          elements_count: typeof data.elements_count === 'number'
            ? data.elements_count
            : (data.detected_elements?.length || 0),
          detected_elements: data.detected_elements || [],
          engine_used: data.engine_used,
          fallback_reason: data.fallback_reason || null,
          generated_code: {
            framework: data.generated_code?.framework || "React + Tailwind",
            jsx: data.generated_code?.production_jsx || data.generated_code?.jsx || "",
            tailwind: data.generated_code?.tailwind || "",
            json: data.generated_code?.json || "",
            ...(data.generated_code?.production_jsx ? { production_jsx: data.generated_code.production_jsx } : {})
          }
        };

        // Persist initial cloud project once when authenticated so subsequent edits use PUT
        if (isAuthenticated && token) {
          try {
            const createdCloud = await createProject(newProject, token);
            if (createdCloud?.id) {
              newProject.cloudId = createdCloud.id;
              newProject.isCloud = true;
            }
          } catch (cloudErr) {
            console.warn("[StudioWorkspace] Initial cloud project creation notice:", cloudErr.message);
          }
        }

        // Auto-save to unified localStorage storage
        const savedProject = saveProject(newProject);

        setResultData(savedProject);
        setWorkflowState("result");
      } else {
        throw new Error("Invalid response format received from server.");
      }
    } catch (error) {
      console.error("Backend prediction failed:", error);
      setErrorMessage(
        error.message || "Failed to process sketch with backend AI engine."
      );
      setWorkflowState("error");
    }
  };

  // --------------------------------------------------
  // DRAG & DROP EVENTS
  // --------------------------------------------------
  const handleDrag = (event) => {
    event.preventDefault();
    event.stopPropagation();

    if (event.type === "dragenter" || event.type === "dragover") {
      setDragActive(true);
    } else if (event.type === "dragleave") {
      setDragActive(false);
    }
  };

  const handleDrop = (event) => {
    event.preventDefault();
    event.stopPropagation();
    setDragActive(false);

    const file = event.dataTransfer?.files?.[0];
    if (file) {
      handleFile(file);
    }
  };

  // --------------------------------------------------
  // RESET WORKSPACE
  // --------------------------------------------------
  const handleReset = () => {
    if (previewImage && previewImage.startsWith("blob:")) {
      URL.revokeObjectURL(previewImage);
    }

    setResultData(null);
    setPreviewImage(null);
    setErrorMessage("");
    setLastUploadedFile(null);
    setDragActive(false);
    setWorkflowState("upload");

    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };

  // --------------------------------------------------
  // CONDITIONAL VIEWS
  // --------------------------------------------------
  if (workflowState === "processing") {
    return (
      <ProcessingScreen
        onComplete={() => setWorkflowState("result")}
        activeStep={processingStep}
        progress={processingProgress}
        jobData={activeJob}
      />
    );
  }

  if (workflowState === "result") {
    return (
      <StudioResultView
        data={resultData || demoResult}
        sketchImage={previewImage || resultData?.thumbnail || resultData?.preview}
        onReset={handleReset}
        onNavigate={onNavigate}
        onProjectUpdated={(updated) => setResultData(updated)}
      />
    );
  }

  if (workflowState === "error") {
    return (
      <div className="flex h-screen bg-[#070709] text-white items-center justify-center p-6 selection:bg-pink-500 selection:text-white">
        <div className="w-full max-w-lg p-8 rounded-3xl border border-rose-500/30 bg-[#090b10]/95 backdrop-blur-2xl shadow-2xl text-center space-y-6">
          <div className="mx-auto w-16 h-16 rounded-2xl bg-rose-500/10 border border-rose-500/20 flex items-center justify-center text-rose-400 shadow-[0_0_25px_rgba(244,63,94,0.25)]">
            <AlertCircle className="w-8 h-8" />
          </div>

          <div className="space-y-2">
            <h2 className="text-lg font-bold text-white tracking-tight">
              Unable to Process Sketch
            </h2>
            <p className="text-xs text-zinc-400 leading-relaxed">
              {errorMessage || "An unexpected error occurred while processing your wireframe. Please inspect the details below."}
            </p>
          </div>

          {errorMessage && (
            <div className="p-3.5 rounded-xl bg-black/60 border border-rose-500/20 text-left overflow-x-auto">
              <span className="text-[10px] font-mono uppercase tracking-wider text-rose-400 font-semibold block mb-1">
                Diagnostic Trace
              </span>
              <p className="text-xs font-mono text-zinc-300">
                {errorMessage}
              </p>
            </div>
          )}

          <div className="flex items-center justify-center gap-3 pt-2">
            {lastUploadedFile && (
              <button
                type="button"
                onClick={() => handleFile(lastUploadedFile)}
                className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 text-xs font-semibold uppercase tracking-wider text-white shadow-[0_0_20px_rgba(6,182,212,0.35)] transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
              >
                <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" />
                <span>Retry Conversion</span>
              </button>
            )}

            <button
              type="button"
              onClick={handleReset}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-xs font-medium text-zinc-300 hover:text-white transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
            >
              <ArrowLeft className="w-3.5 h-3.5" aria-hidden="true" />
              <span>Back to Upload</span>
            </button>
          </div>
        </div>
      </div>
    );
  }

  // --------------------------------------------------
  // DEFAULT UPLOAD VIEW
  // --------------------------------------------------
  return (
    <div className="flex flex-col lg:flex-row min-h-screen lg:h-screen bg-[#070709] text-white overflow-x-hidden lg:overflow-hidden">
      {/* Live Camera Scanner Modal */}
      <CameraCaptureModal
        isOpen={isCameraModalOpen}
        onClose={() => setIsCameraModalOpen(false)}
        onCapture={(capturedFile) => {
          setIsCameraModalOpen(false);
          handleFile(capturedFile);
        }}
      />

      {/* Mobile/Tablet Sidebar Backdrop */}
      {isSidebarOpen && (
        <div
          className="fixed inset-0 bg-black/70 backdrop-blur-sm z-30 lg:hidden"
          onClick={() => setIsSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* SIDEBAR */}
      <aside
        aria-label="Studio sidebar"
        className={`fixed inset-y-0 left-0 z-40 lg:static lg:z-20 w-72 lg:w-64 border-r border-white/10 bg-[#090b10]/95 lg:bg-[#090b10]/90 backdrop-blur-2xl flex flex-col justify-between p-5 shrink-0 transition-transform duration-200 ease-out overflow-y-auto ${
          isSidebarOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
        }`}
      >
        <div className="space-y-6">
          {/* Logo */}
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-lg bg-gradient-to-tr from-cyan-400 to-pink-500 flex items-center justify-center shadow-[0_0_15px_#22d3ee]">
                <Sparkles className="w-4 h-4 text-black font-bold" aria-hidden="true" />
              </div>
              <span className="font-semibold tracking-wider text-base text-white">
                Sketch2UI
              </span>
            </div>

            <div className="flex items-center gap-1.5">
              {onBack && (
                <button
                  type="button"
                  onClick={() => {
                    setIsSidebarOpen(false);
                    onBack();
                  }}
                  title="Back to Landing"
                  aria-label="Back to landing page"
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

          {/* New Project Button */}
          <button
            type="button"
            onClick={() => {
              setIsSidebarOpen(false);
              handleReset();
            }}
            className="w-full min-h-[40px] flex items-center justify-center gap-2 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 text-xs font-semibold uppercase tracking-wider text-white shadow-[0_0_20px_rgba(6,182,212,0.35)] transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
          >
            <Plus className="w-4 h-4" aria-hidden="true" />
            <span>New Project</span>
          </button>

          {/* Workspace Links */}
          <div className="space-y-1">
            <p className="text-[10px] uppercase font-mono tracking-widest text-zinc-500 px-3">
              Workspace
            </p>
            <nav aria-label="Workspace navigation" className="space-y-0.5 pt-1">
              <button
                type="button"
                aria-current="page"
                onClick={() => setIsSidebarOpen(false)}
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

          {/* Resources */}
          <div className="space-y-1">
            <p className="text-[10px] uppercase font-mono tracking-widest text-zinc-500 px-3">
              Resources
            </p>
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

              <a
                href="https://github.com/nainamaurya460-star/sketch2ui"
                target="_blank"
                rel="noreferrer"
                className="min-h-[38px] flex items-center gap-3 px-3 py-2 rounded-xl text-zinc-400 hover:text-white hover:bg-white/[0.04] text-xs font-medium transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
              >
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

        {/* Bottom Card */}
        <div className="p-4 rounded-2xl bg-white/[0.02] border border-white/5 space-y-2 mt-6">
          <div className="w-6 h-6 rounded-md bg-gradient-to-tr from-cyan-400 to-pink-500 flex items-center justify-center">
            <Sparkles className="w-3 h-3 text-black font-bold" aria-hidden="true" />
          </div>
          <p className="text-xs font-medium text-white leading-tight">
            Turn your ideas into real interfaces.
          </p>
          <p className="text-[10px] text-zinc-500 font-mono">
            Sketch → AI → Code
          </p>
        </div>
      </aside>

      {/* MAIN CONTENT AREA */}
      <div className="flex-1 min-w-0 flex flex-col overflow-y-auto overflow-x-hidden">
        {/* Header */}
        <header className="min-h-[64px] border-b border-white/10 bg-[#070709]/80 backdrop-blur-xl px-4 sm:px-6 lg:px-8 py-2.5 flex flex-wrap items-center justify-between gap-2 sticky top-0 z-10 shrink-0">
          <div className="flex items-center gap-2 min-w-0">
            <button
              type="button"
              onClick={() => setIsSidebarOpen(true)}
              aria-label="Open navigation menu"
              className="lg:hidden min-h-[38px] min-w-[38px] flex items-center justify-center rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-zinc-300 shrink-0 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
            >
              <Menu className="w-4 h-4" aria-hidden="true" />
            </button>
            <div className="flex items-center gap-2 px-2 sm:px-3 py-1.5 rounded-lg min-w-0">
              <span className="text-xs text-zinc-400 shrink-0" aria-hidden="true">✏️</span>
              <span className="text-sm font-medium text-zinc-200 truncate">
                Untitled Project
              </span>
              <ChevronDown className="w-3.5 h-3.5 text-zinc-500 shrink-0" aria-hidden="true" />
            </div>
          </div>

          <div className="flex items-center gap-2 overflow-x-auto flex-nowrap sm:flex-wrap max-w-full">
            <button
              type="button"
              aria-label="Save project"
              className="min-h-[38px] shrink-0 whitespace-nowrap flex items-center gap-1.5 px-3.5 sm:px-4 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-xs font-medium text-zinc-300 transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
            >
              <Save className="w-3.5 h-3.5" aria-hidden="true" />
              <span>Save</span>
            </button>

            <button
              type="button"
              aria-label="Export generated code"
              className="min-h-[38px] shrink-0 whitespace-nowrap flex items-center gap-1.5 px-3.5 sm:px-4 py-1.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 text-xs font-medium text-white shadow-[0_0_15px_rgba(6,182,212,0.3)] transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
            >
              <Download className="w-3.5 h-3.5" aria-hidden="true" />
              <span>Export</span>
              <ChevronDown className="w-3.5 h-3.5" aria-hidden="true" />
            </button>
          </div>
        </header>

        {/* Content Body */}
        <main className="p-4 sm:p-6 lg:p-8 max-w-5xl mx-auto w-full min-w-0 space-y-6">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div className="space-y-1 min-w-0">
              <div className="flex items-center gap-2.5">
                <span className="w-6 h-6 rounded-md bg-blue-600 text-white font-mono text-xs flex items-center justify-center font-bold shrink-0">
                  1
                </span>
                <h2 className="text-lg font-semibold text-white">
                  Upload Your Sketch
                </h2>
              </div>
              <p className="text-xs text-zinc-400 pl-8.5">
                Turn your wireframe into a beautiful, responsive UI.
              </p>
            </div>

            {/* 3-Pill Output Theme Selector */}
            <div
              role="group"
              aria-label="Output theme selector"
              className="flex items-center gap-1 p-1 rounded-xl bg-white/[0.03] border border-white/10 overflow-x-auto flex-nowrap sm:flex-wrap max-w-full self-start md:self-auto"
            >
              <span className="text-[10px] font-mono uppercase tracking-wider text-zinc-400 px-2 shrink-0">Theme</span>
              {themeOptions.map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  aria-label={`Select ${opt.label} theme`}
                  aria-pressed={selectedTheme === opt.id}
                  onClick={() => setSelectedTheme(opt.id)}
                  className={`min-h-[38px] shrink-0 whitespace-nowrap flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 ${
                    selectedTheme === opt.id
                      ? "bg-white/10 text-white border border-white/15 shadow-sm"
                      : "text-zinc-400 hover:text-zinc-200"
                  }`}
                >
                  <span className={`w-2 h-2 rounded-full ${opt.dotClass}`} aria-hidden="true" />
                  <span>{opt.label}</span>
                </button>
              ))}
            </div>
          </div>

          {/* Upload Dropzone */}
          <div
            onDragEnter={handleDrag}
            onDragLeave={handleDrag}
            onDragOver={handleDrag}
            onDrop={handleDrop}
            className={`relative rounded-3xl border-2 border-dashed transition-all duration-300 p-6 sm:p-10 lg:p-12 flex flex-col items-center justify-center min-h-[300px] sm:min-h-[380px] bg-white/[0.01] ${
              dragActive
                ? "border-cyan-400 bg-cyan-500/[0.04] shadow-[0_0_40px_rgba(34,211,238,0.15)]"
                : "border-white/10 hover:border-white/20"
            }`}
          >
            <div className="relative z-10 flex flex-col items-center text-center space-y-5 w-full">
              <div className="w-16 h-16 sm:w-20 sm:h-20 rounded-full bg-blue-500/10 border border-blue-500/20 flex items-center justify-center shadow-[0_0_30px_rgba(59,130,246,0.25)]">
                <CloudUpload className="w-8 h-8 sm:w-10 sm:h-10 text-blue-400" aria-hidden="true" />
              </div>

              <div className="space-y-1.5">
                <h3 className="text-lg sm:text-xl font-semibold tracking-tight text-white">
                  Drag & Drop your sketch here
                </h3>
                <p className="text-xs text-zinc-400 font-mono">
                  PNG, JPG, JPEG or WEBP • Max 10MB
                </p>
              </div>

              <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3 pt-2 w-full sm:w-auto max-w-xs sm:max-w-none">
                <input
                  ref={fileInputRef}
                  type="file"
                  aria-label="Upload sketch image"
                  accept="image/png,image/jpeg,image/jpg,image/webp"
                  className="hidden"
                  onChange={(event) => {
                    const file = event.target.files?.[0];
                    if (file) {
                      handleFile(file);
                    }
                    event.target.value = "";
                  }}
                />

                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  className="min-h-[42px] w-full sm:w-auto flex items-center justify-center gap-2 px-6 py-2.5 rounded-xl bg-gradient-to-r from-blue-600 to-cyan-500 hover:from-blue-500 text-xs font-semibold text-white shadow-[0_0_20px_rgba(37,99,235,0.4)] transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
                >
                  <FolderOpen className="w-4 h-4" aria-hidden="true" />
                  <span>Browse Files</span>
                </button>

                <button
                  type="button"
                  onClick={() => setIsCameraModalOpen(true)}
                  className="min-h-[42px] w-full sm:w-auto flex items-center justify-center gap-2 px-6 py-2.5 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] border border-white/10 text-xs font-medium text-zinc-300 transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
                >
                  <Camera className="w-4 h-4 text-zinc-400" aria-hidden="true" />
                  <span>Use Camera</span>
                </button>
              </div>

              <div role="group" aria-label="Quick output theme selector" className="flex items-center justify-center gap-1.5 flex-wrap pt-1 max-w-full">
                {themeOptions.map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    aria-label={`Select ${opt.label} theme`}
                    aria-pressed={selectedTheme === opt.id}
                    onClick={() => setSelectedTheme(opt.id)}
                    className={`min-h-[38px] shrink-0 whitespace-nowrap flex items-center gap-1.5 px-3 py-1 rounded-full text-[11px] font-medium border transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 ${
                      selectedTheme === opt.id
                        ? "bg-cyan-500/15 border-cyan-400/50 text-cyan-200"
                        : "bg-white/[0.02] border-white/10 text-zinc-400 hover:text-zinc-200"
                    }`}
                  >
                    <span className={`w-1.5 h-1.5 rounded-full ${opt.dotClass}`} aria-hidden="true" />
                    <span>{opt.label}</span>
                  </button>
                ))}
              </div>
            </div>
          </div>

          {/* Tips Section */}
          <div className="p-4 rounded-2xl bg-white/[0.02] border border-white/5 flex flex-col md:flex-row items-start md:items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-zinc-300 font-medium text-xs">
              <Lightbulb className="w-4 h-4 text-amber-400 shrink-0" aria-hidden="true" />
              <span>Tips for better detection</span>
            </div>

            <div className="flex flex-wrap items-center gap-4 sm:gap-5 text-[11px]">
              <span className="flex items-center gap-1.5 text-emerald-400/90">
                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" aria-hidden="true" />
                <span>Use clear dark lines</span>
              </span>

              <span className="flex items-center gap-1.5 text-zinc-400">
                <CheckCircle2 className="w-3.5 h-3.5 text-cyan-400 shrink-0" aria-hidden="true" />
                <span>Keep components separated</span>
              </span>
            </div>
          </div>
        </main>
      </div>
    </div>
  );
}