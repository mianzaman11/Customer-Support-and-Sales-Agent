import { Route, Routes } from "react-router-dom";
import PublicLayout from "./components/layout/PublicLayout";
import LandingPage from "./pages/public/LandingPage";
import NotFoundPage from "./pages/NotFoundPage";

export default function App() {
  return (
    <Routes>
      <Route element={<PublicLayout />}>
        <Route path="/" element={<LandingPage />} />
      </Route>
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}
