import { AppNav } from "./components/AppNav";
import { useHashRoute } from "./hooks/useHashRoute";
import { HomePage } from "./pages/HomePage";
import { ResearchPage } from "./pages/ResearchPage";

export default function App() {
  const route = useHashRoute();
  return (
    <>
      <AppNav route={route} />
      {route === "research" ? <ResearchPage /> : <HomePage />}
    </>
  );
}
