import { Component, lazy, Suspense, type ReactNode } from "react";
import { Link, Route, Routes } from "react-router-dom";
import { Shell } from "./components/Shell";
import { State } from "./components/ui";
import { Discover } from "./pages/Discover";
import { SharedProvider, useTitle } from "./state";

const Results = lazy(() => import("./pages/Results"));
const Explorer = lazy(() => import("./pages/Explorer"));
const Collections = lazy(() => import("./pages/Collections"));
const Compare = lazy(() => import("./pages/Compare"));
const History = lazy(() => import("./pages/History"));
const Dataset = lazy(() => import("./pages/Dataset"));
const CheckFile = lazy(() => import("./pages/CheckFile"));

function NotFound() {
  useTitle("Page not found");
  return <div className="page"><State page kind="empty" title="This page does not exist"><Link to="/">Go to Discover</Link></State></div>;
}

class Boundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    return this.state.failed
      ? <div className="page"><State page kind="error" title="This page stopped working"><a href="/">Reload DataFindr</a></State></div>
      : this.props.children;
  }
}

export function App() {
  return (
    <SharedProvider>
      <Shell>
        <Boundary>
          <Suspense fallback={<div className="page"><State kind="loading" title="Loading" /></div>}>
            <Routes>
              <Route path="/" element={<Discover />} />
              <Route path="/search/:id" element={<Results />} />
              <Route path="/explorer" element={<Explorer />} />
              <Route path="/collections" element={<Collections />} />
              <Route path="/compare" element={<Compare />} />
              <Route path="/history" element={<History />} />
              <Route path="/dataset/:id" element={<Dataset />} />
              <Route path="/check" element={<CheckFile />} />
              <Route path="*" element={<NotFound />} />
            </Routes>
          </Suspense>
        </Boundary>
      </Shell>
    </SharedProvider>
  );
}
