import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import Login from "./Login";
import Chat from "./Chat";
import Snow from "./Snow";

function RequireAuth({ children }) {
  return localStorage.getItem("token") ? children : <Navigate to="/" replace />;
}

function App() {
  return (
    <BrowserRouter>
      <Snow />
      <Routes>
        <Route path="/" element={<Login />} />
        <Route path="/chat" element={<RequireAuth><Chat /></RequireAuth>} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;