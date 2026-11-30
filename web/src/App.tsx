import { QueryClientProvider } from "@tanstack/react-query";
import { Route, Routes } from "react-router-dom";
import Layout from "@/components/Layout";
import AboutPage from "@/pages/AboutPage";
import AskPage from "@/pages/AskPage";
import CalculatorPage from "@/pages/CalculatorPage";
import NotFoundPage from "@/pages/NotFoundPage";
import SectionDetailPage from "@/pages/SectionDetailPage";
import SourcesPage from "@/pages/SourcesPage";
import { makeQueryClient } from "@/lib/queryClient";

const queryClient = makeQueryClient();

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AppRoutes />
    </QueryClientProvider>
  );
}

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<AskPage />} />
        <Route path="calculator" element={<CalculatorPage />} />
        <Route path="sources" element={<SourcesPage />} />
        <Route path="sources/:sectionKey" element={<SectionDetailPage />} />
        <Route path="about" element={<AboutPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
