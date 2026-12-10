import { BrowserRouter, Routes, Route } from "react-router-dom";
import AppLayout from "./layouts/AppLayout";
import Dashboard from "./pages/Dashboard";
import Placeholder from "./pages/Placeholder";
import Contacts from "./pages/Contacts";
import ProtectedRoute from "./components/ProtectedRoute";
import Login from "./pages/Login";
import ComposeMessage from "./pages/ComposeMessage";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route element={<ProtectedRoute />}></Route>
        <Route element={<AppLayout />}>
          <Route path="/" element={<Dashboard />} />
         <Route path="/compose" element={<ComposeMessage />} />
           <Route path="/contacts" element={<Contacts />} />
          <Route path="/history" element={<Placeholder title="Message History" />} />
          <Route path="/settings" element={<Placeholder title="Settings" />} />
          
        </Route>
      </Routes>
    </BrowserRouter>
  );
}