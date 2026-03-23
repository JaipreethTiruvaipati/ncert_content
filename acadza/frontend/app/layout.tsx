import type { Metadata } from 'next'
import { Inter } from 'next/font/google'
import Link from 'next/link'
import './globals.css'

const inter = Inter({ subsets: ['latin'], variable: '--font-inter' })

export const metadata: Metadata = {
  title: 'Acadza — NCERT AI Learning Platform',
  description: 'Master NCERT for Classes 8–10 with AI-powered theory, questions, and quizzes.',
  keywords: 'NCERT, Class 8, Class 9, Class 10, CBSE, Study, AI, Learning',
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={inter.variable}>
      <body className="min-h-screen bg-navy-900">
        {/* Top nav */}
        <nav className="sticky top-0 z-50 glass border-b border-white/5">
          <div className="max-w-7xl mx-auto px-4 py-3 flex items-center justify-between">
            <Link href="/" className="flex items-center gap-2 group">
              <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-saffron-400 to-orange-500 flex items-center justify-center text-white font-bold text-sm shadow-lg shadow-saffron-500/30">
                A
              </div>
              <span className="text-white font-bold text-lg tracking-tight group-hover:text-saffron-400 transition-colors">
                Acadza
              </span>
            </Link>

            <div className="flex items-center gap-6 text-sm">
              <Link href="/browse" className="text-slate-400 hover:text-saffron-400 transition-colors font-medium">
                Browse
              </Link>
              <Link
                href="/browse"
                className="bg-gradient-to-r from-saffron-500 to-orange-500 text-white px-4 py-1.5 rounded-full font-medium hover:shadow-lg hover:shadow-saffron-500/30 transition-all hover:-translate-y-0.5"
              >
                Start Learning
              </Link>
            </div>
          </div>
        </nav>

        {/* Page content */}
        <main className="min-h-[calc(100vh-60px)]">
          {children}
        </main>

        {/* Footer */}
        <footer className="border-t border-white/5 py-8 text-center text-slate-500 text-sm">
          <p>© 2024 Acadza · Built for India's Class 8–10 students · NCERT content per government license</p>
        </footer>
      </body>
    </html>
  )
}
