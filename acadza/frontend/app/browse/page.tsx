'use client'

import { useState, useEffect, useCallback } from 'react'
import Link from 'next/link'
import { useSearchParams } from 'next/navigation'

const API = 'http://localhost:8000'

const SUBJECT_ICONS: Record<string, string> = {
  science: '🔬',
  maths: '📐',
  social_science_history: '📜',
  social_science_civics: '⚖️',
  social_science_geography: '🌍',
  social_science_economics: '💰',
  english_honeydew: '📖',
  english_beehive: '📖',
  english_firstflight: '📖',
}

type Chapter = { id: string; chapter_num: number; title: string; status: string }
type Subject = { key: string; display_name: string; book_title: string; chapters: Chapter[] }
type ClassData = { class_num: number; label: string; subjects: Subject[] }

function StatusBadge({ status }: { status: string }) {
  const map: Record<string, string> = {
    ready: 'badge-ready',
    processing: 'badge-processing',
    not_started: 'badge-pending',
    failed: 'badge-failed',
  }
  const labelMap: Record<string, string> = {
    ready: '✓ Ready',
    processing: '⟳ Processing',
    not_started: 'Not Started',
    failed: '✕ Failed',
  }
  return <span className={map[status] || 'badge-pending'}>{labelMap[status] || status}</span>
}

export default function BrowsePage() {
  const searchParams = useSearchParams()
  const urlClass = Number(searchParams.get('class')) || 8

  const [catalog, setCatalog] = useState<ClassData[]>([])
  const [selectedClass, setSelectedClass] = useState<number>(urlClass)
  const [selectedSubject, setSelectedSubject] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [triggering, setTriggering] = useState<string | null>(null)

  // Sync selectedClass with URL parameter
  useEffect(() => {
    setSelectedClass(urlClass)
  }, [urlClass])

  useEffect(() => {
    console.log('Fetching catalog...')
    fetch(`${API}/api/catalog`)
      .then(r => r.json())
      .then(d => {
        console.log('Catalog loaded:', d.classes?.length, 'classes')
        setCatalog(d.classes || [])
        setLoading(false)
      })
      .catch(e => {
        console.error('Catalog fetch failed:', e)
        setLoading(false)
      })
  }, [])

  const classData = catalog.find(c => c.class_num === selectedClass)
  const subjectData = classData?.subjects.find(s => s.key === selectedSubject)

  // Debug logging
  useEffect(() => {
    console.log('BrowsePage render:', {
      selectedClass,
      selectedSubject,
      classData: classData ? `found (${classData.subjects.length} subjects)` : 'NOT FOUND',
      subjectData: subjectData ? `found (${subjectData.chapters.length} chapters)` : 'NOT FOUND',
      catalogLength: catalog.length,
      catalogSample: catalog[0]?.class_num
    })
  }, [selectedClass, selectedSubject, classData, subjectData, catalog.length])

  const handleTrigger = async (chapterId: string, classNum: number, subject: string, chapterNum: number) => {
    setTriggering(chapterId)
    try {
      const res = await fetch(`${API}/api/pipeline/trigger`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ class_num: classNum, subject, chapter_num: chapterNum }),
      })
      const data = await res.json()
      alert(`Pipeline triggered! Job ID: ${data.job_id}\nThis will take 5–15 minutes.`)
    } catch (e) {
      alert('Failed to trigger pipeline. Is the backend running?')
    }
    setTriggering(null)
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-96">
        <div className="text-saffron-400 text-lg animate-pulse">Loading catalog...</div>
      </div>
    )
  }

  return (
    <div className="max-w-7xl mx-auto px-4 py-10">
      <div className="mb-8">
        <h1 className="text-3xl font-black text-white mb-2">Browse NCERT Chapters</h1>
        <p className="text-slate-400">Select a class, subject, and chapter to start learning</p>
      </div>

      <div className="grid md:grid-cols-3 gap-6">
        {/* Column 1 — Class Selector */}
        <div className="glass rounded-2xl p-5">
          <h2 className="text-sm font-semibold text-slate-400 uppercase tracking-wider mb-4">Class</h2>
          <div className="space-y-2">
            {[8, 9, 10].map(num => (
              <button
                key={num}
                id={`select-class-${num}`}
                onClick={() => { setSelectedClass(num); setSelectedSubject(null) }}
                className={`w-full text-left px-4 py-3 rounded-xl font-semibold transition-all ${
                  selectedClass === num
                    ? 'bg-saffron-500/20 text-saffron-400 border border-saffron-500/30'
                    : 'text-slate-300 hover:bg-white/5'
                }`}
              >
                Class {num}
              </button>
            ))}
          </div>
        </div>

        {/* Column 2 — Subject List */}
        <div className="glass rounded-2xl p-5">
          <h2 className="text-sm font-semibold text-slate-400 uppercase tracking-wider mb-4">Subject</h2>
          <div className="space-y-2">
            {!classData ? (
              <div className="text-slate-500 text-sm text-center py-8">Loading subjects...</div>
            ) : classData.subjects.length === 0 ? (
              <div className="text-slate-500 text-sm text-center py-8">No subjects found</div>
            ) : (
              classData.subjects.map(sub => (
                <button
                  key={sub.key}
                  id={`select-subject-${sub.key}`}
                  onClick={() => {
                    console.log('Subject clicked:', sub.key, sub.display_name)
                    setSelectedSubject(sub.key)
                  }}
                  className={`w-full text-left px-4 py-3 rounded-xl transition-all flex items-center gap-3 ${
                    selectedSubject === sub.key
                      ? 'bg-saffron-500/20 text-saffron-400 border border-saffron-500/30'
                      : 'text-slate-300 hover:bg-white/5'
                  }`}
                >
                  <span className="text-lg">{SUBJECT_ICONS[sub.key] || '📚'}</span>
                  <div>
                    <div className="font-medium text-sm">{sub.display_name}</div>
                    <div className="text-xs text-slate-500">{sub.chapters.length} chapters</div>
                  </div>
                </button>
              ))
            )}
          </div>
        </div>

        {/* Column 3 — Chapter List */}
        <div className="glass rounded-2xl p-5">
          <h2 className="text-sm font-semibold text-slate-400 uppercase tracking-wider mb-4">
            {selectedSubject ? `Chapters — ${subjectData?.display_name}` : 'Select a Subject'}
          </h2>
          {!selectedSubject && (
            <div className="text-slate-500 text-sm text-center py-8">← Pick a subject first</div>
          )}
          {selectedSubject && !subjectData && (
            <div className="text-slate-500 text-sm text-center py-8">Subject not found in class data</div>
          )}
          <div className="space-y-2 max-h-[600px] overflow-y-auto pr-1">
            {subjectData?.chapters.map(ch => (
              <div
                key={ch.id}
                id={`chapter-card-${ch.id}`}
                className="glass rounded-xl p-4 hover:border-saffron-500/20 transition-all group"
              >
                <div className="flex items-start justify-between gap-2 mb-2">
                  <div>
                    <span className="text-xs text-slate-500">Ch {ch.chapter_num}</span>
                    <p className="text-sm text-slate-200 font-medium leading-snug">{ch.title}</p>
                  </div>
                  <StatusBadge status={ch.status} />
                </div>
                <div className="flex gap-2 mt-3">
                  {ch.status === 'ready' ? (
                    <Link
                      href={`/chapter/${ch.id}`}
                      id={`open-chapter-${ch.id}`}
                      className="flex-1 text-center text-xs bg-saffron-500/20 text-saffron-400 border border-saffron-500/30 py-1.5 rounded-lg hover:bg-saffron-500/30 transition-colors font-medium"
                    >
                      Open Chapter →
                    </Link>
                  ) : (
                    <button
                      id={`process-chapter-${ch.id}`}
                      onClick={() => handleTrigger(ch.id, selectedClass, selectedSubject!, ch.chapter_num)}
                      disabled={triggering === ch.id || ch.status === 'processing'}
                      className="flex-1 text-xs bg-blue-500/20 text-blue-400 border border-blue-500/30 py-1.5 rounded-lg hover:bg-blue-500/30 transition-colors font-medium disabled:opacity-50"
                    >
                      {triggering === ch.id ? 'Triggering...' : ch.status === 'processing' ? 'Processing...' : 'Process Chapter'}
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
