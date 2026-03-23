'use client'

import { useEffect, useState } from 'react'
import Link from 'next/link'

const API = 'http://localhost:8000'

type Option = { id: string; text: string }
type Question = {
  id: string; question_type: string; difficulty: string;
  marks: number; question_text: string; options?: Option[];
}

type QuizSetup = { types: string[]; difficulty: string; count: number }
type QuizState = 'setup' | 'quiz' | 'results'

export default function QuizPage({ params }: { params: { id: string } }) {
  const [state, setState] = useState<QuizState>('setup')
  const [setup, setSetup] = useState<QuizSetup>({ types: ['mcq', 'truefalse'], difficulty: 'mixed', count: 10 })
  const [questions, setQuestions] = useState<Question[]>([])
  const [quizId, setQuizId] = useState('')
  const [current, setCurrent] = useState(0)
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const [results, setResults] = useState<any>(null)
  const [loading, setLoading] = useState(false)

  const TYPES = ['mcq', 'short', 'long', 'blank', 'truefalse', 'casebased']
  const TYPE_LABELS: Record<string, string> = { mcq: 'MCQ', short: 'Short Answer', long: 'Long Answer', blank: 'Fill in Blank', truefalse: 'True/False', casebased: 'Case-Based' }

  const toggleType = (t: string) => {
    setSetup(prev => ({
      ...prev,
      types: prev.types.includes(t) ? prev.types.filter(x => x !== t) : [...prev.types, t]
    }))
  }

  const startQuiz = async () => {
    setLoading(true)
    try {
      const res = await fetch(`${API}/api/quiz/generate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ chapter_id: params.id, ...setup }),
      })
      const data = await res.json()
      setQuizId(data.quiz_id)
      setQuestions(data.questions || [])
      setState('quiz')
    } catch (e) {
      alert('Failed to generate quiz. Is the backend running?')
    }
    setLoading(false)
  }

  const submitQuiz = async () => {
    const payload = Object.entries(answers).map(([question_id, user_answer]) => ({ question_id, user_answer }))
    const res = await fetch(`${API}/api/quiz/${quizId}/submit`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ answers: payload }),
    })
    const data = await res.json()
    setResults(data)
    setState('results')
  }

  const q = questions[current]
  const progress = ((current + 1) / questions.length) * 100

  // Setup Screen
  if (state === 'setup') return (
    <div className="max-w-2xl mx-auto px-4 py-16 animate-fade-in">
      <div className="mb-8">
        <Link href={`/chapter/${params.id}`} className="text-slate-400 hover:text-saffron-400 text-sm">← Chapter</Link>
        <h1 className="text-3xl font-black text-white mt-3 mb-1">Quiz Setup</h1>
        <p className="text-slate-400 text-sm">Configure your practice session</p>
      </div>

      <div className="glass rounded-3xl p-8 space-y-8">
        <div>
          <h3 className="text-sm font-semibold text-slate-400 uppercase tracking-wider mb-4">Question Types</h3>
          <div className="flex flex-wrap gap-2">
            {TYPES.map(t => (
              <button key={t} id={`type-${t}`} onClick={() => toggleType(t)}
                className={`px-4 py-2 rounded-xl text-sm font-medium transition-all border ${
                  setup.types.includes(t) ? 'bg-saffron-500/20 text-saffron-400 border-saffron-500/30' : 'text-slate-400 border-slate-700 hover:border-slate-500'
                }`}>
                {TYPE_LABELS[t]}
              </button>
            ))}
          </div>
        </div>

        <div>
          <h3 className="text-sm font-semibold text-slate-400 uppercase tracking-wider mb-4">Difficulty</h3>
          <div className="flex gap-2">
            {['mixed', 'easy', 'medium', 'hard'].map(d => (
              <button key={d} id={`difficulty-${d}`} onClick={() => setSetup(p => ({ ...p, difficulty: d }))}
                className={`px-4 py-2 rounded-xl text-sm font-medium transition-all border ${
                  setup.difficulty === d ? 'bg-saffron-500/20 text-saffron-400 border-saffron-500/30' : 'text-slate-400 border-slate-700 hover:border-slate-500'
                }`}>
                {d.charAt(0).toUpperCase() + d.slice(1)}
              </button>
            ))}
          </div>
        </div>

        <div>
          <h3 className="text-sm font-semibold text-slate-400 uppercase tracking-wider mb-4">
            Number of Questions: <span className="text-saffron-400">{setup.count}</span>
          </h3>
          <div className="flex gap-2">
            {[10, 20, 30].map(n => (
              <button key={n} id={`count-${n}`} onClick={() => setSetup(p => ({ ...p, count: n }))}
                className={`px-6 py-2 rounded-xl text-sm font-medium transition-all border ${
                  setup.count === n ? 'bg-saffron-500/20 text-saffron-400 border-saffron-500/30' : 'text-slate-400 border-slate-700'
                }`}>
                {n}
              </button>
            ))}
          </div>
        </div>

        <button
          id="start-quiz-btn"
          onClick={startQuiz}
          disabled={loading || setup.types.length === 0}
          className="w-full bg-gradient-to-r from-saffron-500 to-orange-500 text-white py-4 rounded-2xl font-bold text-lg hover:shadow-xl hover:shadow-saffron-500/20 transition-all disabled:opacity-50"
        >
          {loading ? 'Generating Quiz...' : 'Start Quiz →'}
        </button>
      </div>
    </div>
  )

  // Quiz Screen
  if (state === 'quiz' && q) return (
    <div className="max-w-2xl mx-auto px-4 py-10 animate-fade-in">
      {/* Progress */}
      <div className="mb-6">
        <div className="flex justify-between text-sm text-slate-400 mb-2">
          <span>Question {current + 1} of {questions.length}</span>
          <span className={`text-xs px-2 py-0.5 rounded-full border ${
            q.difficulty === 'easy' ? 'bg-green-500/10 text-green-400 border-green-500/20' :
            q.difficulty === 'hard' ? 'bg-red-500/10 text-red-400 border-red-500/20' :
            'bg-amber-500/10 text-amber-400 border-amber-500/20'
          }`}>{q.difficulty}</span>
        </div>
        <div className="h-2 bg-slate-800 rounded-full overflow-hidden">
          <div className="h-full bg-gradient-to-r from-saffron-500 to-orange-400 rounded-full transition-all duration-500" style={{ width: `${progress}%` }} />
        </div>
      </div>

      {/* Question card */}
      <div className="glass rounded-3xl p-8 mb-5">
        <p className="text-lg text-white font-medium leading-relaxed mb-6">{q.question_text}</p>

        {/* MCQ Options */}
        {q.options && (
          <div className="space-y-3">
            {q.options.map(opt => (
              <button
                key={opt.id}
                id={`option-${opt.id}`}
                onClick={() => setAnswers(prev => ({ ...prev, [q.id]: opt.id }))}
                className={`w-full text-left flex items-center gap-3 px-5 py-3.5 rounded-xl border transition-all ${
                  answers[q.id] === opt.id
                    ? 'bg-saffron-500/20 border-saffron-500/50 text-saffron-300'
                    : 'border-white/10 hover:border-white/20 text-slate-300 hover:bg-white/3'
                }`}
              >
                <span className="font-bold text-saffron-400 shrink-0 w-6">{opt.id}.</span>
                <span>{opt.text}</span>
              </button>
            ))}
          </div>
        )}

        {/* Text answer */}
        {!q.options && (
          <textarea
            id={`answer-input-${q.id}`}
            placeholder="Type your answer here..."
            value={answers[q.id] || ''}
            onChange={e => setAnswers(prev => ({ ...prev, [q.id]: e.target.value }))}
            rows={4}
            className="w-full bg-slate-800/50 border border-white/10 rounded-xl px-4 py-3 text-slate-200 placeholder-slate-500 focus:outline-none focus:border-saffron-500/50 resize-none"
          />
        )}
      </div>

      {/* Navigation */}
      <div className="flex gap-3">
        {current > 0 && (
          <button onClick={() => setCurrent(c => c - 1)} className="flex-1 glass text-slate-300 py-3 rounded-xl font-medium hover:text-white transition-colors">
            ← Previous
          </button>
        )}
        {current < questions.length - 1 ? (
          <button
            id="next-question-btn"
            onClick={() => setCurrent(c => c + 1)}
            className="flex-1 bg-gradient-to-r from-saffron-500 to-orange-500 text-white py-3 rounded-xl font-bold hover:shadow-lg hover:shadow-saffron-500/20 transition-all"
          >
            Next →
          </button>
        ) : (
          <button
            id="submit-quiz-btn"
            onClick={submitQuiz}
            className="flex-1 bg-gradient-to-r from-emerald-500 to-teal-500 text-white py-3 rounded-xl font-bold hover:shadow-lg transition-all"
          >
            Submit Quiz ✓
          </button>
        )}
      </div>
    </div>
  )

  // Results Screen
  if (state === 'results' && results) return (
    <div className="max-w-2xl mx-auto px-4 py-16 animate-fade-in">
      <div className="glass rounded-3xl p-10 text-center mb-8">
        <div className="text-6xl mb-4">{results.percentage >= 80 ? '🏆' : results.percentage >= 50 ? '💪' : '📚'}</div>
        <div className="text-6xl font-black gradient-text mb-2">{results.percentage}%</div>
        <p className="text-slate-300 text-lg mt-2">You scored <strong className="text-white">{results.score}</strong> out of <strong className="text-white">{results.total}</strong></p>
        <p className="text-slate-500 text-sm mt-1">
          {results.percentage >= 80 ? 'Excellent! You have a strong grasp of this chapter.' :
           results.percentage >= 50 ? 'Good effort! Review the incorrect answers below.' :
           'Keep practicing — review the theory section and try again.'}
        </p>

        <div className="flex gap-3 mt-8 justify-center">
          <button id="retry-quiz-btn" onClick={() => { setState('setup'); setAnswers({}); setResults(null); setCurrent(0) }}
            className="bg-gradient-to-r from-saffron-500 to-orange-500 text-white px-6 py-3 rounded-xl font-bold hover:shadow-lg hover:shadow-saffron-500/20 transition-all">
            Try Again
          </button>
          <Link href={`/chapter/${params.id}`} className="glass text-slate-300 px-6 py-3 rounded-xl font-medium hover:text-white transition-colors">
            Back to Chapter
          </Link>
        </div>
      </div>

      {/* Per-question breakdown */}
      <div className="space-y-3">
        {results.per_question_feedback?.map((fb: any, i: number) => (
          <div key={fb.question_id} className={`glass rounded-xl p-4 border ${fb.is_correct ? 'border-emerald-500/20' : 'border-red-500/20'}`}>
            <div className="flex items-center gap-2">
              <span className={`text-lg ${fb.is_correct ? 'text-emerald-400' : 'text-red-400'}`}>{fb.is_correct ? '✓' : '✗'}</span>
              <span className="text-sm text-slate-400">Q{i + 1}</span>
              {!fb.is_correct && (
                <span className="text-xs text-slate-500">Correct: <span className="text-slate-300">{fb.correct_answer}</span></span>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  )

  return null
}
