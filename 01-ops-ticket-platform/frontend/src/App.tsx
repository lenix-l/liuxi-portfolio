import { Navigate, Route, Routes } from "react-router-dom";
import { clearSession, getToken } from "./api";
import LoginPage from "./pages/LoginPage";
import TicketPage from "./pages/TicketPage";

function RequireAuth({ children }: { children: JSX.Element }) {
  return getToken() ? children : <Navigate to="/login" replace />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/tickets"
        element={
          <RequireAuth>
            <TicketPage />
          </RequireAuth>
        }
      />
      <Route path="*" element={<Navigate to="/tickets" replace />} />
    </Routes>
  );
}

export function logout() {
  clearSession();
  window.location.href = "/login";
}
