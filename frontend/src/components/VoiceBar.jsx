import React, { useEffect, useRef, useState } from "react";
import { Mic, MicOff, Send, Sparkles, Volume2, VolumeX } from "lucide-react";
import { getSpeechRecognition } from "../utils/speech";

const INDIC_LANGUAGES = [
  { code: "en-IN", label: "Auto / EN-IN" },
  { code: "hi-IN", label: "Hindi (हिन्दी)" },
  { code: "te-IN", label: "Telugu (తెలుగు)" },
  { code: "ta-IN", label: "Tamil (தமிழ்)" },
  { code: "kn-IN", label: "Kannada (ಕನ್ನಡ)" },
  { code: "ml-IN", label: "Malayalam (മലയാളം)" },
  { code: "mr-IN", label: "Marathi (मराठी)" },
  { code: "bn-IN", label: "Bengali (বাংলা)" },
  { code: "gu-IN", label: "Gujarati (ગુજરાતી)" },
  { code: "pa-IN", label: "Punjabi (ਪੰਜਾਬੀ)" },
];

export default function VoiceBar({
  onSubmitCommand,
  loading,
  ttsEnabled,
  onToggleTts,
  lastTrace,
  placeholder,
  quickCommands = [],
  autoFocus = true,
}) {
  const [text, setText] = useState("");
  const [listening, setListening] = useState(false);
  const [lang, setLang] = useState("en-IN");
  const [autoSubmitPause, setAutoSubmitPause] = useState(true);
  const [micError, setMicError] = useState("");

  const inputRef = useRef(null);
  const recognitionRef = useRef(null);
  const pauseTimerRef = useRef(null);

  const SpeechRecognitionCtor = getSpeechRecognition();

  useEffect(() => {
    if (autoFocus && inputRef.current) {
      inputRef.current.focus();
    }
  }, [autoFocus]);

  // Auto-submit on dictation pause for Wispr Flow desktop/mobile dictation
  useEffect(() => {
    if (!autoSubmitPause || listening || !text.trim() || loading) {
      return;
    }
    if (pauseTimerRef.current) {
      clearTimeout(pauseTimerRef.current);
    }
    pauseTimerRef.current = setTimeout(() => {
      const cmd = text.trim();
      if (cmd) {
        setText("");
        onSubmitCommand(cmd, lang);
      }
    }, 1600);

    return () => {
      if (pauseTimerRef.current) clearTimeout(pauseTimerRef.current);
    };
  }, [text, autoSubmitPause, listening, loading, onSubmitCommand, lang]);

  const handleManualSubmit = (e) => {
    e.preventDefault();
    if (pauseTimerRef.current) clearTimeout(pauseTimerRef.current);
    const cmd = text.trim();
    if (!cmd || loading) return;
    setText("");
    onSubmitCommand(cmd, lang);
  };

  const toggleMic = () => {
    setMicError("");
    if (listening && recognitionRef.current) {
      recognitionRef.current.stop();
      setListening(false);
      return;
    }
    if (!SpeechRecognitionCtor) {
      setMicError("Web Speech API not supported in this browser. Type or use Wispr Flow.");
      return;
    }

    const recognition = new SpeechRecognitionCtor();
    recognition.lang = lang;
    recognition.interimResults = true;
    recognition.continuous = false;

    let finalTranscript = "";

    recognition.onstart = () => {
      setListening(true);
    };

    recognition.onresult = (event) => {
      let interim = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const res = event.results[i];
        if (res.isFinal) {
          finalTranscript += res[0].transcript + " ";
        } else {
          interim += res[0].transcript;
        }
      }
      setText((finalTranscript + interim).trim());
    };

    recognition.onerror = (event) => {
      setListening(false);
      if (event.error !== "no-speech" && event.error !== "aborted") {
        setMicError(`Mic error: ${event.error}`);
      }
    };

    recognition.onend = () => {
      setListening(false);
      const cmd = finalTranscript.trim();
      if (cmd) {
        setText("");
        onSubmitCommand(cmd, lang);
      }
    };

    recognitionRef.current = recognition;
    recognition.start();
  };

  return (
    <div className="bg-white border-2 border-emerald-600/30 rounded-2xl shadow-sm p-3 sm:p-4 space-y-3">
      <form onSubmit={handleManualSubmit} className="flex flex-col sm:flex-row gap-2.5">
        <div className="relative flex-1">
          <input
            ref={inputRef}
            type="text"
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={
              placeholder ||
              "Speak via Mic or Wispr Flow (e.g. '1 kilo aalu, aadha kilo aata, 2 packet doodh')..."
            }
            className="w-full pl-4 pr-40 py-3.5 text-base sm:text-lg font-medium bg-slate-50 border border-slate-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-emerald-600 focus:border-emerald-600 text-slate-900 placeholder:text-slate-400"
          />
          <div className="absolute right-2 top-1/2 -translate-y-1/2 flex items-center gap-1">
            <select
              value={lang}
              onChange={(e) => setLang(e.target.value)}
              className="px-2 py-1 text-xs font-bold rounded-md bg-slate-200 text-slate-700 hover:bg-slate-300 focus:outline-none"
              title="Select spoken Indic language"
            >
              {INDIC_LANGUAGES.map((l) => (
                <option key={l.code} value={l.code}>
                  {l.label}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={onToggleTts}
              className={`p-1.5 rounded-md ${
                ttsEnabled ? "bg-emerald-100 text-emerald-700" : "bg-slate-200 text-slate-500"
              }`}
              title={ttsEnabled ? "Voice reply ON" : "Voice reply OFF"}
            >
              {ttsEnabled ? <Volume2 className="w-4 h-4" /> : <VolumeX className="w-4 h-4" />}
            </button>
          </div>
        </div>

        <div className="flex gap-2">
          <button
            type="button"
            onClick={toggleMic}
            className={`flex-1 sm:flex-none flex items-center justify-center gap-2 px-5 py-3.5 rounded-xl font-bold text-white transition-all shadow-sm ${
              listening
                ? "bg-red-600 hover:bg-red-700 animate-pulse ring-4 ring-red-200"
                : "bg-emerald-600 hover:bg-emerald-700"
            }`}
          >
            {listening ? <MicOff className="w-5 h-5" /> : <Mic className="w-5 h-5" />}
            <span>{listening ? "Listening..." : "Speak"}</span>
          </button>

          <button
            type="submit"
            disabled={loading || !text.trim()}
            className="flex items-center justify-center gap-1.5 px-4 py-3.5 rounded-xl font-bold bg-slate-900 text-white hover:bg-slate-800 disabled:opacity-40 transition-colors"
            title="Send command"
          >
            <Send className="w-4 h-4" />
            <span className="hidden sm:inline">{loading ? "..." : "Go"}</span>
          </button>
        </div>
      </form>

      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
        <label className="inline-flex items-center gap-1.5 cursor-pointer select-none">
          <input
            type="checkbox"
            checked={autoSubmitPause}
            onChange={(e) => setAutoSubmitPause(e.target.checked)}
            className="rounded text-emerald-600 focus:ring-emerald-600"
          />
          <span>Wispr Flow auto-submit on pause (1.6s)</span>
        </label>

        {micError && <span className="text-red-600 font-medium">{micError}</span>}
      </div>

      {quickCommands.length > 0 && (
        <div className="flex flex-wrap gap-1.5 pt-1">
          <span className="text-xs font-semibold text-slate-500 flex items-center gap-1 mr-1">
            <Sparkles className="w-3.5 h-3.5 text-amber-500" /> Try:
          </span>
          {quickCommands.map((cmd) => (
            <button
              key={cmd}
              type="button"
              onClick={() => onSubmitCommand(cmd, lang)}
              disabled={loading}
              className="text-xs px-2.5 py-1 rounded-full bg-slate-100 hover:bg-emerald-50 hover:text-emerald-800 border border-slate-200 text-slate-700 font-medium transition-colors"
            >
              “{cmd}”
            </button>
          ))}
        </div>
      )}

      {lastTrace && (
        <div className="bg-slate-900 text-slate-100 rounded-xl px-3 py-2 text-xs flex flex-wrap items-center gap-x-3 gap-y-1">
          <span>
            <strong className="text-slate-400">Heard:</strong> {lastTrace.original_text}
          </span>
          <span className="text-slate-500">→</span>
          <span>
            <strong className="text-emerald-400">Translated (EN):</strong> {lastTrace.translated_text}
          </span>
          <span className="text-slate-500">→</span>
          <span className="px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300 font-mono font-semibold">
            {lastTrace.intent}
          </span>
          <span className="ml-auto text-slate-400">
            {lastTrace.parser_used === "ollama" ? "Ollama LLM" : "Local Fallback"}
          </span>
        </div>
      )}
    </div>
  );
}
