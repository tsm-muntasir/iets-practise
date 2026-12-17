import { Navigate, Route, Routes } from 'react-router-dom'

import { GuestOnly, RequireAuth, RequireOnboarded } from './components/routeGuards'
import { APP_MODULES } from './content/navigation'
import { AppHomePage } from './features/dashboard/AppHomePage'
import { ModulePage } from './features/dashboard/ModulePage'
import { CancelDeletionPage } from './features/auth/pages/CancelDeletionPage'
import { ForgotPasswordPage } from './features/auth/pages/ForgotPasswordPage'
import { GoogleCallbackPage } from './features/auth/pages/GoogleCallbackPage'
import { LoginPage } from './features/auth/pages/LoginPage'
import { RegisterPage } from './features/auth/pages/RegisterPage'
import { ResetPasswordPage } from './features/auth/pages/ResetPasswordPage'
import { VerifyEmailPage } from './features/auth/pages/VerifyEmailPage'
import { ExamRoomPage } from './features/ielts/ExamRoomPage'
import { IeltsHomePage } from './features/ielts/IeltsHomePage'
import { ReportPage } from './features/ielts/ReportPage'
import { OnboardingPage } from './features/onboarding/OnboardingPage'
import { AnalyticsPage } from './features/analytics/AnalyticsPage'
import { HistoryPage } from './features/analytics/HistoryPage'
import { GrammarPage } from './features/grammar/GrammarPage'
import { PracticePage } from './features/practice/PracticePage'
import { VocabularyPage } from './features/vocabulary/VocabularyPage'
import { VocabularyQuizPage } from './features/vocabulary/VocabularyQuizPage'
import { VocabularyReviewPage } from './features/vocabulary/VocabularyReviewPage'
import { TutorFeedbackPage } from './features/tutor/TutorFeedbackPage'
import { TutorHomePage } from './features/tutor/TutorHomePage'
import { TutorRoomPage } from './features/tutor/TutorRoomPage'
import { SettingsPage } from './features/settings/SettingsPage'
import { SubscriptionPage } from './features/subscription/SubscriptionPage'
import { AppLayout } from './layouts/AppLayout'
import { PublicLayout } from './layouts/PublicLayout'
import { NotFoundPage } from './pages/NotFoundPage'
import { AboutPage } from './pages/public/AboutPage'
import { ContactPage } from './pages/public/ContactPage'
import { FeaturesPage } from './pages/public/FeaturesPage'
import { HomePage } from './pages/public/HomePage'
import { IeltsPage } from './pages/public/IeltsPage'
import { LegalPage } from './pages/public/LegalPage'
import { PricingPage } from './pages/public/PricingPage'

// Modules that exist as real pages get their own route. The rest share one honest "not available yet" page.
const BUILT = new Set(['overview', 'subscription', 'settings', 'ielts', 'tutor', 'vocabulary', 'grammar', 'practice', 'analytics', 'history'])

export default function App() {
  return (
    <>
      <a href="#main" className="skip-link">
        Skip to content
      </a>
      <Routes>
        <Route element={<PublicLayout />}>
          <Route path="/" element={<HomePage />} />
          <Route path="/features" element={<FeaturesPage />} />
          <Route path="/ielts" element={<IeltsPage />} />
          <Route path="/pricing" element={<PricingPage />} />
          <Route path="/about" element={<AboutPage />} />
          <Route path="/contact" element={<ContactPage />} />
          <Route path="/terms" element={<LegalPage slug="terms" />} />
          <Route path="/privacy" element={<LegalPage slug="privacy" />} />
          <Route path="/cookies" element={<LegalPage slug="cookies" />} />
          <Route path="/data-retention" element={<LegalPage slug="retention" />} />
        </Route>

        <Route element={<GuestOnly />}>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
        </Route>

        {/* Reachable whether or not the user is signed in, because links arrive by email. */}
        <Route path="/verify-email" element={<VerifyEmailPage />} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />
        <Route path="/cancel-deletion" element={<CancelDeletionPage />} />
        <Route path="/auth/google/callback" element={<GoogleCallbackPage />} />

        <Route element={<RequireAuth />}>
          <Route element={<AppLayout />}>
            <Route path="/app/onboarding" element={<OnboardingPage />} />
            <Route element={<RequireOnboarded />}>
              <Route path="/app" element={<AppHomePage />} />
              <Route path="/app/subscription" element={<SubscriptionPage />} />
              <Route path="/app/settings" element={<SettingsPage />} />
              <Route path="/app/ielts" element={<IeltsHomePage />} />
              <Route path="/app/ielts/:testId" element={<ExamRoomPage />} />
              <Route path="/app/ielts/:testId/report" element={<ReportPage />} />
              <Route path="/app/vocabulary" element={<VocabularyPage />} />
              <Route path="/app/vocabulary/review" element={<VocabularyReviewPage />} />
              <Route path="/app/vocabulary/quiz" element={<VocabularyQuizPage />} />
              <Route path="/app/grammar" element={<GrammarPage />} />
              <Route path="/app/practice" element={<PracticePage />} />
              <Route path="/app/analytics" element={<AnalyticsPage />} />
              <Route path="/app/history" element={<HistoryPage />} />
              <Route path="/app/tutor" element={<TutorHomePage />} />
              <Route path="/app/tutor/:sessionId" element={<TutorRoomPage />} />
              <Route path="/app/tutor/:sessionId/feedback" element={<TutorFeedbackPage />} />
              {APP_MODULES.filter((m) => !BUILT.has(m.id)).map((m) => (
                <Route key={m.id} path={m.path} element={<ModulePage module={m} />} />
              ))}
            </Route>
          </Route>
        </Route>

        <Route path="/app/*" element={<Navigate to="/app" replace />} />
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </>
  )
}
