import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { useAuth } from "./auth";
import Layout from "./components/Layout";
import { FilterProvider } from "./filters";
import Activate from "./pages/Activate";
import Account, { ForcePassword } from "./pages/Account";
import { Academic, Engagement, Placement, Skills } from "./pages/Analytics";
import Dashboard from "./pages/Dashboard";
import DataImport from "./pages/DataImport";
import Import from "./pages/Import";
import Integration from "./pages/Integration";
import Interventions from "./pages/Interventions";
import Login from "./pages/Login";
import Mentor from "./pages/Mentor";
import { Cohorts, Mentors } from "./pages/Mentors";
import { AdminFollowUps, MentorFollowUps } from "./pages/FollowUps";
import CohortManagement from "./pages/CohortManagement";
import Models from "./pages/Models";
import StudentManagement from "./pages/StudentManagement";
import Registry from "./pages/Registry";
import Reports from "./pages/Reports";
import SettingsPage from "./pages/SettingsPage";
import Students from "./pages/Students";
import Users from "./pages/Users";
import StudentHome, { ToView } from "./pages/StudentHome";
import Workspace from "./pages/Workspace";
import PrivacyPage from "./components/Privacy";

export default function App() {
  const { user } = useAuth();
  // An activation link must open the activation page even when someone is already signed in (for example the demo student
  // or the admin in the same browser); otherwise the old session's dashboard is shown and the link is never used.
  if (useLocation().pathname === "/privacy") return <PrivacyPage />;        // public: readable before and after sign-in
  if (useLocation().pathname === "/activate") return <Routes><Route path="/activate" element={<Activate />} /></Routes>;
  if (!user) {
    return (
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/activate" element={<Activate />} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    );
  }
  if (user.must_change_password) return <ForcePassword />;
  const role = user.role;
  return (
    <FilterProvider>
      <Layout>
        <Routes>
          {role === "student" ? (
            <>
              <Route path="/me" element={<StudentHome />} />
              <Route path="/me/skills" element={<ToView view="skills" />} />
              <Route path="/me/job-match" element={<ToView view="jobmatch" />} />
              <Route path="/me/details" element={<ToView view="overview" />} />
              <Route path="/account" element={<div className="wrap pad"><Account /></div>} />
              <Route path="*" element={<Navigate to="/me" replace />} />
            </>
          ) : (
            <>
              <Route path="/" element={<Dashboard />} />
              <Route path="/students" element={<Students />} />
              <Route path="/students/:id" element={<Workspace />} />
              <Route path="/cohorts" element={role === "admin" ? <CohortManagement /> : <Cohorts />} />
              <Route path="/academic" element={<Academic />} />
              <Route path="/engagement" element={<Engagement />} />
              <Route path="/skills" element={<Skills />} />
              <Route path="/placement" element={<Placement />} />
              <Route path="/reports" element={role === "admin" ? <Reports /> : <Navigate to="/" replace />} />
              <Route path="/mentor" element={role === "mentor" ? <Mentor /> : <Navigate to="/" replace />} />
              <Route path="/interventions" element={<Interventions />} />
              <Route path="/follow-ups" element={role === "admin" ? <Navigate to="/mentor-follow-ups" replace /> : <MentorFollowUps />} />
              <Route path="/data-import" element={role === "admin" ? <DataImport /> : <Navigate to="/" replace />} />
              <Route path="/settings" element={<SettingsPage />} />
              <Route path="/account" element={<Account />} />
              <Route path="/registry" element={<Registry />} />
              {role === "admin" && (
                <>
                  <Route path="/manage/students" element={<StudentManagement />} />
                  <Route path="/mentors" element={<Mentors />} />
                  <Route path="/mentors/add" element={<Navigate to="/registry?tab=mentor" replace />} />
                  <Route path="/mentor-follow-ups" element={<AdminFollowUps />} />
                  <Route path="/integration" element={<Integration />} />
                  <Route path="/users" element={<Users />} />
                  <Route path="/models" element={<Models />} />
                  <Route path="/import" element={<Import />} />
                </>
              )}
              <Route path="/login" element={<Navigate to="/" replace />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </>
          )}
        </Routes>
      </Layout>
    </FilterProvider>
  );
}
