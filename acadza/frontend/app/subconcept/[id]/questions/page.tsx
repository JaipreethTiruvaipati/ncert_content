'use client'

import { useEffect, useState } from 'react'
import Link from 'next/link'

const API = 'http://localhost:8000'

type Option = { id: string; text: string }
type Question = {
  id: string; question_type: string; bloom_level: string;
  difficulty: string; marks: number; question_text: string;
  options?: Option[]; tags: string[];
}
type Answer = { answer_markdown: string; explanation_markdown: string; correct_answer: string }

const TYPES = ['mcq', 'short', 'long', 'blank', 'truefalse', 'casebased']
const TYPE_LABELS: Record<string, string> = {
  mcq: 'MCQ', short: 'Short Answer', long: 'Long Answer',
  blank: 'Fill in Blank', truefalse: 'True/False', casebased: 'Case-Based',
}

function QuestionCard({ q }: { q: Question }) {
  const [answer, setAnswer] = useState<Answer | null>(null)
  const [showAnswer, setShowAnswer] = useState(false)
  const [loading, setLoading] = useState(false)

  const fetchAnswer = async () => {
    if (answer) { setShowAnswer(prev => !prev); return }
    setLoading(true)
    const res = await fetch(`${API}/api/questions/${q.id}/answer`)
    if (res.ok) setAnswer(await res.json())
    setLoading(false)
    setShowAnswer(true)
  }

  return (
    <div id={`question-${q.id}`} className="glass rounded-2xl p-5 hover:border-white/10 transition-colors">
      <div className="flex items-start gap-3 mb-3">
        <div className="flex-1">
          <div className="flex items-center gap-2 mb-2 flex-wrap">
            <span className={`difficulty-badge text-xs px-2 py-0.5 rounded-full border ${
              q.difficulty === 'easy' ? 'bg-green-500/10 text-green-400 border-green-500/20' :
              q.difficulty === 'hard' ? 'bg-red-500/10 text-red-400 border-red-500/20' :
              'bg-amber-500/10 text-amber-400 border-amber-500/20'
            }`}>{q.difficulty}</span>
            <span className="text-xs text-slate-500 border border-slate-700 px-2 py-0.5 rounded-full">{q.bloom_level}</span>
            <span className="text-xs text-slate-500">{q.marks} mark{q.marks > 1 ? 's' : ''}</span>
          </div>
          <p className="text-slate-200 font-medium leading-relaxed">{q.question_text}</p>
        </div>
      </div>

      {/* MCQ options */}
      {q.options && (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 mb-3 ml-0">
          {q.options.map(opt => (
            <div key={opt.id} className="flex items-center gap-2 text-sm text-slate-300 bg-slate-800/50 px-3 py-2 rounded-lg">
              <span className="font-bold text-saffron-400 shrink-0">{opt.id}.</span>
              {opt.text}
            </div>
          ))}
        </div>
      )}

      <button
        id={`show-answer-${q.id}`}
        onClick={fetchAnswer}
        disabled={loading}
        className="text-sm text-saffron-400 border border-saffron-500/30 px-4 py-1.5 rounded-lg hover:bg-saffron-500/10 transition-colors disabled:opacity-50"
      >
        {loading ? 'Loading...' : showAnswer ? 'Hide Answer' : 'Show Answer'}
      </button>

      {showAnswer && answer && (
        <div className="mt-4 border-t border-white/5 pt-4 space-y-3 animate-slide-up">
          <div className="bg-emerald-500/5 border border-emerald-500/20 rounded-xl p-4">
            <div className="text-xs font-semibold text-emerald-400 mb-2 uppercase tracking-wider">Correct Answer</div>
            <div className="text-sm text-slate-200 whitespace-pre-wrap">{answer.correct_answer}</div>
          </div>
          {answer.answer_markdown && answer.answer_markdown !== answer.correct_answer && (
            <div className="bg-blue-500/5 border border-blue-500/20 rounded-xl p-4">
              <div className="text-xs font-semibold text-blue-400 mb-2 uppercase tracking-wider">Model Answer</div>
              <div className="text-sm text-slate-300 whitespace-pre-wrap">{answer.answer_markdown}</div>
            </div>
          )}
          {answer.explanation_markdown && (
            <div className="bg-slate-800/50 border border-white/5 rounded-xl p-4">
              <div className="text-xs font-semibold text-slate-400 mb-2 uppercase tracking-wider">Explanation</div>
              <div className="text-sm text-slate-400 whitespace-pre-wrap">{answer.explanation_markdown}</div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

export default function QuestionsPage({ params }: { params: { id: string } }) {
  const [activeType, setActiveType] = useState('mcq')
  const [difficulty, setDifficulty] = useState('all')
  const [questions, setQuestions] = useState<Question[]>([])
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    setLoading(true)
    const url = `${API}/api/subconcepts/${params.id}/questions?type=${activeType}${difficulty !== 'all' ? `&difficulty=${difficulty}` : ''}`
    fetch(url)
      .then(r => r.ok ? r.json() : null)
      .then(d => { setQuestions(d?.questions || []); setLoading(false) })
      .catch(() => setLoading(false))
  }, [params.id, activeType, difficulty])

  return (
    <div className="max-w-4xl mx-auto px-4 py-10 animate-fade-in">
      <div className="flex items-center gap-3 mb-8">
        <Link href={`/subconcept/${params.id}`} className="text-slate-400 hover:text-saffron-400 transition-colors text-sm">← Theory</Link>
        <h1 className="text-2xl font-black text-white">Question Bank</h1>
      </div>

      {/* Type tab bar */}
      <div className="flex gap-2 overflow-x-auto pb-2 mb-4 scrollbar-hide">
        {TYPES.map(type => (
          <button
            key={type}
            id={`tab-${type}`}
            onClick={() => setActiveType(type)}
            className={`shrink-0 px-4 py-2 rounded-xl text-sm font-medium transition-all ${
              activeType === type
                ? 'bg-saffron-500/20 text-saffron-400 border border-saffron-500/30'
                : 'glass text-slate-400 hover:text-white'
            }`}
          >
            {TYPE_LABELS[type]}
          </button>
        ))}
      </div>

      {/* Difficulty filter */}
      <div className="flex items-center gap-2 mb-6">
        <span className="text-xs text-slate-500">Difficulty:</span>
        {['all', 'easy', 'medium', 'hard'].map(d => (
          <button
            key={d}
            id={`filter-${d}`}
            onClick={() => setDifficulty(d)}
            className={`text-xs px-3 py-1.5 rounded-full border transition-all ${
              difficulty === d
                ? 'bg-saffron-500/20 text-saffron-400 border-saffron-500/30'
                : 'text-slate-400 border-slate-700 hover:border-slate-500'
            }`}
          >
            {d}
          </button>
        ))}
      </div>

      {/* Questions */}
      {loading ? (
        <div className="text-center py-12 text-saffron-400 animate-pulse">Loading questions...</div>
      ) : questions.length === 0 ? (
        <div className="text-center py-12">
          <div className="text-4xl mb-3">📝</div>
          <p className="text-slate-400">No questions found for this filter.</p>
        </div>
      ) : (
        <div className="space-y-4">
          {questions.map(q => <QuestionCard key={q.id} q={q} />)}
        </div>
      )}
    </div>
  )
}
