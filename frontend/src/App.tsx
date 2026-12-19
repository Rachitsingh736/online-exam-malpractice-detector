import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./lib/auth";
import { homePath } from "./lib/api";
import LoginPage from "./pages/auth/LoginPage";
import ForgotPasswordPage from "./pages/auth/ForgotPasswordPage";
import ActivatePage from "./pages/auth/ActivatePage";
import TeacherLayout from "./components/TeacherLayout";
import StudentLayout from "./components/StudentLayout";
import TeacherDashboard from "./pages/teacher/TeacherDashboard";
import CoursesPage from "./pages/teacher/CoursesPage";
import StudentsPage from "./pages/teacher/StudentsPage";
import QuestionBankPage from "./pages/teacher/QuestionBankPage";
import QuestionFormPage from "./pages/teacher/QuestionFormPage";
import ExamsPage from "./pages/teacher/ExamsPage";
import ExamFormPage from "./pages/teacher/ExamFormPage";
import ExamAssignPage from "./pages/teacher/ExamAssignPage";
import ExamResultsPage from "./pages/teacher/ExamResultsPage";
import ExamMonitorPage from "./pages/teacher/ExamMonitorPage";

import IntegrityReviewsPage from "./pages/teacher/IntegrityReviewsPage";
import AdminPage from "./pages/teacher/AdminPage";
import AcademicPage from "./pages/teacher/AcademicPage";
import StudentDashboard from "./pages/student/StudentDashboard";
import StudentCoursesPage from "./pages/student/StudentCoursesPage";
import StudentCourseExamsPage from "./pages/student/StudentCourseExamsPage";
import StudentResultsPage from "./pages/student/StudentResultsPage";
import ExamInstructionsPage from "./pages/student/ExamInstructionsPage";
import ExamRunnerPage from "./pages/student/ExamRunnerPage";
import ExamSubmittedPage from "./pages/student/ExamSubmittedPage";
import ForbiddenPage from "./pages/ForbiddenPage";
import NotFoundPage from "./pages/NotFoundPage";
import { RouteErrorBoundary } from "./components/RouteErrorBoundary";

const AttemptDetailPage = lazy(() => import("./pages/teacher/AttemptDetailPage"));
const MlInsightsPage = lazy(() => import("./pages/teacher/MlInsightsPage"));

function Guard({ role, children }: { role: "TEACHER" | "STUDENT"; children: React.ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) return <div className="p-8 text-slate-500">Loading session…</div>;
  if (!user) return <Navigate to="/login" replace />;
  if (role === "TEACHER" && user.role !== "TEACHER" && user.role !== "ADMIN") return <Navigate to="/403" replace />;
  if (role === "STUDENT" && user.role !== "STUDENT") return <Navigate to="/403" replace />;
  return <>{children}</>;
}

export default function App() {
  const { user, loading } = useAuth();
  return (
    <Routes>
      <Route
        path="/login"
        element={
          loading ? (
            <div className="p-8">Loading…</div>
          ) : user ? (
            <Navigate to={homePath(user)} replace />
          ) : (
            <LoginPage />
          )
        }
      />
      <Route path="/forgot" element={<ForgotPasswordPage />} />
      <Route path="/reset" element={<ActivatePage purpose="reset" />} />
      <Route path="/activate" element={<ActivatePage purpose="activate" />} />
      <Route
        path="/teacher"
        element={
          <Guard role="TEACHER">
            <TeacherLayout />
          </Guard>
        }
      >
        <Route path="dashboard" element={<TeacherDashboard />} />
        <Route path="courses" element={<CoursesPage />} />
        <Route path="students" element={<StudentsPage />} />
        <Route path="questions" element={<QuestionBankPage />} />
        <Route path="questions/new" element={<QuestionFormPage />} />
        <Route path="questions/:id/edit" element={<QuestionFormPage />} />
        <Route path="exams" element={<ExamsPage />} />
        <Route path="exams/new" element={<ExamFormPage />} />
        <Route path="exams/:examId/edit" element={<ExamFormPage />} />
        <Route path="exams/:examId/assign" element={<ExamAssignPage />} />
        <Route path="exams/:examId/results" element={<ExamResultsPage />} />
        <Route path="exams/:examId/monitor" element={<ExamMonitorPage />} />
        <Route path="attempts/:attemptId" element={<Suspense fallback={<p role="status">Loading attempt…</p>}><AttemptDetailPage /></Suspense>} />
        <Route path="ml-insights" element={<Suspense fallback={<p role="status">Loading ML Lab…</p>}><MlInsightsPage /></Suspense>} />
        <Route path="integrity" element={<IntegrityReviewsPage />} />
        <Route path="admin" element={<AdminPage />} />
        <Route path="academics" element={<AcademicPage />} />
      </Route>
      <Route
        path="/student"
        element={
          <Guard role="STUDENT">
            <StudentLayout />
          </Guard>
        }
      >
        <Route path="dashboard" element={<StudentDashboard />} />
        <Route path="courses" element={<StudentCoursesPage />} />
        <Route path="courses/:courseKey" element={<StudentCourseExamsPage />} />
        <Route path="results" element={<StudentResultsPage />} />
        <Route path="exams/:examId/instructions" element={<ExamInstructionsPage />} />
        <Route path="attempts/:attemptRef/submitted" element={<ExamSubmittedPage />} />
      </Route>
      <Route
        path="/student/attempts/:attemptRef"
        element={
          <Guard role="STUDENT">
            <RouteErrorBoundary homeTo="/student/dashboard">
              <ExamRunnerPage />
            </RouteErrorBoundary>
          </Guard>
        }
      />
      <Route path="/403" element={<ForbiddenPage />} />
      <Route path="/" element={<Navigate to="/login" replace />} />
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}
