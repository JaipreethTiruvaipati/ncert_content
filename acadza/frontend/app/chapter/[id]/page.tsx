'use client'

import { useEffect, useState, useCallback } from 'react'
import Link from 'next/link'

const API = 'http://localhost:8000'

type Subconcept = { id: string; title: string; order_index: number; page_start: number; page_end: number; key_terms: string[] }
type Concept = { id: string; title: string; order_index: number; subconcepts: Subconcept[] }
type ChapterData = {
  id: string; class_num: number; subject: string; chapter_num: number;
  chapter_title: string; page_count: number; pipeline_status: Record<string, string>;
  concept_tree: Concept[]; image_count: number;
}

function PipelineStatus({ status }: { status: Record<string, string> }) {
  const stages = ['scrape', 'index', 'structure', 'theory', 'questions', 'answers']
  return (
    <div className="glass rounded-2xl p-5 mb-6">
      <h3 className="text-sm font-semibold text-slate-400 uppercase tracking-wider mb-4">Pipeline Progress</h3>
      <div className="flex gap-2 flex-wrap">
        {stages.map(s => (
          <div key={s} className={`flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-full border ${
            status[s] === 'done' ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20' :
            status[s] === 'running' ? 'bg-blue-500/10 text-blue-400 border-blue-500/20 animate-pulse' :
            status[s] === 'failed' ? 'bg-red-500/10 text-red-400 border-red-500/20' :
            'bg-slate-500/10 text-slate-500 border-slate-500/20'
          }`}>
            {status[s] === 'done' ? '✓' : status[s] === 'running' ? '⟳' : status[s] === 'failed' ? '✕' : '○'}
            {s}
          </div>
        ))}
      </div>
    </div>
  )
}

export default function ChapterPage({ params }: { params: { id: string } }) {
  const [chapter, setChapter] = useState<ChapterData | null>(null)
  const [expanded, setExpanded] = useState<Set<string>>(new Set())
  const [loading, setLoading] = useState(true)

  const fetchChapter = useCallback(() => {
    fetch(`${API}/api/chapters/${params.id}`)
      .then(r => r.json())
      .then(d => { setChapter(d); setLoading(false) })
      .catch(() => setLoading(false))
  }, [params.id])

  useEffect(() => {
    fetchChapter()
    // Poll every 8s if pipeline is still running
    const interval = setInterval(fetchChapter, 8000)
    return () => clearInterval(interval)
  }, [fetchChapter])

  if (loading) return <div className="flex items-center justify-center min-h-96"><div className="text-saffron-400 animate-pulse text-lg">Loading chapter...</div></div>
  if (!chapter) return <div className="text-center py-20 text-red-400">Chapter not found.</div>

  const toggle = (id: string) => {
    const next = new Set(expanded)
    next.has(id) ? next.delete(id) : next.add(id)
    setExpanded(next)
  }

  return (
    <div className="max-w-5xl mx-auto px-4 py-10 animate-fade-in">
      {/* Breadcrumb */}
      <div className="flex items-center gap-2 text-sm text-slate-500 mb-6">
        <Link href="/browse" className="hover:text-saffron-400 transition-colors">Browse</Link>
        <span>›</span>
        <span>Class {chapter.class_num}</span>
        <span>›</span>
        <span className="text-slate-300">{chapter.subject.replace(/_/g, ' ')}</span>
        <span>›</span>
        <span className="text-saffron-400">Ch {chapter.chapter_num}</span>
      </div>

      {/* Chapter header */}
      <div className="glass rounded-3xl p-8 mb-6">
        <div className="flex items-start justify-between gap-4 flex-wrap">
          <div>
            <div className="text-saffron-400 text-sm font-medium mb-2">Chapter {chapter.chapter_num}</div>
            <h1 className="text-3xl font-black text-white mb-4">{chapter.chapter_title}</h1>
            <div className="flex gap-4 text-sm text-slate-400">
              <span>📄 {chapter.page_count} pages</span>
              <span>🖼️ {chapter.image_count} images</span>
              <span>🌿 {chapter.concept_tree.length} concepts</span>
            </div>
          </div>
          <Link
            href={`/chapter/${params.id}/quiz`}
            id="start-quiz-btn"
            className="bg-gradient-to-r from-saffron-500 to-orange-500 text-white px-6 py-3 rounded-xl font-bold hover:shadow-xl hover:shadow-saffron-500/20 transition-all hover:-translate-y-0.5 whitespace-nowrap"
          >
            🎯 Start Quiz
          </Link>
        </div>
      </div>

      {/* Pipeline status */}
      <PipelineStatus status={chapter.pipeline_status} />

      {/* Concept Tree */}
      <div className="glass rounded-3xl p-6">
        <h2 className="text-lg font-bold text-white mb-5">Concept Tree</h2>
        {chapter.concept_tree.length === 0 ? (
          <p className="text-slate-500 text-sm">Concept tree not yet generated. Trigger the pipeline first.</p>
        ) : (
          <div className="space-y-3">
            {chapter.concept_tree.map(concept => (
              <div key={concept.id} className="border border-white/5 rounded-2xl overflow-hidden">
                <button
                  id={`toggle-concept-${concept.id}`}
                  onClick={() => toggle(concept.id)}
                  className="w-full flex items-center justify-between px-5 py-4 bg-white/3 hover:bg-white/5 transition-colors text-left"
                >
                  <span className="font-semibold text-white">{concept.title}</span>
                  <span className={`text-slate-400 transition-transform ${expanded.has(concept.id) ? 'rotate-180' : ''}`}>▾</span>
                </button>
                {expanded.has(concept.id) && (
                  <div className="divide-y divide-white/5">
                    {concept.subconcepts.map(sc => (
                      <div key={sc.id} className="px-5 py-3 flex items-center justify-between group hover:bg-white/3 transition-colors">
                        <div>
                          <p className="text-slate-200 text-sm font-medium">{sc.title}</p>
                          <p className="text-xs text-slate-500">Pages {sc.page_start}–{sc.page_end}</p>
                        </div>
                        <Link
                          href={`/subconcept/${sc.id}`}
                          id={`open-subconcept-${sc.id}`}
                          className="text-xs text-saffron-400 opacity-0 group-hover:opacity-100 transition-opacity font-medium"
                        >
                          Study →
                        </Link>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
