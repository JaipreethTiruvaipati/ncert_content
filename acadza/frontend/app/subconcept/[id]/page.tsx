'use client'

import { useEffect, useState } from 'react'
import Link from 'next/link'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

const API = 'http://localhost:8000'

type Image = { id: string; url: string; caption: string; width: number; height: number }
type TheoryData = {
  subconcept_id: string; title: string; chapter_id: string;
  page_range: { start: number; end: number };
  key_terms: string[]; markdown_content: string;
  key_formulas: string[]; embedded_images: Image[];
  word_count: number;
}

// Custom renderer that replaces {{IMAGE: id}} with actual <img> tags
function TheoryContent({ content, images }: { content: string; images: Image[] }) {
  const imageMap = Object.fromEntries(images.map(img => [img.id, img]))

  // Split on image placeholders
  const parts = content.split(/\{\{IMAGE:\s*([^}]+)\}\}/)

  return (
    <div className="ncert-prose">
      {parts.map((part, i) => {
        if (i % 2 === 0) {
          return (
            <ReactMarkdown key={i} remarkPlugins={[remarkGfm]}>
              {part}
            </ReactMarkdown>
          )
        }
        // Odd indices are image IDs
        const imgId = part.trim()
        const img = imageMap[imgId]
        if (!img) return null
        return (
          <figure key={i} className="my-6 text-center">
            <img
              src={`${API}${img.url}`}
              alt={img.caption || imgId}
              className="mx-auto max-w-full rounded-xl border border-white/10 shadow-xl"
              style={{ maxHeight: '400px', objectFit: 'contain' }}
            />
            {img.caption && (
              <figcaption className="text-xs text-slate-500 mt-2 italic">{img.caption}</figcaption>
            )}
          </figure>
        )
      })}
    </div>
  )
}

export default function SubconceptPage({ params }: { params: { id: string } }) {
  const [theory, setTheory] = useState<TheoryData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    fetch(`${API}/api/subconcepts/${params.id}/theory`)
      .then(r => r.ok ? r.json() : r.json().then(e => { throw new Error(e.detail || 'Not found') }))
      .then(d => { setTheory(d); setLoading(false) })
      .catch(e => { setError(e.message); setLoading(false) })
  }, [params.id])

  if (loading) return <div className="flex items-center justify-center min-h-96"><div className="text-saffron-400 animate-pulse text-lg">Loading theory...</div></div>

  if (error) return (
    <div className="max-w-2xl mx-auto px-4 py-20 text-center">
      <div className="text-5xl mb-4">📖</div>
      <h2 className="text-xl font-bold text-slate-300 mb-2">Theory not yet generated</h2>
      <p className="text-slate-500 text-sm mb-6">{error}</p>
      <Link href="/browse" className="text-saffron-400 hover:underline text-sm">← Back to Browse</Link>
    </div>
  )

  if (!theory) return null

  return (
    <div className="max-w-7xl mx-auto px-4 py-10 flex gap-8 animate-fade-in">
      {/* Left sidebar — key terms + formulas */}
      <aside className="hidden lg:block w-64 shrink-0">
        <div className="sticky top-24 space-y-5">
          {theory.key_terms.length > 0 && (
            <div className="glass rounded-2xl p-5">
              <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-3">Key Terms</h3>
              <div className="flex flex-wrap gap-1.5">
                {theory.key_terms.map(term => (
                  <span key={term} className="text-xs bg-saffron-500/10 text-saffron-300 border border-saffron-500/20 px-2 py-0.5 rounded-full">
                    {term}
                  </span>
                ))}
              </div>
            </div>
          )}

          {theory.key_formulas.length > 0 && (
            <div className="glass rounded-2xl p-5">
              <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-3">Formulas</h3>
              <div className="space-y-2">
                {theory.key_formulas.map((f, i) => (
                  <code key={i} className="block text-xs bg-slate-800 text-saffron-300 px-3 py-2 rounded-lg font-mono break-all">
                    {f}
                  </code>
                ))}
              </div>
            </div>
          )}

          <div className="glass rounded-2xl p-5">
            <div className="text-xs text-slate-500">
              <div>Pages {theory.page_range.start}–{theory.page_range.end}</div>
              <div>{theory.word_count} words</div>
            </div>
          </div>
        </div>
      </aside>

      {/* Main content */}
      <div className="flex-1 min-w-0">
        {/* Breadcrumb + title */}
        <div className="mb-6">
          <div className="flex items-center gap-2 text-sm text-slate-500 mb-3">
            <Link href={`/chapter/${theory.chapter_id}`} className="hover:text-saffron-400 transition-colors">← Chapter</Link>
          </div>
          <h1 className="text-3xl font-black text-white mb-1">{theory.title}</h1>
          <div className="flex gap-4 mt-3">
            <Link
              href={`/subconcept/${params.id}/questions`}
              id="view-questions-btn"
              className="text-sm text-saffron-400 border border-saffron-500/30 px-4 py-1.5 rounded-full hover:bg-saffron-500/10 transition-colors font-medium"
            >
              📝 View Questions
            </Link>
          </div>
        </div>

        {/* Theory content */}
        <div className="glass rounded-3xl p-8">
          <TheoryContent content={theory.markdown_content} images={theory.embedded_images} />
        </div>
      </div>
    </div>
  )
}
