import { useMemo, useState } from 'react'
import {
  BookOpen,
  Database,
  FilePlus2,
  FileText,
  Loader2,
  Search,
  Send,
  Sparkles,
  Trash2,
  UploadCloud,
} from 'lucide-react'
import { addTextKnowledge, deleteDocument, queryRag, uploadDocument } from '../api'
import type { DocumentMetadata, RagQueryResponse } from '../types'

interface Props {
  documents: DocumentMetadata[]
  activeStandard: string
  robotConnected: boolean
  onDocumentsChanged: () => void
  onNotify: (msg: string, isError?: boolean) => void
}

const STANDARDS = ['All', ...Array.from({ length: 12 }, (_, i) => String(i + 1))]
const SUBJECTS = [
  'General',
  'Science',
  'Mathematics',
  'Social Studies',
  'English',
  'Hindi',
  'Marathi',
  'Physics',
  'Chemistry',
  'Biology',
  'Computer Science',
]

export function RagManagerPanel({
  documents,
  activeStandard,
  robotConnected,
  onDocumentsChanged,
  onNotify,
}: Props) {
  const [ingestMode, setIngestMode] = useState<'file' | 'text'>('file')
  const [file, setFile] = useState<File | null>(null)
  const [dragging, setDragging] = useState(false)
  const [noteTitle, setNoteTitle] = useState('')
  const [noteContent, setNoteContent] = useState('')
  const [standard, setStandard] = useState('All')
  const [subject, setSubject] = useState('General')
  const [language, setLanguage] = useState('multi')
  const [uploading, setUploading] = useState(false)

  const [docSearch, setDocSearch] = useState('')
  const [docStdFilter, setDocStdFilter] = useState('All')

  const [testQuestion, setTestQuestion] = useState('')
  const [speakOnRobot, setSpeakOnRobot] = useState(false)
  const [asking, setAsking] = useState(false)
  const [testResult, setTestResult] = useState<RagQueryResponse | null>(null)

  const filteredDocs = useMemo(() => {
    const q = docSearch.trim().toLowerCase()
    return documents.filter((d) => {
      if (docStdFilter !== 'All' && d.standard !== docStdFilter) return false
      if (!q) return true
      return (
        d.filename.toLowerCase().includes(q) ||
        d.subject.toLowerCase().includes(q)
      )
    })
  }, [documents, docSearch, docStdFilter])

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault()
    if (ingestMode === 'file' && !file) return
    if (ingestMode === 'text' && !noteContent.trim()) return

    setUploading(true)
    try {
      const doc =
        ingestMode === 'file' && file
          ? await uploadDocument({ file, standard, subject, language })
          : await addTextKnowledge({
              title: noteTitle.trim() || 'School Note',
              content: noteContent.trim(),
              standard,
              subject,
              language,
            })
      onNotify(`Indexed "${doc.filename}" (${doc.chunk_count} chunks)`)
      setFile(null)
      setNoteTitle('')
      setNoteContent('')
      onDocumentsChanged()
    } catch (err) {
      onNotify((err as Error).message, true)
    } finally {
      setUploading(false)
    }
  }

  const handleDelete = async (doc: DocumentMetadata) => {
    try {
      await deleteDocument(doc.id)
      onNotify(`Deleted "${doc.filename}"`)
      onDocumentsChanged()
    } catch (err) {
      onNotify((err as Error).message, true)
    }
  }

  const handleAskTest = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!testQuestion.trim()) return
    setAsking(true)
    try {
      const res = await queryRag({
        question: testQuestion.trim(),
        standard: activeStandard,
        speak_on_robot: speakOnRobot && robotConnected,
      })
      setTestResult(res)
      onDocumentsChanged()
    } catch (err) {
      onNotify((err as Error).message, true)
    } finally {
      setAsking(false)
    }
  }

  return (
    <div className="space-y-4">
      {/* Curriculum Knowledge Ingestion Vault (File Upload + Direct Text) */}
      <form onSubmit={handleUpload} className="sharp-card rounded-2xl p-4 sm:p-5">
        <div className="mb-3.5 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-3 min-w-0">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-blue-600 text-white">
              {ingestMode === 'file' ? (
                <UploadCloud className="h-5 w-5" />
              ) : (
                <FilePlus2 className="h-5 w-5" />
              )}
            </div>
            <div className="min-w-0">
              <h2 className="font-display text-sm font-extrabold tracking-wide text-slate-950">
                CURRICULUM RAG VAULT
              </h2>
              <p className="truncate text-xs font-medium text-slate-600">
                {ingestMode === 'file'
                  ? 'Drop or select .pdf, .docx, .txt, .md for Std 1–12'
                  : 'Type or paste school info, notes, or Q&A directly'}
              </p>
            </div>
          </div>

          <div className="flex rounded-xl border-2 border-slate-200 bg-slate-50 p-0.5">
            <button
              type="button"
              onClick={() => setIngestMode('file')}
              className={`font-mono-tech rounded-lg px-2.5 py-1 text-[11px] font-bold uppercase transition ${
                ingestMode === 'file'
                  ? 'bg-blue-600 text-white'
                  : 'text-slate-600 hover:text-slate-950'
              }`}
            >
              Upload File
            </button>
            <button
              type="button"
              onClick={() => setIngestMode('text')}
              className={`font-mono-tech rounded-lg px-2.5 py-1 text-[11px] font-bold uppercase transition ${
                ingestMode === 'text'
                  ? 'bg-blue-600 text-white'
                  : 'text-slate-600 hover:text-slate-950'
              }`}
            >
              Add Text
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
          <div>
            <label className="font-mono-tech mb-1 block text-[10px] font-bold uppercase tracking-wider text-slate-700">
              Standard
            </label>
            <select
              value={standard}
              onChange={(e) => setStandard(e.target.value)}
              className="w-full rounded-xl border-2 border-slate-300 bg-white px-2.5 py-2 text-xs font-bold text-slate-900 focus:border-blue-600 focus:outline-none"
            >
              {STANDARDS.map((s) => (
                <option key={s} value={s}>
                  {s === 'All' ? 'All (1–12)' : `Std ${s}`}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="font-mono-tech mb-1 block text-[10px] font-bold uppercase tracking-wider text-slate-700">
              Subject
            </label>
            <select
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              className="w-full rounded-xl border-2 border-slate-300 bg-white px-2.5 py-2 text-xs font-bold text-slate-900 focus:border-blue-600 focus:outline-none"
            >
              {SUBJECTS.map((sub) => (
                <option key={sub} value={sub}>
                  {sub}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="font-mono-tech mb-1 block text-[10px] font-bold uppercase tracking-wider text-slate-700">
              Language
            </label>
            <select
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              className="w-full rounded-xl border-2 border-slate-300 bg-white px-2.5 py-2 text-xs font-bold text-slate-900 focus:border-blue-600 focus:outline-none"
            >
              <option value="multi">Mixed</option>
              <option value="en">English</option>
              <option value="hi">हिंदी</option>
              <option value="mr">मराठी</option>
            </select>
          </div>
        </div>

        {ingestMode === 'file' ? (
          <div
            onDragOver={(e) => {
              e.preventDefault()
              setDragging(true)
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault()
              setDragging(false)
              const dropped = e.dataTransfer.files?.[0]
              if (dropped) setFile(dropped)
            }}
            className={`mt-3 flex flex-col gap-2.5 rounded-xl border-2 border-dashed p-3 transition sm:flex-row sm:items-center ${
              dragging
                ? 'border-blue-600 bg-blue-50'
                : 'border-slate-300 bg-slate-50'
            }`}
          >
            <input
              type="file"
              accept=".pdf,.docx,.txt,.md,.csv"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="min-w-0 flex-1 text-xs font-medium text-slate-700 file:mr-2.5 file:rounded-lg file:border-0 file:bg-slate-950 file:px-3 file:py-1.5 file:text-xs file:font-bold file:text-white hover:file:bg-slate-800"
            />
            <button
              type="submit"
              disabled={!file || uploading}
              className="font-mono-tech inline-flex shrink-0 items-center justify-center gap-1.5 rounded-xl bg-blue-600 px-4 py-2 text-xs font-bold uppercase tracking-wider text-white transition hover:bg-blue-700 disabled:opacity-40"
            >
              {uploading ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" /> Indexing...
                </>
              ) : (
                <>
                  <Database className="h-3.5 w-3.5" /> Index
                </>
              )}
            </button>
          </div>
        ) : (
          <div className="mt-3 space-y-2.5 rounded-xl border-2 border-slate-200 bg-slate-50 p-3">
            <input
              type="text"
              value={noteTitle}
              onChange={(e) => setNoteTitle(e.target.value)}
              placeholder="Title (e.g., School Info, Std 5 Science Notes)"
              className="w-full rounded-xl border-2 border-slate-300 bg-white px-3 py-2 text-xs font-bold text-slate-900 placeholder:font-medium placeholder:text-slate-400 focus:border-blue-600 focus:outline-none"
            />
            <textarea
              rows={4}
              value={noteContent}
              onChange={(e) => setNoteContent(e.target.value)}
              placeholder="Type or paste text in English, हिंदी, or मराठी to add directly to the knowledge base..."
              className="w-full resize-y rounded-xl border-2 border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none"
            />
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono-tech text-[10px] font-semibold text-slate-500">
                {noteContent.trim().length} chars
              </span>
              <button
                type="submit"
                disabled={!noteContent.trim() || uploading}
                className="font-mono-tech inline-flex shrink-0 items-center justify-center gap-1.5 rounded-xl bg-blue-600 px-4 py-2 text-xs font-bold uppercase tracking-wider text-white transition hover:bg-blue-700 disabled:opacity-40"
              >
                {uploading ? (
                  <>
                    <Loader2 className="h-3.5 w-3.5 animate-spin" /> Indexing...
                  </>
                ) : (
                  <>
                    <Database className="h-3.5 w-3.5" /> Save to RAG
                  </>
                )}
              </button>
            </div>
          </div>
        )}
      </form>

      {/* Indexed Knowledge Base with Search & Filter */}
      <div className="sharp-card rounded-2xl p-4 sm:p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <BookOpen className="h-4 w-4 text-blue-600" />
            <h3 className="font-display text-xs font-extrabold uppercase tracking-wider text-slate-950">
              Indexed Docs ({filteredDocs.length}/{documents.length})
            </h3>
          </div>
          <select
            value={docStdFilter}
            onChange={(e) => setDocStdFilter(e.target.value)}
            className="rounded-lg border-2 border-slate-200 bg-slate-50 px-2 py-1 text-xs font-bold text-slate-800 focus:border-blue-600 focus:outline-none"
          >
            {STANDARDS.map((s) => (
              <option key={s} value={s}>
                {s === 'All' ? 'Filter: All Std' : `Filter: Std ${s}`}
              </option>
            ))}
          </select>
        </div>

        {documents.length > 0 && (
          <div className="relative mb-2.5">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-400" />
            <input
              type="text"
              value={docSearch}
              onChange={(e) => setDocSearch(e.target.value)}
              placeholder="Search documents or subjects..."
              className="w-full rounded-xl border-2 border-slate-200 bg-slate-50 py-1.5 pl-8 pr-3 text-xs font-medium text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:bg-white focus:outline-none"
            />
          </div>
        )}

        {filteredDocs.length === 0 ? (
          <div className="rounded-xl border-2 border-dashed border-slate-200 bg-slate-50 py-6 text-center text-xs font-medium text-slate-500">
            {documents.length === 0
              ? 'No school documents indexed yet. Drop a PDF, DOCX, or TXT file above.'
              : 'No documents match your filter.'}
          </div>
        ) : (
          <div className="divide-y divide-slate-200 max-h-52 overflow-y-auto pr-1">
            {filteredDocs.map((doc) => (
              <div
                key={doc.id}
                className="flex items-center justify-between gap-2 py-2"
              >
                <div className="flex items-start gap-2 min-w-0">
                  <FileText className="mt-0.5 h-4 w-4 shrink-0 text-blue-600" />
                  <div className="min-w-0">
                    <div className="truncate text-xs font-bold text-slate-900">
                      {doc.filename}
                    </div>
                    <div className="font-mono-tech mt-0.5 flex flex-wrap items-center gap-1 text-[10px] text-slate-600">
                      <span className="rounded bg-blue-600 px-1.5 py-0.5 font-bold text-white">
                        Std {doc.standard}
                      </span>
                      <span className="rounded bg-violet-600 px-1.5 py-0.5 font-bold text-white">
                        {doc.subject}
                      </span>
                      <span>• {doc.chunk_count}ch</span>
                      <span>• {(doc.file_size_bytes / 1024).toFixed(1)}KB</span>
                    </div>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => handleDelete(doc)}
                  className="rounded-lg p-1.5 text-slate-400 transition hover:bg-red-600 hover:text-white"
                  title="Delete document"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Neural AI Teacher Query Sandbox */}
      <form onSubmit={handleAskTest} className="sharp-card rounded-2xl p-4 sm:p-5">
        <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-violet-600" />
            <h3 className="font-display text-xs font-extrabold uppercase tracking-wider text-slate-950">
              AI Teacher Sandbox
            </h3>
          </div>
          <label className="font-mono-tech flex items-center gap-1.5 text-[11px] font-bold text-slate-700">
            <input
              type="checkbox"
              checked={speakOnRobot}
              disabled={!robotConnected}
              onChange={(e) => setSpeakOnRobot(e.target.checked)}
              className="rounded border-slate-400 text-blue-600"
            />
            Speak on Robot
          </label>
        </div>

        <div className="flex gap-2">
          <input
            type="text"
            value={testQuestion}
            onChange={(e) => setTestQuestion(e.target.value)}
            placeholder="Ask in EN, हिंदी, or मराठी..."
            className="min-w-0 flex-1 rounded-xl border-2 border-slate-300 bg-slate-50 px-3 py-2 text-sm font-medium text-slate-950 placeholder:text-slate-400 focus:border-blue-600 focus:bg-white focus:outline-none"
          />
          <button
            type="submit"
            disabled={asking || !testQuestion.trim()}
            className="font-mono-tech inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-slate-950 px-3.5 py-2 text-xs font-bold uppercase tracking-wider text-white transition hover:bg-blue-600 disabled:opacity-40"
          >
            {asking ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Send className="h-3.5 w-3.5" />
            )}
            Ask
          </button>
        </div>

        {testResult && (
          <div className="mt-3 rounded-xl border-2 border-blue-600 bg-blue-50/50 p-3.5 text-sm">
            <div className="font-mono-tech mb-1.5 flex flex-wrap items-center gap-1.5 text-[10px]">
              <span className="rounded bg-blue-600 px-1.5 py-0.5 font-bold text-white">
                {testResult.language.toUpperCase()}
              </span>
              <span className="rounded bg-slate-900 px-1.5 py-0.5 font-bold text-white">
                {testResult.intent}
              </span>
              {testResult.action !== 'none' && (
                <span className="rounded bg-violet-600 px-1.5 py-0.5 font-bold text-white">
                  {testResult.action}
                </span>
              )}
              <span className="font-bold text-slate-600">{testResult.latency_ms} ms</span>
            </div>
            <p className="text-xs font-medium leading-relaxed text-slate-900">
              {testResult.reply}
            </p>
            {testResult.sources.length > 0 && (
              <div className="font-mono-tech mt-1.5 text-[10px] font-bold text-emerald-700">
                Sources: {testResult.sources.join(', ')}
              </div>
            )}
          </div>
        )}
      </form>
    </div>
  )
}
