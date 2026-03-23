import Link from 'next/link'

export default function HomePage() {
  return (
    <div className="relative overflow-hidden">
      {/* Background gradient orbs */}
      <div className="absolute top-0 left-1/4 w-96 h-96 bg-saffron-500/10 rounded-full blur-3xl pointer-events-none" />
      <div className="absolute top-32 right-1/4 w-64 h-64 bg-blue-500/10 rounded-full blur-3xl pointer-events-none" />

      {/* Hero Section */}
      <section className="max-w-7xl mx-auto px-4 pt-20 pb-16 text-center">
        <div className="inline-flex items-center gap-2 bg-saffron-500/10 border border-saffron-500/20 rounded-full px-4 py-1.5 text-saffron-400 text-sm font-medium mb-8 animate-fade-in">
          <span className="w-2 h-2 bg-saffron-400 rounded-full animate-pulse" />
          AI-Powered NCERT Learning · Fully Offline on M2
        </div>

        <h1 className="text-5xl md:text-7xl font-black text-white tracking-tight mb-6 animate-slide-up">
          Master NCERT.<br />
          <span className="gradient-text">Ace Your Exams.</span>
        </h1>

        <p className="text-xl text-slate-400 max-w-2xl mx-auto mb-10 leading-relaxed animate-slide-up">
          AI-generated theory, 10,000+ practice questions, and smart quizzes —
          all grounded directly in your NCERT textbooks for Classes 8, 9, and 10.
        </p>

        <div className="flex flex-col sm:flex-row gap-4 justify-center mb-16 animate-slide-up">
          <Link
            href="/browse"
            id="cta-start-learning"
            className="bg-gradient-to-r from-saffron-500 to-orange-500 text-white px-8 py-4 rounded-full font-bold text-lg hover:shadow-2xl hover:shadow-saffron-500/30 transition-all hover:-translate-y-1"
          >
            Start Learning Now →
          </Link>
          <a
            href="http://localhost:8000/docs"
            target="_blank"
            id="cta-api-docs"
            className="glass text-slate-300 px-8 py-4 rounded-full font-medium text-lg hover:text-white transition-colors"
          >
            API Docs
          </a>
        </div>

        {/* Stats bar */}
        <div className="grid grid-cols-3 gap-6 max-w-2xl mx-auto animate-fade-in">
          {[
            { value: '120+', label: 'NCERT Chapters' },
            { value: '10,000+', label: 'Practice Questions' },
            { value: '6', label: 'Question Types' },
          ].map((stat) => (
            <div key={stat.label} className="glass rounded-2xl p-5 text-center">
              <div className="text-3xl font-black gradient-text mb-1">{stat.value}</div>
              <div className="text-slate-400 text-sm">{stat.label}</div>
            </div>
          ))}
        </div>
      </section>

      {/* Class Cards */}
      <section className="max-w-7xl mx-auto px-4 pb-20">
        <h2 className="text-2xl font-bold text-white text-center mb-10">
          Choose Your Class
        </h2>
        <div className="grid md:grid-cols-3 gap-6">
          {[
            {
              class: 8,
              subjects: ['Science', 'Mathematics', 'History', 'Geography', 'English'],
              color: 'from-violet-600 to-purple-700',
              glow: 'shadow-violet-500/20',
              badge: '40+ chapters',
            },
            {
              class: 9,
              subjects: ['Science', 'Mathematics', 'History', 'Economics', 'English'],
              color: 'from-blue-600 to-cyan-700',
              glow: 'shadow-blue-500/20',
              badge: '43+ chapters',
            },
            {
              class: 10,
              subjects: ['Science', 'Mathematics', 'History', 'Economics', 'English'],
              color: 'from-amber-500 to-orange-600',
              glow: 'shadow-amber-500/20',
              badge: '42+ chapters',
            },
          ].map((item) => (
            <Link
              key={item.class}
              href={`/browse?class=${item.class}`}
              id={`class-${item.class}-card`}
              className={`glass rounded-3xl p-8 hover:shadow-2xl ${item.glow} transition-all duration-300 hover:-translate-y-2 group cursor-pointer block`}
            >
              <div className={`w-16 h-16 rounded-2xl bg-gradient-to-br ${item.color} flex items-center justify-center text-white text-3xl font-black mb-6 shadow-xl group-hover:scale-110 transition-transform`}>
                {item.class}
              </div>
              <div className="flex items-center gap-2 mb-3">
                <h3 className="text-2xl font-bold text-white">Class {item.class}</h3>
                <span className="text-xs bg-white/10 text-slate-300 px-2 py-0.5 rounded-full">{item.badge}</span>
              </div>
              <div className="flex flex-wrap gap-2">
                {item.subjects.map((sub) => (
                  <span key={sub} className="text-xs text-slate-400 bg-slate-800/50 px-2 py-1 rounded-full">
                    {sub}
                  </span>
                ))}
              </div>
              <div className="mt-6 text-saffron-400 text-sm font-medium group-hover:translate-x-1 transition-transform inline-block">
                Browse chapters →
              </div>
            </Link>
          ))}
        </div>
      </section>

      {/* Feature highlights */}
      <section className="max-w-7xl mx-auto px-4 pb-24">
        <div className="grid md:grid-cols-4 gap-5">
          {[
            { icon: '🧠', title: 'RAG-Grounded Theory', desc: 'Every explanation pulled directly from NCERT content via semantic search' },
            { icon: '📝', title: '6 Question Types', desc: 'MCQ, Short, Long, Fill-in-Blank, True/False, and Case-Based questions' },
            { icon: '🎯', title: 'Bloom\'s Taxonomy', desc: 'Questions tagged by cognitive level from Remember to Evaluate' },
            { icon: '⚡', title: '100% Offline AI', desc: 'Powered by Qwen3:8b running locally via Ollama on your M2 Mac' },
          ].map((f) => (
            <div key={f.title} className="glass rounded-2xl p-6 hover:border-saffron-500/20 transition-colors group">
              <div className="text-3xl mb-3">{f.icon}</div>
              <h4 className="text-white font-semibold mb-2 text-sm">{f.title}</h4>
              <p className="text-slate-500 text-xs leading-relaxed">{f.desc}</p>
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}
